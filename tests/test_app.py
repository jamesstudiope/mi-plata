"""Prueba las pantallas sin navegador, con una página simulada."""
import os
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import flet as ft

from mi_plata import app as modulo_app
from mi_plata import base
from mi_plata.app import PAGINAS, MiFinanzasApp
from mi_plata.acceso import PantallaAcceso
from mi_plata.cuentas import Cuentas
from mi_plata.paginas import aplicacion
from mi_plata.reportes import pdf_del_mes


class Servicio:
    """Hace de portapapeles, de ventana de compartir y de navegador."""
    _i = 1


for modulo in ("clipboard", "share", "url_launcher"):
    mock.patch(f"flet.controls.services.{modulo}.shared_service", lambda _tipo: Servicio()).start()


class PaginaFalsa:
    web = True
    url = "ws://mi-app.onrender.com"
    client_user_agent = "Mozilla/5.0 Chrome/140"
    platform = ft.PagePlatform.ANDROID

    def __init__(self, width):
        self.width, self.controls, self.dialogos = width, [], []
        self.pubsub = mock.Mock()

    def update(self):
        pass

    def show_dialog(self, d):
        self.dialogos.append(d)

    def ventana(self):
        return [d for d in self.dialogos if isinstance(d, ft.AlertDialog)][-1]

    def aviso(self):
        return [d for d in self.dialogos if isinstance(d, ft.SnackBar)][-1].content.value


def recorrer(control):
    yield control
    for nombre in ("controls", "content", "actions"):
        valor = getattr(control, nombre, None)
        for hijo in valor if isinstance(valor, list) else [valor]:
            if isinstance(hijo, ft.Control):
                yield from recorrer(hijo)


def textos(raiz):
    return [c.value for c in recorrer(raiz) if isinstance(c, ft.Text) and c.value]


def llenar(raiz, valores, rotulo):
    campos = [c for c in recorrer(raiz) if isinstance(c, ft.TextField)]
    for c, v in zip(campos, valores):
        if v is not None:
            c.value = v
    boton = next(
        c for c in recorrer(raiz) if isinstance(c, (ft.FilledButton, ft.OutlinedButton)) and rotulo in c.content
    )
    boton.on_click(None)


