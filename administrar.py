"""Tareas del dueño de la app. Se ejecuta desde la carpeta del proyecto.

    python administrar.py importar USUARIO   Pasa los datos antiguos (mi_plata.db) a esa cuenta
    python administrar.py clave USUARIO      Pone una contraseña nueva si alguien la olvidó

Trabaja sobre la base de esta computadora o, si defines DATABASE_URL, sobre la de internet.
"""
import getpass
import json
import os
import sqlite3
import sys
from contextlib import closing

from mi_plata.cuentas import Cuentas, ErrorCuenta

DB_ANTIGUA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mi_plata.db")


def importar(cuentas, usuario, db_antigua=DB_ANTIGUA):
    """Copia los datos de la versión sin cuentas. No modifica la base antigua."""
    usuario_id = cuentas.buscar(usuario)
    if cuentas.cargar_datos(usuario_id) is not None or cuentas.cargar_cierres(usuario_id):
        raise ErrorCuenta("Esa cuenta ya tiene datos guardados; no se reemplazó nada.")
    if not os.path.exists(db_antigua):
        raise ErrorCuenta(f"No encontré la base antigua: {db_antigua}")
    with closing(sqlite3.connect(db_antigua)) as conn:
        conn.row_factory = sqlite3.Row
        fila = conn.execute("SELECT valor_json FROM estado_app WHERE clave = 'datos'").fetchone()
        cierres = [dict(c) for c in conn.execute("SELECT * FROM cierres_mensuales ORDER BY id")]
    if fila is None:
        raise ErrorCuenta("La base antigua no tiene datos.")
    datos = json.loads(fila["valor_json"])
    cuentas.modificar_datos(usuario_id, lambda _: datos)
    cuentas.agregar_cierres(usuario_id, cierres)
    return len(datos.get("movimientos", [])), len(cierres)


def main(args):
    if len(args) != 2 or args[0] not in ("importar", "clave"):
        print(__doc__)
        return 2
    accion, usuario = args
    try:
        cuentas = Cuentas()
        if accion == "importar":
            movimientos, cierres = importar(cuentas, usuario)
            print(f"Listo: {movimientos} movimientos y {cierres} cierres copiados a '{usuario}'.")
        else:
            cuentas.buscar(usuario)
            nueva = getpass.getpass("Contraseña nueva: ")
            if nueva != getpass.getpass("Repítela: "):
                raise ErrorCuenta("Las contraseñas no coinciden.")
            cuentas.restablecer_clave(usuario, nueva)
            print("Contraseña cambiada.")
    except ErrorCuenta as error:
        print(f"Error: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
