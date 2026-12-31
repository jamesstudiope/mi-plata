"""Ejecutar desde la carpeta del proyecto: python -m unittest discover tests"""
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import administrar
from mi_plata import cuentas as modulo
from mi_plata.cuentas import Cuentas, ErrorCuenta


class TestCuentas(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = carpeta.name
        self.c = Cuentas(os.path.join(self.carpeta, "u.db"))
        self.ana, _ = self.c.registrar("Ana", "clave-de-ana")
        self.luis, _ = self.c.registrar("luis", "clave-de-luis")

    def test_cada_cuenta_ve_solo_lo_suyo(self):
        cierre = {"mes": "2026-12", "etiqueta": "Dic", "fecha_cierre": "x", "ingresos": 1,
                  "gastos": 2, "saldo": -1, "cantidad_movimientos": 1}
        self.c.guardar_datos(self.ana, {"movimientos": ["ana"]})
        self.c.guardar_cierres(self.ana, [cierre])
        self.assertIsNone(self.c.cargar_datos(self.luis))
        self.assertEqual(self.c.cargar_cierres(self.luis), [])
        self.c.guardar_datos(self.luis, {"movimientos": ["luis"]})
        self.c.guardar_cierres(self.luis, [])
        self.assertEqual(self.c.cargar_datos(self.ana), {"movimientos": ["ana"]})
        self.assertEqual(len(self.c.cargar_cierres(self.ana)), 1)

    def test_entrar(self):
        self.assertEqual(self.c.entrar(" ANA ", "clave-de-ana"), (self.ana, "ana"))
        for usuario, clave in [("ana", "clave-de-luis"), ("ana", ""), ("nadie", "clave-de-ana"),
                               ("' OR 1=1 --", "x"), ("", None)]:
            with self.assertRaises(ErrorCuenta):
                self.c.entrar(usuario, clave)

    def test_registro_invalido(self):
        for usuario, clave in [("ANA", "otra-clave"), ("ab", "clave-larga"),
                               ("con espacio", "clave-larga"), ("pedro", "corta")]:
            with self.assertRaises(ErrorCuenta):
                self.c.registrar(usuario, clave)

    def test_la_clave_no_queda_en_el_archivo(self):
        with open(self.c.ruta, "rb") as f:
            self.assertNotIn(b"clave-de-ana", f.read())

    def test_bloqueo_tras_varios_fallos(self):
        for _ in range(modulo.MAX_FALLOS):
            with self.assertRaises(ErrorCuenta):
                self.c.entrar("ana", "equivocada")
        with self.assertRaisesRegex(ErrorCuenta, "intentos"):
            self.c.entrar("ana", "clave-de-ana")
        self.c.entrar("luis", "clave-de-luis")
        despues = modulo.time.time() + modulo.SEGUNDOS_BLOQUEO + 1
        with mock.patch.object(modulo.time, "time", return_value=despues):
            self.c.entrar("ana", "clave-de-ana")

    def test_cambiar_clave(self):
        with self.assertRaises(ErrorCuenta):
            self.c.cambiar_clave("ana", "equivocada", "clave-nueva")
        self.c.cambiar_clave("ana", "clave-de-ana", "clave-nueva")
        self.c.entrar("ana", "clave-nueva")
        with self.assertRaises(ErrorCuenta):
            self.c.entrar("ana", "clave-de-ana")

    def test_importar_datos_antiguos(self):
        antigua = os.path.join(self.carpeta, "antigua.db")
        with closing(sqlite3.connect(antigua)) as conn, conn:
            conn.execute("CREATE TABLE estado_app (clave TEXT, valor_json TEXT)")
            conn.execute("INSERT INTO estado_app VALUES ('datos', '{\"movimientos\": [1, 2]}')")
            conn.execute("CREATE TABLE cierres_mensuales (id INTEGER, mes TEXT)")
            conn.execute("INSERT INTO cierres_mensuales VALUES (1, '2026-12')")
        self.assertEqual(administrar.importar(self.c, "ana", antigua), (2, 1))
        self.assertEqual(self.c.cargar_datos(self.ana), {"movimientos": [1, 2]})
        self.assertIsNone(self.c.cargar_datos(self.luis))
        with self.assertRaises(ErrorCuenta):
            administrar.importar(self.c, "ana", antigua)


if __name__ == "__main__":
    unittest.main()
