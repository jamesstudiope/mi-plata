"""Pantalla para entrar o crear una cuenta de usuario."""
import flet as ft

from .app import MiFinanzasApp
from .base import APP
from .cuentas import CLAVE_MIN, Cuentas, ErrorCuenta
from .paginas.aplicacion import ENLACE_APK, abrir, es_iphone, version_instalada
from .ui import CELESTE, FONDO, FONDO_2, FONDO_APP, SUAVE, VERDE_OSCURO, boton, campo, columna, tarjeta, texto


class PantallaAcceso:
    def __init__(self, page: ft.Page, cuentas: Cuentas):
        self.page = page
        self.cuentas = cuentas
        page.title = APP
        page.theme_mode = ft.ThemeMode.DARK
        page.bgcolor = FONDO
        page.theme = page.dark_theme = ft.Theme(
            color_scheme=ft.ColorScheme(
                primary=CELESTE, on_primary=FONDO, surface=FONDO_2,
                surface_container=FONDO_2, surface_container_high=FONDO_2,
            )
        )
        # Para que el calendario de elegir fecha salga en español.
        page.locale_configuration = ft.LocaleConfiguration(
            supported_locales=[ft.Locale("es", "PE")], current_locale=ft.Locale("es", "PE")
        )
        page.padding = 0
        self.mostrar()

    def mostrar(self, registro=False):
        self.page.controls.clear()
        self.e_usuario = campo("Usuario", autofocus=True)
        self.e_clave = campo("Contraseña", clave=True, on_submit=None if registro else self._entrar)
        self.e_repite = campo("Repite la contraseña", clave=True, on_submit=self._registrar)
        self.lbl_error = texto("", 13, "#FF9DAE")

        controles = [
            ft.Container(
                ft.Image(src="logo.png", height=72, fit=ft.BoxFit.CONTAIN, semantics_label=APP),
                alignment=ft.Alignment.CENTER,
            ),
            texto("Crea tu cuenta" if registro else "Entra a tu cuenta", 18, negrita=True,
                  text_align=ft.TextAlign.CENTER),
            self.e_usuario,
            self.e_clave,
        ]
        if registro:
            controles += [
                self.e_repite,
                texto(f"Mínimo {CLAVE_MIN} caracteres. Guárdala bien: no se puede recuperar desde la app.", 12, SUAVE),
            ]
        controles += [
            self.lbl_error,
            boton(
                "Crear cuenta" if registro else "Entrar",
                VERDE_OSCURO,
                self._registrar if registro else self._entrar,
            ),
            ft.TextButton(
                "Ya tengo cuenta" if registro else "Crear una cuenta nueva",
                on_click=lambda _: self.mostrar(registro=not registro),
            ),
        ]
        if not (version_instalada(self.page) or es_iphone(self.page)):
            controles.append(
                ft.TextButton("Descargar para Android", icon=ft.Icons.ANDROID, action=abrir(ENLACE_APK))
            )
        ficha = tarjeta(columna(controles, 14), padding=22)
        ficha.width = 400
        self.page.add(
            ft.Container(
                ft.Column(
                    [ft.Container(ficha, alignment=ft.Alignment.TOP_CENTER, padding=ft.Padding.only(left=14, right=14, top=40, bottom=20))],
                    scroll=ft.ScrollMode.AUTO,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                expand=True,
                gradient=FONDO_APP,
            )
        )

    def _entrar(self, _):
        self._abrir_con(lambda: self.cuentas.entrar(self.e_usuario.value, self.e_clave.value))

    def _registrar(self, _):
        def crear():
            if self.e_clave.value != self.e_repite.value:
                raise ErrorCuenta("Las contraseñas no coinciden.")
            return self.cuentas.registrar(self.e_usuario.value, self.e_clave.value)

        self._abrir_con(crear)

    def _abrir_con(self, accion):
        try:
            usuario_id, usuario = accion()
        except ErrorCuenta as ex:
            self.lbl_error.value = str(ex)
            self.page.update()
            return
        MiFinanzasApp(self.page, self.cuentas, usuario_id, usuario, al_salir=self.mostrar)