class TestApp(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.c = Cuentas(os.path.join(carpeta.name, "u.db"))
        self.uid, _ = self.c.registrar("ana", "clave-de-ana")
        self.app = self.abrir()
        self.app._modificar(lambda d: d["ajustes"].update(confirmaciones=False))

    def abrir(self, ancho=390):
        return MiFinanzasApp(PaginaFalsa(ancho), self.c, self.uid, "ana", lambda: None)

    def datos(self, clave):
        return base.normalizar_datos(self.c.cargar_datos(self.uid))[clave]

    def agregar(self, app, concepto, monto, fecha=None, tipo="Gasto"):
        app.mostrar_pagina("agregar")
        if tipo == "Ingreso":
            next(c for c in recorrer(app.content) if isinstance(c, ft.Container) and c.on_click
                 and "Ingreso" in textos(c)).on_click(None)
        llenar(app.content, [monto, concepto, fecha], "Guardar")

    def test_todas_las_pantallas_en_celular_tablet_y_pc(self):
        self.agregar(self.app, "sueldo", "1,000", tipo="Ingreso")
        self.agregar(self.app, "almuerzo", "250")
        for ancho in (320, 390, 820, 1366, 1920):
            app = self.abrir(ancho)
            for pagina in PAGINAS:
                with self.subTest(ancho=ancho, pagina=pagina):
                    app.mostrar_pagina(pagina)
            self.assertEqual(app.menu_lateral.visible, ancho >= 1000)
            self.assertNotEqual(app.menu_lateral.visible, app.barra_inferior.visible)

    def test_inicio_muestra_los_totales(self):
        self.agregar(self.app, "sueldo", "10,000", tipo="Ingreso")
        self.agregar(self.app, "mercado", "4,500")
        self.assertEqual(self.app.pagina_actual, "inicio")
        visto = textos(self.app.content)
        for esperado in ("S/ 5,500.00", "S/ 10,000.00", "S/ 4,500.00", "100% - S/ 4,500.00"):
            self.assertIn(esperado, visto)

    def test_fecha_elegida_decide_el_mes(self):
        self.agregar(self.app, "viejo", "10", "15/03/2025")
        m = self.datos("movimientos")[0]
        self.assertEqual((m["mes"], m["fecha"][:10]), ("2025-03", "15/03/2025"))
        self.assertEqual(self.app.mes_seleccionado, "2025-03")
        for mala in ("31/02/2026", "hola", "", "01/01/0001"):
            self.agregar(self.app, "x", "10", mala)
        for monto in ("nan", "inf", "0", "", "-5"):
            self.agregar(self.app, "x", monto)
        self.assertEqual(len(self.datos("movimientos")), 1)

    def test_editar_y_eliminar(self):
        self.agregar(self.app, "a", "10")
        mov = self.datos("movimientos")[0]
        self.app.editar_movimiento(mov)
        llenar(self.app.page.ventana(), ["b", "20", "01/02/2026"], "Guardar")
        nuevo = self.datos("movimientos")[0]
        self.assertEqual((nuevo["concepto"], nuevo["monto"], nuevo["mes"]), ("b", 20.0, "2026-02"))
        self.app.eliminar_movimiento(mov["id"])
        self.assertEqual(self.datos("movimientos"), [])

    def test_calendario(self):
        self.agregar(self.app, "a", "1,500", "15/03/2025")
        self.app.mostrar_pagina("calendario")
        self.assertIn("-1.5k", textos(self.app.content))
        flecha = next(c for c in recorrer(self.app.content) if getattr(c, "tooltip", None) == "Mes anterior")
        flecha.on_click(None)
        self.assertEqual(self.app.mes_seleccionado, "2025-02")
        llenar(self.app.content, [], "Agregar")
        self.assertEqual(self.app.pagina_actual, "agregar")
        campos = [c.value for c in recorrer(self.app.content) if isinstance(c, ft.TextField)]
        self.assertIn("01/02/2025", campos)

    def test_cuentas(self):
        self.agregar(self.app, "a", "100")  # Va a Efectivo.
        self.app.editar_cuenta()
        llenar(self.app.page.ventana(), ["BCP", "500"], "Guardar")
        efectivo, bcp = self.datos("cuentas")
        self.app._modificar(
            lambda d: base.agregar_movimiento(d, "Ingreso", "Otros", "s", 50.0, base.ahora(), bcp["id"])
        )
        saldos = base.saldos_por_cuenta(self.app.datos)
        self.assertEqual(saldos, {efectivo["id"]: -100.0, bcp["id"]: 550.0})
        self.app.eliminar_cuenta(bcp)
        self.assertIn("1 movimientos", self.app.page.aviso())
        self.assertEqual(len(self.datos("cuentas")), 2)

    def test_metas_deudas_y_recurrentes(self):
        self.app.editar_meta()
        llenar(self.app.page.ventana(), ["Carro", "20,000"], "Guardar")
        meta = self.datos("metas")[-1]
        self.assertEqual((meta["objetivo"], self.datos("meta_activa_id")), (20000.0, meta["id"]))
        self.app.aportar_a_meta()
        llenar(self.app.page.ventana(), ["1,000"], "Aportar")
        self.assertEqual(self.datos("metas")[-1]["ahorrado"], 1000.0)
        self.assertEqual(self.datos("movimientos")[-1]["monto"], 1000.0)
        self.app.crear_recurrente()
        llenar(self.app.page.ventana(), ["Alquiler", "800"], "Guardar")
        self.app._aplicar_recurrente(self.datos("recurrentes")[0])
        self.assertEqual(self.datos("movimientos")[-1]["concepto"], "Alquiler")
        self.app.crear_deuda()
        llenar(self.app.page.ventana(), ["Juan", "300"], "Registrar")
        self.app._abonar_deuda(self.datos("deudas")[0])
        llenar(self.app.page.ventana(), ["100"], "Guardar")
        self.assertEqual(self.datos("deudas")[0]["pendiente"], 200.0)

    def test_dos_dispositivos_no_se_pisan(self):
        otro = self.abrir(1366)
        for app in (self.app, otro):
            app.mostrar_pagina("agregar")
        llenar(self.app.content, ["10", "x"], "Guardar")
        llenar(otro.content, ["20", "y"], "Guardar")
        self.assertEqual([m["concepto"] for m in self.datos("movimientos")], ["x", "y"])
        meta = self.datos("metas")[0]
        for app, monto in ((self.app, "100"), (otro, "50")):
            app.aportar_a_meta(dict(meta))
            llenar(app.page.ventana(), [monto], "Aportar")
        self.assertEqual(self.datos("metas")[0]["ahorrado"], 150.0)
        for app in (self.app, otro):
            app.mostrar_pagina("presupuestos")
        llenar(self.app.content, ["500"], "Guardar")
        llenar(otro.content, [None, "300"], "Guardar")
        self.assertEqual([self.datos("presupuestos")[c] for c in ("Comida", "Transporte")], [500.0, 300.0])
        mov = self.datos("movimientos")[0]
        otro.editar_movimiento(mov)
        self.app.eliminar_movimiento(mov["id"])
        llenar(otro.page.ventana(), ["z"], "Guardar")
        self.assertIn("otro dispositivo", otro.page.aviso())

    def test_copia_de_seguridad(self):
        self.agregar(self.app, "a", "10")
        self.app.cerrar_mes()
        copia = base.crear_copia(self.app.datos, self.c.cargar_cierres(self.uid))
        self.app.borrar_mes()
        self.agregar(self.app, "b", "99")
        self.app.confirmar_restauracion(copia)
        self.assertEqual(len(self.datos("movimientos")), 1, "restaura sin preguntar")
        self.assertEqual(self.datos("movimientos")[0]["concepto"], "b")
        llenar(self.app.page.ventana(), [], "continuar")
        self.assertEqual(self.datos("movimientos")[0]["concepto"], "a")
        self.assertEqual(len(self.c.cargar_cierres(self.uid)), 1)

    def test_copia_danada_no_cambia_nada(self):
        self.agregar(self.app, "a", "10")
        antes = self.c.cargar_datos(self.uid)
        mov = '{"id":1,"tipo":"%s","concepto":"x","monto":%s,"mes":"%s"}'
        for malo in (
            b"", b"hola", b"[]", b"null", b"{}", b"\xff\xfe\x00", b'{"movimientos": 5}', b'{"datos": 3}',
            b'{"movimientos": [1]}', b'{"movimientos": [], "metas": [{"id": 1}]}',
            b'{"movimientos": [], "cierres": 1, "datos": []}',
            *(('{"movimientos": [%s]}' % (mov % x)).encode() for x in (
                ("Gasto", "NaN", "2026-01"), ("Gasto", "-5", "2026-01"), ("Otro", "5", "2026-01"),
                ("Gasto", "5", "2026-13"), ("Gasto", "1e999", "2026-01"))),
        ):
            with self.subTest(malo=malo):
                self.app.confirmar_restauracion(malo)
                self.assertIn("No se cambió nada", self.app.page.aviso())
        self.assertEqual(self.c.cargar_datos(self.uid), antes)

    def test_datos_antiguos_sin_cuentas(self):
        viejos = {
            "movimientos": [{"id": 1, "tipo": "Gasto", "categoria": "Ropa", "concepto": "a", "monto": 5.0,
                             "fecha": "31/12/2025 - 20:00", "mes": "2026-01"}],
            "metas": [{"id": 1, "nombre": "m", "objetivo": 10.0, "ahorrado": 1.0}], "meta_activa_id": 1,
        }
        self.c.modificar_datos(self.uid, lambda _: viejos)
        app = self.abrir()
        app.mes_seleccionado = "2026-01"
        for pagina in PAGINAS:
            app.mostrar_pagina(pagina)
        app.mostrar_pagina("calendario")
        self.assertIn("Registrados con fecha de otro mes", textos(app.content))
        self.assertEqual(base.saldos_por_cuenta(app.datos), {1: -5.0})

    def acciones(self, raiz):
        """Lo que hace el navegador al tocar cada botón: {texto: dirección o texto}."""
        return {
            c.content: getattr(c.action, "url", None) or getattr(c.action, "data", None) or c.action.text
            for c in recorrer(raiz)
            if getattr(c, "action", None)
        }

    def test_descargar_la_app(self):
        self.app.mostrar_pagina("descargar")
        self.assertEqual(self.acciones(self.app.content), {"Descargar APK": aplicacion.ENLACE_APK})
        self.app.page.client_user_agent += " MiFinanzasAPK/7"
        self.app.mostrar_pagina("descargar")
        self.assertIn("Ya tienes la app instalada", textos(self.app.content))
        self.assertTrue(any("1.7" in t for t in textos(self.app.content)))

    def test_compartir_la_app(self):
        self.app.mostrar_pagina("compartir")
        acciones = self.acciones(self.app.content)
        self.assertEqual(acciones["Copiar enlace"], "https://mi-app.onrender.com")
        self.assertIn("https%3A//mi-app.onrender.com", acciones["Enviar por WhatsApp"])
        self.assertIn("https://mi-app.onrender.com", acciones["Más opciones"])
        self.app.page.platform = ft.PagePlatform.WINDOWS
        self.app.mostrar_pagina("compartir")
        self.assertNotIn("Más opciones", self.acciones(self.app.content))

    def test_la_entrada_ofrece_el_apk_solo_donde_sirve(self):
        for agente, plataforma, esperado in (
            ("Chrome", ft.PagePlatform.ANDROID, True), ("Chrome", ft.PagePlatform.WINDOWS, True),
            ("Safari", ft.PagePlatform.IOS, False), ("Chrome MiFinanzasAPK/7", ft.PagePlatform.ANDROID, False),
        ):
            page = PaginaFalsa(390)
            page.client_user_agent, page.platform = agente, plataforma
            page.add = page.controls.append
            PantallaAcceso(page, self.c)
            self.assertEqual("Descargar para Android" in self.acciones(page.controls[0]), esperado, agente)

    def test_menu_completo(self):
        en_menu = [r for _, rutas in modulo_app.MENU for r in rutas]
        self.assertEqual(sorted(en_menu), sorted(PAGINAS))
        for pagina in PAGINAS:
            self.assertTrue(hasattr(self.app, f"page_{pagina}"))


class TestBase(unittest.TestCase):
    def test_leer_monto(self):
        for texto, valor in {
            "1500": 1500, "1,500": 1500, "1.500": 1500, "1,500.50": 1500.5, "1.500,50": 1500.5,
            "12,50": 12.5, " S/ 1,500 ": 1500, "0": 0, ".5": 0.5,
        }.items():
            self.assertEqual(base.leer_monto(texto), valor, texto)
        for malo in ("nan", "inf", "", "abc", "-5", "1e5", "1,50,00", None):
            with self.assertRaises(ValueError):
                base.leer_monto(malo)

    def test_hora_de_peru(self):
        with mock.patch.object(base, "datetime", wraps=datetime) as reloj:
            reloj.now.side_effect = lambda zona=None: datetime.fromisoformat("2027-01-01T01:00:00+00:00").astimezone(zona)
            self.assertEqual(base.clave_mes_actual(), "2026-12")

    def test_consejos(self):
        dia = datetime(2026, 5, 10)

        def consejo(ingreso, gasto, tope=0):
            d = base.datos_por_defecto()
            d["presupuestos"]["Comida"] = tope
            for tipo, monto in (("Ingreso", ingreso), ("Gasto", gasto)):
                if monto:
                    base.agregar_movimiento(d, tipo, "Comida", "x", monto, dia)
            return base.consejo_del_mes(d, "2026-05", lambda v: f"{v:.0f}")

        self.assertIn("**55%**", consejo(10000, 4500)[0])
        self.assertIn("**10%**", consejo(1000, 900)[0])
        self.assertEqual(consejo(100, 300)[1], "alerta")
        self.assertIn("**50**", consejo(1000, 150, 100)[0])
        self.assertIn("Registra tu primer", consejo(0, 0)[0])
        self.assertIn("Registra tus ingresos", consejo(0, 50)[0])

    def test_pdf(self):
        d = base.datos_por_defecto()
        for i in range(80):
            base.agregar_movimiento(d, "Gasto", "Comida", "ñandú 🍔 " * 8, 10.0, datetime(2026, 5, 1 + i % 30))
        for datos in (d, base.datos_por_defecto()):
            self.assertTrue(pdf_del_mes(datos, "2026-05", "ana", lambda v: f"€ {v:,.2f}").startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
