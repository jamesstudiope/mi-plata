"""Cuentas de usuario y almacenamiento privado de cada una.

Cada consulta de datos recibe el id del usuario que inició sesión, así que una
cuenta nunca lee ni modifica lo de otra. Las contraseñas no se guardan: solo un
hash scrypt con sal propia.

La base vive fuera de la carpeta del proyecto para que no termine subida a
GitHub ni empaquetada con la app. Se puede cambiar con MI_PLATA_DATOS.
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


def ruta_por_defecto():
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


class Cuentas:
    def __init__(self, ruta=None):
        self.ruta = ruta or ruta_por_defecto()
        os.makedirs(os.path.dirname(os.path.abspath(self.ruta)), mode=0o700, exist_ok=True)
        with self._conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS usuarios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario TEXT NOT NULL UNIQUE,
                    clave_hash TEXT NOT NULL,
                    fallos INTEGER NOT NULL DEFAULT 0,
                    bloqueado_hasta REAL NOT NULL DEFAULT 0,
                    creado_en TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS datos_usuario (
                    usuario_id INTEGER PRIMARY KEY REFERENCES usuarios(id),
                    valor_json TEXT NOT NULL,
                    actualizado_en TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cierres_usuario (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
                    mes TEXT NOT NULL,
                    etiqueta TEXT NOT NULL,
                    fecha_cierre TEXT NOT NULL,
                    ingresos REAL NOT NULL,
                    gastos REAL NOT NULL,
                    saldo REAL NOT NULL,
                    cantidad_movimientos INTEGER NOT NULL
                )
                """
            )
        try:
            os.chmod(self.ruta, 0o600)
        except OSError:
            pass  # Algunos sistemas de archivos no manejan permisos.

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.ruta, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            with conn:
                yield conn
        finally:
            conn.close()

    # -------- CUENTAS --------
    def registrar(self, usuario, clave):
        nombre = normalizar_usuario(usuario)
        _validar_clave(clave)
        clave_hash = _crear_hash(clave)
        try:
            with self._conn() as conn:
                cur = conn.execute(
                    "INSERT INTO usuarios (usuario, clave_hash, creado_en) VALUES (?, ?, ?)",
                    (nombre, clave_hash, datetime.now().isoformat()),
                )
                return cur.lastrowid, nombre
        except sqlite3.IntegrityError:
            raise ErrorCuenta("Ese usuario ya existe. Elige otro.") from None

    def entrar(self, usuario, clave):
        """Devuelve (id, usuario) o lanza ErrorCuenta."""
        incorrecto = "Usuario o contraseña incorrectos."
        clave = (clave or "")[: CLAVE_MAX + 1]
        try:
            nombre = normalizar_usuario(usuario)
        except ErrorCuenta:
            raise ErrorCuenta(incorrecto) from None
        with self._conn() as conn:
            fila = conn.execute(
                "SELECT * FROM usuarios WHERE usuario = ?", (nombre,)
            ).fetchone()
        if fila is None:
            _coincide(clave, _HASH_FICTICIO)
            raise ErrorCuenta(incorrecto)
        if fila["bloqueado_hasta"] > time.time():
            raise ErrorCuenta("Demasiados intentos. Espera 5 minutos y prueba otra vez.")
        if _coincide(clave, fila["clave_hash"]):
            with self._conn() as conn:
                conn.execute(
                    "UPDATE usuarios SET fallos = 0, bloqueado_hasta = 0 WHERE id = ?",
                    (fila["id"],),
                )
            return fila["id"], fila["usuario"]
        with self._conn() as conn:
            conn.execute("UPDATE usuarios SET fallos = fallos + 1 WHERE id = ?", (fila["id"],))
            conn.execute(
                "UPDATE usuarios SET fallos = 0, bloqueado_hasta = ? WHERE id = ? AND fallos >= ?",
                (time.time() + SEGUNDOS_BLOQUEO, fila["id"], MAX_FALLOS),
            )
        raise ErrorCuenta(incorrecto)

    def cambiar_clave(self, usuario, actual, nueva):
        _validar_clave(nueva)
        try:
            self.entrar(usuario, actual)
        except ErrorCuenta as error:
            if "intentos" in str(error):
                raise
            raise ErrorCuenta("La contraseña actual no es correcta.") from None
        self.restablecer_clave(usuario, nueva)

    def restablecer_clave(self, usuario, nueva):
        """Cambia la contraseña sin pedir la anterior. Solo para administrar.py."""
        _validar_clave(nueva)
        usuario_id = self.buscar(usuario)
        with self._conn() as conn:
            conn.execute(
                "UPDATE usuarios SET clave_hash = ?, fallos = 0, bloqueado_hasta = 0 WHERE id = ?",
                (_crear_hash(nueva), usuario_id),
            )

    def buscar(self, usuario):
        nombre = normalizar_usuario(usuario)
        with self._conn() as conn:
            fila = conn.execute(
                "SELECT id FROM usuarios WHERE usuario = ?", (nombre,)
            ).fetchone()
        if fila is None:
            raise ErrorCuenta(f"No existe la cuenta '{nombre}'. Créala primero en la app.")
        return fila["id"]

    # -------- DATOS DE CADA CUENTA --------
    def cargar_datos(self, usuario_id):
        """Devuelve los datos guardados, o None si la cuenta aún no tiene."""
        with self._conn() as conn:
            fila = conn.execute(
                "SELECT valor_json FROM datos_usuario WHERE usuario_id = ?", (usuario_id,)
            ).fetchone()
        return json.loads(fila["valor_json"]) if fila else None

    def guardar_datos(self, usuario_id, datos):
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO datos_usuario (usuario_id, valor_json, actualizado_en)
                VALUES (?, ?, ?)
                ON CONFLICT(usuario_id) DO UPDATE SET
                    valor_json = excluded.valor_json,
                    actualizado_en = excluded.actualizado_en
                """,
                (usuario_id, json.dumps(datos, ensure_ascii=False), datetime.now().isoformat()),
            )

    def cargar_cierres(self, usuario_id):
        with self._conn() as conn:
            filas = conn.execute(
                "SELECT mes, etiqueta, fecha_cierre, ingresos, gastos, saldo, cantidad_movimientos "
                "FROM cierres_usuario WHERE usuario_id = ? ORDER BY id ASC",
                (usuario_id,),
            ).fetchall()
        return [dict(f) for f in filas]

    def guardar_cierres(self, usuario_id, cierres):
        with self._conn() as conn:
            conn.execute("DELETE FROM cierres_usuario WHERE usuario_id = ?", (usuario_id,))
            conn.executemany(
                """
                INSERT INTO cierres_usuario
                (usuario_id, mes, etiqueta, fecha_cierre, ingresos, gastos, saldo, cantidad_movimientos)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        usuario_id,
                        c.get("mes", ""),
                        c.get("etiqueta", ""),
                        c.get("fecha_cierre", ""),
                        float(c.get("ingresos", 0.0)),
                        float(c.get("gastos", 0.0)),
                        float(c.get("saldo", 0.0)),
                        int(c.get("cantidad_movimientos", 0)),
                    )
                    for c in cierres
                ],
            )
