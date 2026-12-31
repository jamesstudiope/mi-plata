"""Cuentas de usuario y almacenamiento privado de cada una.

Cada consulta de datos recibe el id del usuario que inició sesión, así que una
cuenta nunca lee ni modifica lo de otra. Las contraseñas no se guardan: solo un
hash scrypt con sal propia.

Dónde se guarda:
- Con DATABASE_URL (postgresql://...), en esa base Postgres. Es lo que se usa en
  internet, porque servidores como Render borran sus archivos al reiniciar.
- Sin ella, en un archivo SQLite fuera del proyecto, para que no termine subido
  a GitHub ni empaquetado con la app. La carpeta se cambia con MI_PLATA_DATOS.
"""
import hashlib
import hmac
import json
import os
import re
import sqlite3
import time
import unicodedata
from contextlib import contextmanager
from datetime import datetime

ARCHIVO = "mi_plata_usuarios.db"
CLAVE_MIN = 8
CLAVE_MAX = 128
MAX_FALLOS = 5
SEGUNDOS_BLOQUEO = 5 * 60

_N, _R, _P = 2**14, 8, 5


class ErrorCuenta(Exception):
    """Error que se puede mostrar tal cual al usuario."""


class ClaveIncorrecta(ErrorCuenta):
    pass


class ErrorConexion(ErrorCuenta):
    def __init__(self):
        super().__init__("No se pudo conectar con la base de datos. Intenta otra vez.")


def destino_por_defecto():
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    if os.environ.get("RENDER") and not os.environ.get("MI_PLATA_DATOS"):
        # Sin esto la app parecería funcionar y perdería las cuentas al reiniciar.
        raise RuntimeError(
            "Falta DATABASE_URL. Render borra los archivos al reiniciar, así que las "
            "cuentas se perderían. Agrega DATABASE_URL en Environment (ver RENDER.md)."
        )
    carpeta = os.environ.get("MI_PLATA_DATOS") or os.path.join(
        os.path.expanduser("~"), ".mi_plata"
    )
    return os.path.join(carpeta, ARCHIVO)


def normalizar_usuario(usuario):
    nombre = unicodedata.normalize("NFKC", str(usuario or "")).strip().casefold()
    if not re.fullmatch(r"[\w.@+-]{3,60}", nombre):
        raise ErrorCuenta(
            "El usuario debe tener al menos 3 letras o números, sin espacios."
        )
    return nombre


def _derivar(clave, sal, n, r, p):
    texto = unicodedata.normalize("NFKC", clave).encode("utf-8")
    return hashlib.scrypt(texto, salt=sal, n=n, r=r, p=p, dklen=32)


def _crear_hash(clave):
    sal = os.urandom(16)
    return f"scrypt${_N}${_R}${_P}${sal.hex()}${_derivar(clave, sal, _N, _R, _P).hex()}"


def _coincide(clave, guardado):
    _, n, r, p, sal, esperado = guardado.split("$")
    obtenido = _derivar(clave, bytes.fromhex(sal), int(n), int(r), int(p))
    return hmac.compare_digest(obtenido, bytes.fromhex(esperado))


def _validar_clave(clave):
    if len(clave or "") < CLAVE_MIN:
        raise ErrorCuenta(f"La contraseña debe tener al menos {CLAVE_MIN} caracteres.")
    if len(clave) > CLAVE_MAX:
        raise ErrorCuenta(f"La contraseña no puede pasar de {CLAVE_MAX} caracteres.")


# Se compara contra este hash cuando el usuario no existe, para que la
# respuesta tarde lo mismo que con una contraseña equivocada.
_HASH_FICTICIO = _crear_hash(os.urandom(16).hex())


