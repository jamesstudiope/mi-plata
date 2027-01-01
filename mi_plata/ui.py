"""Colores y piezas visuales que comparten todas las pantallas."""
import flet as ft

from .base import ICONO_MAP

FONDO = "#020823"
FONDO_2 = "#06164A"
BARRA = "#030B2E"
CAMPO = "#071447"
TEXTO = "#F8FAFC"
SUAVE = "#A9B8DC"
BORDE = "#2B5BD7"

AZUL = "#2F7BFF"
CELESTE = "#19C8F5"
VERDE = "#10E08C"
VERDE_OSCURO = "#07955C"
TURQUESA = "#12D6C5"
ROJO = "#FF4D67"
ROJO_OSCURO = "#D3213F"
AMARILLO = "#FFC928"
MORADO = "#B14CFF"

NEGRITA = ft.FontWeight.BOLD


def alfa(color, opacidad):
    return ft.Colors.with_opacity(opacidad, color)


def degradado(*colores, vertical=False):
    return ft.LinearGradient(
        colors=list(colores),
        begin=ft.Alignment.TOP_CENTER if vertical else ft.Alignment.TOP_LEFT,
        end=ft.Alignment.BOTTOM_CENTER if vertical else ft.Alignment.BOTTOM_RIGHT,
    )


FONDO_APP = degradado(FONDO, FONDO_2, FONDO, vertical=True)


def tam(contenido, ancho, maximo, minimo=9):
    """Tamaño de letra para que el texto quepa en una línea de ese ancho."""
    return max(minimo, min(maximo, ancho / max(1, len(contenido)) / 0.57))


def texto(valor, size=13, color=TEXTO, negrita=False, **kw):
    return ft.Text(valor, size=size, color=color, weight=NEGRITA if negrita else None, **kw)


def imagen(nombre, lado=28):
    return ft.Image(src=nombre, width=lado, height=lado, exclude_from_semantics=True)


def icono_categoria(categoria, lado=28):
    return imagen(ICONO_MAP.get(categoria, "iconos/otros.png"), lado)


def tarjeta(contenido, color=BORDE, on_click=None, padding=14, intenso=False, **kw):
    """Tarjeta con borde brillante. intenso=True la pinta más del color dado."""
    return ft.Container(
        content=contenido,
        padding=padding,
        border_radius=16,
        gradient=degradado(alfa(color, 0.55), alfa(color, 0.14))
        if intenso
        else degradado("#0B1F63", "#051038"),
        border=ft.Border.all(1.2, alfa(color, 0.95 if intenso else 0.75)),
        shadow=ft.BoxShadow(blur_radius=14, color=alfa(color, 0.28), blur_style=ft.BlurStyle.OUTER),
        on_click=on_click,
        ink=on_click is not None,
        **kw,
    )


def titulo_tarjeta(valor, icono=None, derecha=None):
    """icono: ruta de una imagen o cualquier control."""
    izquierda = [imagen(icono, 28) if isinstance(icono, str) else icono] if icono else []
    izquierda.append(texto(valor, 16, negrita=True, expand=True))
    return ft.Row(izquierda + ([derecha] if derecha else []), spacing=10)


def chip_icono(icono, color, lado=40):
    return ft.Container(
        ft.Icon(icono, color=color, size=lado * 0.58),
        width=lado,
        height=lado,
        border_radius=lado * 0.3,
        alignment=ft.Alignment.CENTER,
        bgcolor=alfa(color, 0.16),
        border=ft.Border.all(1, alfa(color, 0.6)),
    )


def barra(pct, color, alto=10):
    lleno = round(max(0.0, min(100.0, pct)) * 10)
    partes = []
    if lleno:
        partes.append(
            ft.Container(
                expand=lleno,
                height=alto,
                border_radius=alto / 2,
                gradient=ft.LinearGradient(colors=[color, alfa(color, 0.72)]),
                shadow=ft.BoxShadow(blur_radius=6, color=alfa(color, 0.45)),
            )
        )
    if lleno < 1000:
        partes.append(ft.Container(expand=1000 - lleno, height=alto))
    return ft.Container(
        ft.Row(partes, spacing=0), bgcolor="#020A2C", height=alto, border_radius=alto / 2
    )


