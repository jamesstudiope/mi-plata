"""Arranque de Mi Finanzas.

mi_plata/base.py      reglas: montos, fechas, categorías, consejos y copias
mi_plata/cuentas.py   usuarios y base de datos
mi_plata/reportes.py  reporte en PDF
mi_plata/ui.py        colores y piezas visuales
mi_plata/acceso.py    entrar o crear cuenta
mi_plata/app.py       menú, navegación y guardado
mi_plata/paginas/     cada pantalla
android/              la app para celular (APK), que compila GitHub
"""
import os

import flet as ft

from mi_plata.acceso import PantallaAcceso
from mi_plata.cuentas import Cuentas

_cuentas = None


def obtener_cuentas():
    """Una sola conexión a la base, compartida por todas las sesiones."""
    global _cuentas
    if _cuentas is None:
        _cuentas = Cuentas()
    return _cuentas


def main(page: ft.Page):
    PantallaAcceso(page, obtener_cuentas())


if __name__ == "__main__":
    obtener_cuentas()  # Si falta configurar la base, falla aquí y no al entrar.
    puerto = os.environ.get("PORT")
    if puerto:  # Lo definen Render y servicios similares.
        ft.run(main, view=None, host="0.0.0.0", port=int(puerto))
    else:
        ft.run(main, view=ft.AppView.WEB_BROWSER)
