"""La app en sí: descargarla en el celular y compartirla."""
import re
from urllib.parse import quote, urlsplit

import flet as ft

from ..base import APP
from ..ui import (
    AZUL, CELESTE, SUAVE, VERDE, VERDE_OSCURO,
    boton, boton_borde, chip_icono, columna, tarjeta, texto,
)

# El APK lo compila y publica GitHub: .github/workflows/android.yml
ENLACE_APK = "https://github.com/jamesstudiope/mi-plata/releases/latest/download/mi-finanzas.apk"


def version_instalada(page):
    """Versión del APK desde el que se abrió la app, o None si es un navegador."""
    visto = re.search(r"MiFinanzasAPK/(\d+)", page.client_user_agent or "")
    return int(visto[1]) if visto else None


def es_iphone(page):
    return page.platform == ft.PagePlatform.IOS


def enlace_app(page):
    """La dirección pública con la que se entró a la app."""
    partes = urlsplit(page.url or "")
    local = partes.hostname in (None, "localhost", "127.0.0.1", "10.0.2.2")
    # Render recibe https y se lo pasa a la app como http.
    return f"{'http' if local else 'https'}://{partes.netloc}"


def abrir(url):
    return ft.OpenUrl(url, target=ft.UrlTarget.BLANK)


def ficha(titulo, detalle, icono, color, controles):
    return tarjeta(
        columna(
            [
                ft.Row(
                    [
                        chip_icono(icono, color, 46),
                        columna([texto(titulo, 16, negrita=True), texto(detalle, 13, SUAVE)], 2, expand=True),
                    ],
                    spacing=12,
                ),
                *controles,
            ],
            spacing=14,
        ),
        color,
    )


def pasos(lineas):
    return columna(
        [
            ft.Row(
                [texto(f"{i}.", 14, CELESTE, True), texto(linea, 14, expand=True)],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.START,
            )
            for i, linea in enumerate(lineas, 1)
        ],
        8,
    )


class PaginasAplicacion:
    # -------- DESCARGAR --------
    def page_descargar(self):
        version = version_instalada(self.page)
        if version:
            self.content.controls.append(
                ficha(
                    "Ya tienes la app instalada",
                    f"Versión 1.{version}. Las mejoras de las pantallas llegan solas; "
                    "descarga otra vez solo si algo no funciona.",
                    ft.Icons.CHECK_CIRCLE_OUTLINE, VERDE,
                    [ft.Row([boton("Descargar última versión", AZUL, None, ft.Icons.DOWNLOAD, action=abrir(ENLACE_APK))])],
                )
            )
            return
        android = ficha(
            "Celular Android",
            "Instala la app con su propio icono. Entras con tu mismo usuario y ves los mismos datos.",
            ft.Icons.ANDROID, VERDE,
            [
                ft.Row([boton("Descargar APK", VERDE_OSCURO, None, ft.Icons.DOWNLOAD, action=abrir(ENLACE_APK))]),
                pasos(
                    [
                        "Toca “Descargar APK” desde tu celular.",
                        "Abre el archivo mi-finanzas.apk cuando termine de bajar.",
                        "Si tu celular lo pide, permite instalar apps desde tu navegador.",
                        "Toca “Instalar” y entra con tu usuario.",
                    ]
                ),
                texto("Necesita internet, igual que la página web.", 12, SUAVE),
            ],
        )
        iphone = ficha(
            "iPhone",
            "El iPhone no acepta archivos APK, pero puedes poner la app en tu pantalla de inicio.",
            ft.Icons.PHONE_IPHONE, CELESTE,
            [pasos(["Abre esta página en Safari.", "Toca el botón Compartir.", "Elige “Agregar a inicio”."])],
        )
        self.content.controls += [iphone, android] if es_iphone(self.page) else [android, iphone]

    # -------- COMPARTIR --------
    def page_compartir(self):
        enlace = enlace_app(self.page)
        mensaje = f"Con {APP} anoto mis gastos y veo cuánto me queda. Crea tu cuenta gratis: {enlace}"
        botones = [
            boton(
                "Enviar por WhatsApp", VERDE_OSCURO, None, ft.Icons.CHAT,
                action=abrir(f"https://wa.me/?text={quote(mensaje)}"),
            ),
            boton(
                "Copiar enlace", AZUL, lambda _: self._toast("Enlace copiado.", VERDE_OSCURO), ft.Icons.CONTENT_COPY,
                action=ft.CopyToClipboard(enlace),
            ),
        ]
        # En una computadora no existe la ventana de compartir del celular.
        if version_instalada(self.page) or self.page.platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS):
            botones.append(
                boton_borde("Más opciones", None, ft.Icons.SHARE, CELESTE, action=ft.ShareText(mensaje, title=APP))
            )
        self.content.controls.append(
            ficha(
                f"Comparte {APP}",
                "Envía la app a tu familia o amigos. Cada persona crea su propia cuenta y nadie ve tus gastos.",
                ft.Icons.SHARE, CELESTE,
                [
                    ft.Container(
                        ft.Text(enlace, size=14, color=CELESTE, selectable=True),
                        padding=12, border_radius=12, bgcolor="#071447",
                    ),
                    ft.Row(botones, wrap=True, spacing=10, run_spacing=10),
                ],
            )
        )