def boton(valor, color, on_click, icono=None, color_texto=TEXTO, **kw):
    return ft.FilledButton(
        valor,
        icon=icono,
        on_click=on_click,
        style=ft.ButtonStyle(
            bgcolor=color,
            color=color_texto,
            icon_color=color_texto,
            padding=ft.Padding.symmetric(horizontal=20, vertical=14),
            text_style=ft.TextStyle(weight=NEGRITA, size=14),
        ),
        **kw,
    )


def boton_borde(valor, on_click, icono=None, color=AZUL, **kw):
    return ft.OutlinedButton(
        valor,
        icon=icono,
        on_click=on_click,
        style=ft.ButtonStyle(
            color=TEXTO, icon_color=color, side=ft.BorderSide(1.2, color), bgcolor=alfa(color, 0.12)
        ),
        **kw,
    )


def boton_icono(icono, color, ayuda, on_click):
    return ft.IconButton(
        icon=icono, icon_color=color, icon_size=20, tooltip=ayuda, on_click=on_click,
        width=38, height=38, padding=6,
    )


def _borde_campo():
    return ft.OutlineInputBorder(side=ft.BorderSide(1, BORDE), border_radius=12)


def campo(label, value="", numero=False, clave=False, **kw):
    if numero:
        kw["keyboard_type"] = ft.KeyboardType.NUMBER
    if clave:
        kw.update(password=True, can_reveal_password=True)
    return ft.TextField(
        label=label,
        value=value,
        color=TEXTO,
        filled=True,
        fill_color=CAMPO,
        border=_borde_campo(),
        label_style=ft.TextStyle(color=SUAVE),
        **kw,
    )


def lista(label, value, opciones, on_change=None, llenar=True, **kw):
    """Lista desplegable. opciones: textos o pares (valor, texto)."""
    dd = ft.Dropdown(
        label=label,
        value=value,
        options=[
            ft.dropdown.Option(key=str(o[0]), text=o[1])
            if isinstance(o, tuple)
            else ft.dropdown.Option(o)
            for o in opciones
        ],
        color=TEXTO,
        filled=True,
        fill_color=CAMPO,
        bgcolor="#0B1F63",
        border=_borde_campo(),
        label_style=ft.TextStyle(color=SUAVE),
        expand=llenar,
        **kw,
    )
    if on_change:
        dd.on_select = on_change
    return dd


def fila_igual(controles, spacing=14):
    """Tarjetas lado a lado, todas con la misma altura."""
    return ft.Row(
        controles,
        spacing=spacing,
        intrinsic_height=True,
        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
    )


def columna(controles, spacing=10, **kw):
    kw.setdefault("horizontal_alignment", ft.CrossAxisAlignment.STRETCH)
    # Una lista desplegable solo ocupa todo el ancho si está dentro de una fila.
    controles = [
        ft.Row([c], visible=c.visible) if isinstance(c, ft.Dropdown) else c for c in controles
    ]
    return ft.Column(controles, spacing=spacing, **kw)


def vacio(mensaje, icono=ft.Icons.INBOX_OUTLINED):
    return tarjeta(
        ft.Row([ft.Icon(icono, color=SUAVE), texto(mensaje, color=SUAVE, expand=True)], spacing=12)
    )


def resaltado(mensaje, size=14, color=AMARILLO):
    """Texto donde lo escrito entre ** va en negrita y de color."""
    return ft.Text(
        spans=[
            ft.TextSpan(
                parte,
                ft.TextStyle(color=color if i % 2 else TEXTO, weight=NEGRITA if i % 2 else None, size=size),
            )
            for i, parte in enumerate(mensaje.split("**"))
            if parte
        ]
    )