class _BaseSQLite:
    ID = "INTEGER PRIMARY KEY AUTOINCREMENT"
    ERRORES_CONEXION = (sqlite3.OperationalError,)

    def __init__(self, ruta):
        self.ruta = ruta
        os.makedirs(os.path.dirname(os.path.abspath(ruta)), mode=0o700, exist_ok=True)

    @contextmanager
    def transaccion(self):
        conn = sqlite3.connect(self.ruta, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            with conn:
                # Reserva la escritura desde el inicio: lo que se lee aquí no
                # puede cambiar antes de guardar.
                conn.execute("BEGIN IMMEDIATE")
                yield conn.execute
        finally:
            conn.close()

    def proteger(self):
        try:
            os.chmod(self.ruta, 0o600)
        except OSError:
            pass  # Algunos sistemas de archivos no manejan permisos.


class _BasePostgres:
    ID = "INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY"

    def __init__(self, url):
        import psycopg
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool, PoolTimeout

        self.ERRORES_CONEXION = (psycopg.OperationalError, PoolTimeout)
        self._pool = ConnectionPool(
            url,
            min_size=0,
            max_size=5,
            timeout=20,
            # Las bases gratuitas se duermen y cortan conexiones sin uso.
            check=ConnectionPool.check_connection,
            # prepare_threshold=None permite usar URLs con pgbouncer ("pooler").
            kwargs={"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 15},
            open=True,
        )

    @contextmanager
    def transaccion(self):
        with self._pool.connection() as conn:
            yield lambda sql, valores=(): conn.execute(sql.replace("?", "%s"), valores)

    def proteger(self):
        pass

    def cerrar(self):
        self._pool.close()


class Cuentas:
    def __init__(self, destino=None):
        destino = destino or destino_por_defecto()
        if destino.startswith(("postgres://", "postgresql://")):
            self._base = _BasePostgres(destino)
        else:
            self._base = _BaseSQLite(destino)
        with self._conn() as ejecutar:
            ejecutar(
                f"""
                CREATE TABLE IF NOT EXISTS usuarios (
                    id {self._base.ID},
                    usuario TEXT NOT NULL UNIQUE,
                    clave_hash TEXT NOT NULL,
                    fallos INTEGER NOT NULL DEFAULT 0,
                    bloqueado_hasta DOUBLE PRECISION NOT NULL DEFAULT 0,
                    creado_en TEXT NOT NULL
                )
                """
            )
            ejecutar(
                """
                CREATE TABLE IF NOT EXISTS datos_usuario (
                    usuario_id INTEGER PRIMARY KEY REFERENCES usuarios(id),
                    valor_json TEXT NOT NULL,
                    actualizado_en TEXT NOT NULL
                )
                """
            )
            ejecutar(
                f"""
                CREATE TABLE IF NOT EXISTS cierres_usuario (
                    id {self._base.ID},
                    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
                    mes TEXT NOT NULL,
                    etiqueta TEXT NOT NULL,
                    fecha_cierre TEXT NOT NULL,
                    ingresos DOUBLE PRECISION NOT NULL,
                    gastos DOUBLE PRECISION NOT NULL,
                    saldo DOUBLE PRECISION NOT NULL,
                    cantidad_movimientos INTEGER NOT NULL
                )
                """
            )
        self._base.proteger()

    @contextmanager
    def _conn(self):
        """Una transacción: se guarda todo, o nada si algo falla."""
        try:
            with self._base.transaccion() as ejecutar:
                yield ejecutar
        except self._base.ERRORES_CONEXION as error:
            print(f"Error de base de datos: {error!r}")
            raise ErrorConexion() from error

    # -------- CUENTAS --------
    def registrar(self, usuario, clave):
        nombre = normalizar_usuario(usuario)
        _validar_clave(clave)
        clave_hash = _crear_hash(clave)
        with self._conn() as ejecutar:
            filas = ejecutar(
                "INSERT INTO usuarios (usuario, clave_hash, creado_en) VALUES (?, ?, ?) "
                "ON CONFLICT (usuario) DO NOTHING RETURNING id",
                (nombre, clave_hash, datetime.now().isoformat()),
            ).fetchall()
        if not filas:
            raise ErrorCuenta("Ese usuario ya existe. Elige otro.")
        return filas[0]["id"], nombre

    def entrar(self, usuario, clave):
        """Devuelve (id, usuario) o lanza ErrorCuenta."""
        incorrecto = "Usuario o contraseña incorrectos."
        clave = (clave or "")[: CLAVE_MAX + 1]
        try:
            nombre = normalizar_usuario(usuario)
        except ErrorCuenta:
            raise ClaveIncorrecta(incorrecto) from None
        with self._conn() as ejecutar:
            fila = ejecutar(
                "SELECT * FROM usuarios WHERE usuario = ?", (nombre,)
            ).fetchone()
        if fila is None:
            _coincide(clave, _HASH_FICTICIO)
            raise ClaveIncorrecta(incorrecto)
        if fila["bloqueado_hasta"] > time.time():
            raise ErrorCuenta("Demasiados intentos. Espera 5 minutos y prueba otra vez.")
        if _coincide(clave, fila["clave_hash"]):
            with self._conn() as ejecutar:
                ejecutar(
                    "UPDATE usuarios SET fallos = 0, bloqueado_hasta = 0 WHERE id = ?",
                    (fila["id"],),
                )
            return fila["id"], fila["usuario"]
        with self._conn() as ejecutar:
            ejecutar("UPDATE usuarios SET fallos = fallos + 1 WHERE id = ?", (fila["id"],))
            ejecutar(
                "UPDATE usuarios SET fallos = 0, bloqueado_hasta = ? WHERE id = ? AND fallos >= ?",
                (time.time() + SEGUNDOS_BLOQUEO, fila["id"], MAX_FALLOS),
            )
        raise ClaveIncorrecta(incorrecto)

    def cambiar_clave(self, usuario, actual, nueva):
        _validar_clave(nueva)
        try:
            self.entrar(usuario, actual)
        except ClaveIncorrecta:
            raise ErrorCuenta("La contraseña actual no es correcta.") from None
        self.restablecer_clave(usuario, nueva)

    def restablecer_clave(self, usuario, nueva):
        """Cambia la contraseña sin pedir la anterior. Solo para administrar.py."""
        _validar_clave(nueva)
        usuario_id = self.buscar(usuario)
        with self._conn() as ejecutar:
            ejecutar(
                "UPDATE usuarios SET clave_hash = ?, fallos = 0, bloqueado_hasta = 0 WHERE id = ?",
                (_crear_hash(nueva), usuario_id),
            )

    def buscar(self, usuario):
        nombre = normalizar_usuario(usuario)
        with self._conn() as ejecutar:
            fila = ejecutar(
                "SELECT id FROM usuarios WHERE usuario = ?", (nombre,)
            ).fetchone()
        if fila is None:
            raise ErrorCuenta(f"No existe la cuenta '{nombre}'. Créala primero en la app.")
        return fila["id"]

    # -------- DATOS DE CADA CUENTA --------
    @staticmethod
    def _leer_datos(ejecutar, usuario_id):
        fila = ejecutar(
            "SELECT valor_json FROM datos_usuario WHERE usuario_id = ?", (usuario_id,)
        ).fetchone()
        return json.loads(fila["valor_json"]) if fila else None

    def cargar_datos(self, usuario_id):
        """Devuelve los datos guardados, o None si la cuenta aún no tiene."""
        with self._conn() as ejecutar:
            return self._leer_datos(ejecutar, usuario_id)

    def modificar_datos(self, usuario_id, cambio):
        """Aplica cambio(datos_actuales) -> datos_nuevos y guarda el resultado.

        Lee y guarda con la cuenta reservada. Si dos dispositivos guardan a la
        vez, el segundo espera y parte de lo que dejó el primero. Si cambio
        lanza un error, no se guarda nada.
        """
        with self._conn() as ejecutar:
            # Reserva la cuenta en Postgres; en SQLite ya lo hizo BEGIN IMMEDIATE.
            ejecutar("UPDATE usuarios SET fallos = fallos WHERE id = ?", (usuario_id,))
            datos = cambio(self._leer_datos(ejecutar, usuario_id))
            self._escribir_datos(ejecutar, usuario_id, datos)
        return datos

    def cargar_cierres(self, usuario_id):
        with self._conn() as ejecutar:
            filas = ejecutar(
                "SELECT mes, etiqueta, fecha_cierre, ingresos, gastos, saldo, cantidad_movimientos "
                "FROM cierres_usuario WHERE usuario_id = ? ORDER BY id ASC",
                (usuario_id,),
            ).fetchall()
        return [dict(f) for f in filas]

    @staticmethod
    def _escribir_datos(ejecutar, usuario_id, datos):
        ejecutar(
            """
            INSERT INTO datos_usuario (usuario_id, valor_json, actualizado_en)
            VALUES (?, ?, ?)
            ON CONFLICT (usuario_id) DO UPDATE SET
                valor_json = excluded.valor_json,
                actualizado_en = excluded.actualizado_en
            """,
            (usuario_id, json.dumps(datos, ensure_ascii=False), datetime.now().isoformat()),
        )

    @staticmethod
    def _insertar_cierres(ejecutar, usuario_id, cierres):
        for c in cierres:
            ejecutar(
                """
                INSERT INTO cierres_usuario
                (usuario_id, mes, etiqueta, fecha_cierre, ingresos, gastos, saldo, cantidad_movimientos)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    usuario_id,
                    c.get("mes", ""),
                    c.get("etiqueta", ""),
                    c.get("fecha_cierre", ""),
                    float(c.get("ingresos", 0.0)),
                    float(c.get("gastos", 0.0)),
                    float(c.get("saldo", 0.0)),
                    int(c.get("cantidad_movimientos", 0)),
                ),
            )

    def agregar_cierres(self, usuario_id, cierres):
        with self._conn() as ejecutar:
            self._insertar_cierres(ejecutar, usuario_id, cierres)

    def reemplazar_todo(self, usuario_id, datos, cierres):
        """Restaura una copia de seguridad: cambia todo lo de la cuenta, o nada si falla."""
        with self._conn() as ejecutar:
            ejecutar("UPDATE usuarios SET fallos = fallos WHERE id = ?", (usuario_id,))
            self._escribir_datos(ejecutar, usuario_id, datos)
            ejecutar("DELETE FROM cierres_usuario WHERE usuario_id = ?", (usuario_id,))
            self._insertar_cierres(ejecutar, usuario_id, cierres)
