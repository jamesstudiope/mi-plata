import csv
import io
import json
import os
import re
from datetime import datetime
import flet as ft
import flet_charts as fch

from mi_plata.cuentas import CLAVE_MIN, Cuentas, ErrorCuenta

# =========================
# CONFIGURACIÓN Y PALETA
# =========================
APP_TITLE = "MI PLATA 💰"

BG_MAIN = "#0B1120"
BG_SIDEBAR = "#0F172A"
BG_CARD = "#1E293B"
BG_INPUT = "#0F172A"
TEXT_MAIN = "#F8FAFC"
TEXT_MUTED = "#94A3B8"

ACCENT_BLUE = "#3B82F6"
ACCENT_GREEN = "#10B981"
ACCENT_GREEN_DARK = "#059669"
ACCENT_RED = "#EF4444"
ACCENT_RED_DARK = "#DC2626"
ACCENT_AMBER = "#F59E0B"
ACCENT_PURPLE = "#A855F7"
ACCENT_CYAN = "#06B6D4"

CATEGORIAS = [
    ("Comida", "🍔", "#F59E0B"),
    ("Transporte", "🚌", "#3B82F6"),
    ("Ropa", "👕", "#A855F7"),
    ("Diversión", "🎮", "#10B981"),
    ("Alquiler", "🏠", "#EF4444"),
    ("Otros", "📦", "#06B6D4"),
]
COLOR_MAP = {nombre: color for nombre, _, color in CATEGORIAS}
EMOJI_MAP = {nombre: emoji for nombre, emoji, _ in CATEGORIAS}

MESES_ES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]


def truncar(texto, max_len=28):
    texto = (texto or "").strip()
    if len(texto) <= max_len:
        return texto
    return texto[: max_len - 1].rstrip() + "…"


def leer_monto(texto):
    """Convierte lo que escribe el usuario en un monto con 2 decimales.

    Acepta coma o punto: "1500", "1,500", "1,500.50", "1.500,50", "12,50".
    Un separador seguido de exactamente 3 cifras se toma como miles
    ("1,500" y "1.500" son mil quinientos), salvo que empiece en 0 ("0.500").
    Lanza ValueError si el texto no es un monto claro.
    """
    limpio = re.sub(r"^(S/\.?|MX\$|\$|€)\s*", "", str(texto or "").strip(), flags=re.IGNORECASE)
    if re.fullmatch(r"[0-9]{1,15}", limpio):
        return float(limpio)
    if re.fullmatch(r"[1-9][0-9]{0,2}(,[0-9]{3}){1,4}(\.[0-9]{1,2})?", limpio):
        return float(limpio.replace(",", ""))
    if re.fullmatch(r"[1-9][0-9]{0,2}(\.[0-9]{3}){1,4}(,[0-9]{1,2})?", limpio):
        return float(limpio.replace(".", "").replace(",", "."))
    if re.fullmatch(r"([0-9]{0,15}[.,][0-9]{1,2}|0[.,][0-9]+)", limpio):
        return round(float(limpio.replace(",", ".")), 2)
    raise ValueError(f"Monto no válido: {texto!r}")


class ErrorCambio(Exception):
    """El cambio ya no se puede hacer; el texto se muestra al usuario."""


def buscar_por_id(lista, id_, que):
    for item in lista:
        if item.get("id") == id_:
            return item
    raise ErrorCambio(f"{que} ya no existe: se borró en otro dispositivo.")


def siguiente_id(lista):
    return max([x.get("id", 0) for x in lista] + [0]) + 1


def agregar_movimiento(datos, tipo, categoria, concepto, monto, mes):
    ahora = datetime.now()
    usados = {m.get("id") for m in datos["movimientos"]}
    nuevo_id = int(ahora.timestamp() * 1000)
    while nuevo_id in usados:
        nuevo_id += 1
    datos["movimientos"].append(
        {
            "id": nuevo_id,
            "tipo": tipo,
            "categoria": categoria,
            "concepto": concepto,
            "monto": round(monto, 2),
            "fecha": ahora.strftime("%d/%m/%Y - %H:%M"),
            "mes": mes,
        }
    )


def clave_mes_actual():
    ahora = datetime.now()
    return f"{ahora.year}-{ahora.month:02d}"


def mes_anterior(clave):
    try:
        y, m = map(int, clave.split("-"))
        if m == 1:
            return f"{y - 1}-12"
        return f"{y}-{m - 1:02d}"
    except Exception:
        return clave


def etiqueta_mes(clave):
    try:
        y, m = clave.split("-")
        return f"{MESES_ES[int(m) - 1]} de {y}"
    except Exception:
        return clave


def datos_por_defecto():
    return {
        "movimientos": [],
        "metas": [
            {
                "id": 1,
                "nombre": "Mi primera meta",
                "objetivo": 1000.0,
                "ahorrado": 0.0,
            }
        ],
        "meta_activa_id": 1,
        "presupuestos": {
            "Comida": 0.0,
            "Transporte": 0.0,
            "Ropa": 0.0,
            "Diversión": 0.0,
            "Alquiler": 0.0,
            "Otros": 0.0,
        },
        "recurrentes": [],
        "deudas": [],
        "ajustes": {
            "moneda": "S/",
            "sonidos": True,
            "confirmaciones": True,
            "descontar_meta_del_saldo": True,
        },
    }


def normalizar_datos(data):
    base = datos_por_defecto()
    if not isinstance(data, dict):
        return base

    movs = data.get("movimientos")
    base["movimientos"] = movs if isinstance(movs, list) else []

    metas = data.get("metas")
    if isinstance(metas, list) and metas:
        base["metas"] = metas
    elif isinstance(data.get("meta"), dict):
        m = data["meta"]
        base["metas"] = [
            {
                "id": 1,
                "nombre": m.get("nombre", "Mi meta"),
                "objetivo": float(m.get("objetivo", 400.0) or 400.0),
                "ahorrado": float(m.get("ahorrado", 0.0) or 0.0),
            }
        ]

    activa = data.get("meta_activa_id")
    ids = [m.get("id") for m in base["metas"]]
    base["meta_activa_id"] = activa if activa in ids else base["metas"][0].get("id", 1)

    pres = data.get("presupuestos")
    if isinstance(pres, dict):
        for nombre, _, _ in CATEGORIAS:
            try:
                base["presupuestos"][nombre] = max(0.0, float(pres.get(nombre, 0.0) or 0.0))
            except (TypeError, ValueError):
                base["presupuestos"][nombre] = 0.0

    rec = data.get("recurrentes")
    base["recurrentes"] = rec if isinstance(rec, list) else []

    deudas = data.get("deudas")
    base["deudas"] = deudas if isinstance(deudas, list) else []

    aj = data.get("ajustes")
    if isinstance(aj, dict):
        base["ajustes"]["moneda"] = str(aj.get("moneda") or "S/").strip()
        base["ajustes"]["sonidos"] = bool(aj.get("sonidos", True))
        base["ajustes"]["confirmaciones"] = bool(aj.get("confirmaciones", True))
        base["ajustes"]["descontar_meta_del_saldo"] = bool(
            aj.get("descontar_meta_del_saldo", True)
        )

    return base


# =========================
# COMPONENTES VISUALES FLET
# =========================
def barra_progreso(pct, color, height=12, bg=BG_INPUT):
    valor = max(0.0, min(1.0, float(pct) / 100.0))
    return ft.ProgressBar(
        value=valor,
        color=color,
        bgcolor=bg,
        height=height,
        border_radius=8,
    )


def card_box(content, bg=BG_CARD, padding=16):
    return ft.Container(
        content=content,
        bgcolor=bg,
        padding=padding,
        border_radius=14,
        border=ft.Border.all(1, "#334155"),
    )


def boton_relleno(texto, bgcolor, on_click, icon=None):
    return ft.FilledButton(
        texto,
        icon=icon,
        on_click=on_click,
        style=ft.ButtonStyle(
            bgcolor=bgcolor,
            color=TEXT_MAIN,
        ),
    )


def campo_clave(label, on_submit=None):
    return ft.TextField(
        label=label,
        password=True,
        can_reveal_password=True,
        bgcolor=BG_INPUT,
        color=TEXT_MAIN,
        on_submit=on_submit,
    )


def crear_dropdown(
    label,
    value,
    options,
    on_change=None,
    width=None,
    expand=False,
    dense=False,
    bgcolor=BG_INPUT,
    color=TEXT_MAIN,
    border_color=None,
):
    kwargs = {
        "label": label,
        "value": value,
        "options": options,
        "bgcolor": bgcolor,
        "color": color,
    }
    if width is not None:
        kwargs["width"] = width
    if expand:
        kwargs["expand"] = True
    if dense:
        kwargs["dense"] = True
    if border_color is not None:
        kwargs["border_color"] = border_color

    dd = ft.Dropdown(**kwargs)
    if on_change is not None:
        # En Flet 1.x se usa on_select; si el build expone on_change, se conecta como respaldo.
        if hasattr(dd, "on_select"):
            dd.on_select = on_change
        else:
            setattr(dd, "on_change", on_change)
    return dd


# =========================
# APP PRINCIPAL (FLET 1.1.4)
# =========================
class MiPlataApp:
    def __init__(self, page: ft.Page, cuentas: Cuentas, usuario_id, usuario, al_salir):
        self.page = page
        self.cuentas = cuentas
        self.usuario_id = usuario_id
        self.usuario = usuario
        self.al_salir = al_salir
        self.page.title = APP_TITLE
        self.page.theme_mode = ft.ThemeMode.DARK
        self.page.bgcolor = BG_MAIN
        self.page.padding = 12

        self.datos = normalizar_datos(cuentas.cargar_datos(usuario_id))
        self.cierres = cuentas.cargar_cierres(usuario_id)
        self.mes_seleccionado = clave_mes_actual()
        self.pagina_actual = "inicio"

        self.filtro_texto = ""
        self.filtro_tipo = "Todos"
        self.filtro_cat = "Todas"

        self.dropdown_mes = crear_dropdown(
            label="Mes",
            value=self.mes_seleccionado,
            options=[ft.dropdown.Option(m) for m in self._meses_disponibles()],
            width=130,
            dense=True,
            bgcolor=BG_CARD,
            color=ACCENT_CYAN,
            border_color="#334155",
            on_change=self._on_cambio_mes,
        )
        self.lbl_titulo = ft.Text(
            "Inicio", size=22, weight=ft.FontWeight.BOLD, color=TEXT_MAIN
        )
        self.content = ft.Column(expand=True, spacing=12, scroll=ft.ScrollMode.AUTO)

        nav = ft.NavigationBar(
            bgcolor=BG_SIDEBAR,
            selected_index=0,
            destinations=[
                ft.NavigationBarDestination(icon=ft.Icons.HOME_OUTLINED, label="Inicio"),
                ft.NavigationBarDestination(icon=ft.Icons.ADD_CIRCLE_OUTLINE, label="Agregar"),
                ft.NavigationBarDestination(icon=ft.Icons.RECEIPT_LONG, label="Historial"),
                ft.NavigationBarDestination(icon=ft.Icons.FLAG_OUTLINED, label="Metas"),
                ft.NavigationBarDestination(icon=ft.Icons.MENU, label="Más"),
            ],
        )
        if hasattr(nav, "on_change"):
            nav.on_change = self._on_nav_change
        elif hasattr(nav, "on_destination_change"):
            nav.on_destination_change = self._on_nav_change
        self.page.navigation_bar = nav

        self.page.add(
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Column(
                        spacing=0,
                        controls=[
                            ft.Text("💰 MI PLATA", size=12, color=ACCENT_CYAN, weight=ft.FontWeight.BOLD),
                            self.lbl_titulo,
                        ],
                    ),
                    self.dropdown_mes,
                ],
            ),
            ft.Divider(height=1, color="#1E293B"),
            self.content,
        )

        self.page.pubsub.subscribe_topic(self._canal(), self._al_cambiar_en_otro)
        self.mostrar_pagina("inicio")

    # -------- DATOS COMPARTIDOS ENTRE DISPOSITIVOS --------
    def _canal(self):
        return f"cuenta-{self.usuario_id}"

    def _avisar(self):
        self.page.pubsub.send_others_on_topic(self._canal(), "cambio")

    async def _al_cambiar_en_otro(self, _canal, _mensaje):
        """Otro dispositivo de esta cuenta guardó algo: se muestra al momento."""
        # En las pantallas con formularios no se redibuja, para no borrar lo que
        # se está escribiendo; ahí los datos se releen al guardar o al cambiar.
        if self.pagina_actual in ("inicio", "historial", "estadisticas"):
            self.mostrar_pagina(self.pagina_actual)

    def _recargar(self):
        try:
            self.datos = normalizar_datos(self.cuentas.cargar_datos(self.usuario_id))
            self.cierres = self.cuentas.cargar_cierres(self.usuario_id)
        except ErrorCuenta as ex:
            self._toast(str(ex), ACCENT_RED_DARK)

    def _modificar(self, cambio):
        """Aplica cambio(datos) sobre lo último guardado, no sobre lo que se ve.

        Así no se pisa lo que otro dispositivo haya guardado mientras tanto.
        Devuelve False, con aviso en pantalla, si no se pudo.
        """

        def aplicar(guardados):
            datos = normalizar_datos(guardados)
            cambio(datos)
            return datos

        try:
            self.datos = self.cuentas.modificar_datos(self.usuario_id, aplicar)
        except ErrorCambio as ex:
            self._toast(str(ex), ACCENT_RED_DARK)
            self.mostrar_pagina(self.pagina_actual)
            return False
        except ErrorCuenta as ex:
            self._toast(str(ex), ACCENT_RED_DARK)
            return False
        self._avisar()
        return True

    def _salir(self):
        self.page.pubsub.unsubscribe_all()
        self.al_salir()

    def moneda(self):
        return self.datos["ajustes"].get("moneda", "S/")

    def confirmaciones_activas(self):
        return bool(self.datos["ajustes"].get("confirmaciones", True))

    def descontar_meta_del_saldo(self):
        return bool(self.datos["ajustes"].get("descontar_meta_del_saldo", True))

    def formato_dinero(self, valor):
        return f"{self.moneda()} {float(valor):,.2f}"

    def _meta_activa(self):
        metas = self.datos["metas"]
        activa_id = self.datos.get("meta_activa_id")
        for m in metas:
            if m.get("id") == activa_id:
                return m
        return metas[0]

    def _meses_disponibles(self):
        meses = {clave_mes_actual()}
        for m in self.datos["movimientos"]:
            if m.get("mes"):
                meses.add(m["mes"])
        return sorted(meses, reverse=True)

    def _movimientos_mes(self, clave_mes=None):
        mes = clave_mes or self.mes_seleccionado
        return [m for m in self.datos["movimientos"] if m.get("mes") == mes]

    def _resumen_de_mes(self, clave_mes):
        movs = self._movimientos_mes(clave_mes)
        ingresos = sum(float(m["monto"]) for m in movs if m["tipo"] == "Ingreso")
        gastos = sum(float(m["monto"]) for m in movs if m["tipo"] == "Gasto")
        saldo = ingresos - gastos
        por_cat = {}
        for m in movs:
            if m["tipo"] == "Gasto":
                cat = m.get("categoria", "Otros")
                por_cat[cat] = por_cat.get(cat, 0.0) + float(m["monto"])
        return ingresos, gastos, saldo, por_cat, movs

    def _resumen_mes(self):
        return self._resumen_de_mes(self.mes_seleccionado)

    def _toast(self, texto, color=BG_CARD):
        snack = ft.SnackBar(
            content=ft.Text(texto, color=TEXT_MAIN),
            bgcolor=color,
        )
        if hasattr(self.page, "show_dialog"):
            try:
                self.page.show_dialog(snack)
                return
            except Exception:
                pass
        self.page.overlay.append(snack)
        snack.open = True
        self.page.update()

    def _refrescar_selector_mes(self):
        meses = self._meses_disponibles()
        if self.mes_seleccionado not in meses:
            self.mes_seleccionado = clave_mes_actual()
        self.dropdown_mes.options = [ft.dropdown.Option(m) for m in meses]
        self.dropdown_mes.value = self.mes_seleccionado

    def _on_cambio_mes(self, e):
        valor = getattr(e.control, "value", None) or getattr(e, "data", None)
        if valor:
            self.mes_seleccionado = valor
            self.mostrar_pagina(self.pagina_actual)

    def _on_nav_change(self, e):
        idx = getattr(e.control, "selected_index", None)
        if idx is None:
            idx = int(getattr(e, "data", 0) or 0)
        rutas = ["inicio", "agregar", "historial", "metas", "mas"]
        self.mostrar_pagina(rutas[idx])

    def _abrir_dialogo(self, dialog: ft.AlertDialog):
        if hasattr(self.page, "show_dialog"):
            try:
                self.page.show_dialog(dialog)
                return
            except Exception:
                pass
        self.page.overlay.append(dialog)
        dialog.open = True
        self.page.update()

    def _cerrar_dialogo(self, dialog: ft.AlertDialog):
        dialog.open = False
        self.page.update()

    def _confirmar(self, titulo, mensaje, on_ok):
        if not self.confirmaciones_activas():
            on_ok()
            return
        dlg = ft.AlertDialog(modal=True, title=ft.Text(titulo), content=ft.Text(mensaje))
        dlg.actions = [
            ft.TextButton("Cancelar", on_click=lambda _: self._cerrar_dialogo(dlg)),
            boton_relleno(
                "Sí, continuar",
                ACCENT_RED_DARK,
                on_click=lambda _: (self._cerrar_dialogo(dlg), on_ok()),
            ),
        ]
        self._abrir_dialogo(dlg)

    # -------- NAVEGACIÓN --------
    def mostrar_pagina(self, pagina):
        self._recargar()
        self._refrescar_selector_mes()
        self.pagina_actual = pagina
        nav_map = {
            "inicio": 0,
            "agregar": 1,
            "historial": 2,
            "metas": 3,
            "mas": 4,
            "recurrentes": 4,
            "estadisticas": 4,
            "deudas": 4,
            "ajustes": 4,
        }
        if self.page.navigation_bar and pagina in nav_map:
            self.page.navigation_bar.selected_index = nav_map[pagina]

        titulos = {
            "inicio": "Inicio",
            "agregar": "Agregar Movimiento",
            "recurrentes": "Movimientos Recurrentes",
            "estadisticas": "Estadísticas y Comparativa",
            "historial": "Historial de Movimientos",
            "metas": "Metas de Ahorro",
            "deudas": "Deudas y Préstamos",
            "ajustes": "Ajustes, Respaldo y Cierres",
            "mas": "Más opciones",
        }
        self.lbl_titulo.value = titulos.get(pagina, "MI PLATA")
        self.content.controls.clear()
        getattr(self, f"page_{pagina}")()
        self.page.update()

    # -------- MENÚ "MÁS" --------
    def page_mas(self):
        opciones = [
            ("🔁 Recurrentes", "Plantillas fijas mensuales", "recurrentes", ACCENT_CYAN),
            ("📊 Estadísticas", "Comparativa y % por categoría", "estadisticas", ACCENT_BLUE),
            ("🤝 Deudas y Préstamos", "Por cobrar, por pagar y abonos", "deudas", ACCENT_AMBER),
            ("⚙️ Ajustes y Respaldos", "Moneda, presupuestos, JSON, CSV", "ajustes", ACCENT_PURPLE),
        ]
        for titulo, sub, ruta, color in opciones:
            self.content.controls.append(
                card_box(
                    ft.ListTile(
                        title=ft.Text(titulo, weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        subtitle=ft.Text(sub, color=TEXT_MUTED),
                        trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT, color=color),
                        on_click=lambda _, r=ruta: self.mostrar_pagina(r),
                    ),
                    padding=6,
                )
            )

        self.content.controls.append(
            card_box(
                ft.Column(
                    spacing=8,
                    controls=[
                        boton_relleno(
                            "📋 Reporte Rápido",
                            "#0F766E",
                            on_click=lambda _: self.abrir_reporte_rapido(),
                        ),
                        boton_relleno(
                            "🔒 Cerrar Mes",
                            "#1D4ED8",
                            on_click=lambda _: self.cerrar_mes_actual(),
                        ),
                        boton_relleno(
                            "🗑️ Borrar Mes Actual",
                            ACCENT_RED_DARK,
                            on_click=lambda _: self.borrar_mes_actual(),
                        ),
                    ],
                )
            )
        )

        self.content.controls.append(
            card_box(
                ft.Column(
                    spacing=8,
                    controls=[
                        ft.Text(f"👤 {self.usuario}", weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        ft.Row(
                            wrap=True,
                            controls=[
                                ft.OutlinedButton(
                                    "Cambiar contraseña",
                                    on_click=lambda _: self.cambiar_clave(),
                                ),
                                ft.OutlinedButton(
                                    "Cerrar sesión",
                                    icon=ft.Icons.LOGOUT,
                                    on_click=lambda _: self._salir(),
                                ),
                            ],
                        ),
                    ],
                )
            )
        )

    def cambiar_clave(self):
        e_actual = campo_clave("Contraseña actual")
        e_nueva = campo_clave("Contraseña nueva")
        e_repite = campo_clave("Repite la contraseña nueva")
        error = ft.Text("", color=ACCENT_RED, size=12)
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Cambiar contraseña"),
            content=ft.Column([e_actual, e_nueva, e_repite, error], tight=True),
        )

        def guardar(_):
            try:
                if e_nueva.value != e_repite.value:
                    raise ErrorCuenta("Las contraseñas nuevas no coinciden.")
                self.cuentas.cambiar_clave(self.usuario, e_actual.value, e_nueva.value)
            except ErrorCuenta as ex:
                error.value = str(ex)
                self.page.update()
                return
            self._cerrar_dialogo(dlg)
            self._toast("Contraseña cambiada.", ACCENT_GREEN_DARK)

        dlg.actions = [
            ft.TextButton("Cancelar", on_click=lambda _: self._cerrar_dialogo(dlg)),
            boton_relleno("Guardar", ACCENT_GREEN_DARK, on_click=guardar),
        ]
        self._abrir_dialogo(dlg)

    # -------- PÁGINA 1: INICIO --------
    def page_inicio(self):
        ingresos, gastos, saldo, por_cat, movs = self._resumen_mes()

        self.content.controls.append(
            card_box(
                ft.Column(
                    spacing=6,
                    controls=[
                        ft.Text("SALDO DISPONIBLE", size=11, color="#93C5FD", weight=ft.FontWeight.BOLD),
                        ft.Text(
                            self.formato_dinero(saldo),
                            size=30,
                            weight=ft.FontWeight.BOLD,
                            color=TEXT_MAIN if saldo >= 0 else "#FCA5A5",
                        ),
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(f"⬆ Ganado: {self.formato_dinero(ingresos)}", color=ACCENT_GREEN, weight=ft.FontWeight.BOLD, size=13),
                                ft.Text(f"⬇ Gastado: {self.formato_dinero(gastos)}", color=ACCENT_RED, weight=ft.FontWeight.BOLD, size=13),
                            ],
                        ),
                    ],
                ),
                bg="#172554",
            )
        )

        # Meta activa
        meta = self._meta_activa()
        objetivo = max(1.0, float(meta.get("objetivo", 400.0)))
        ahorrado = float(meta.get("ahorrado", 0.0))
        pct_meta = min(100.0, (ahorrado / objetivo) * 100.0)
        alcanzado = ahorrado >= objetivo
        faltante = max(0.0, objetivo - ahorrado)

        self.content.controls.append(
            card_box(
                ft.Column(
                    spacing=6,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(
                                    f"🎯 Meta: {truncar(meta.get('nombre', 'Mi meta'), 22)}",
                                    weight=ft.FontWeight.BOLD,
                                    color=TEXT_MAIN,
                                ),
                                ft.Text(
                                    f"{pct_meta:.0f}%",
                                    weight=ft.FontWeight.BOLD,
                                    color=ACCENT_GREEN if alcanzado else ACCENT_AMBER,
                                ),
                            ],
                        ),
                        barra_progreso(pct_meta, ACCENT_GREEN if alcanzado else ACCENT_AMBER, height=12),
                        ft.Text(
                            f"{self.formato_dinero(ahorrado)} / {self.formato_dinero(objetivo)}  •  "
                            + ("🎉 ¡Meta alcanzada!" if alcanzado else f"Te faltan {self.formato_dinero(faltante)}"),
                            size=12,
                            color=ACCENT_GREEN if alcanzado else TEXT_MUTED,
                        ),
                        boton_relleno(
                            "➕ Aportar a mi meta",
                            ACCENT_GREEN_DARK,
                            on_click=lambda _: self.aportar_a_meta(),
                        ),
                    ],
                )
            )
        )

        # Gastos por categoría
        cat_controls = [
            ft.Text("Gastos por categoría", size=15, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)
        ]
        if gastos <= 0:
            cat_controls.append(
                ft.Text(
                    "Aún no registras gastos este mes. Usa 'Agregar' o 'Recurrentes'.",
                    color=TEXT_MUTED,
                    size=12,
                )
            )
        else:
            for cat, monto in sorted(por_cat.items(), key=lambda x: x[1], reverse=True)[:6]:
                pct = (monto / gastos) * 100.0
                color = COLOR_MAP.get(cat, ACCENT_CYAN)
                emoji = EMOJI_MAP.get(cat, "📦")
                pres = float(self.datos["presupuestos"].get(cat, 0.0) or 0.0)

                alerta_txt = ""
                barra_color = color
                if pres > 0:
                    uso = (monto / pres) * 100.0
                    if uso >= 100:
                        barra_color = ACCENT_RED
                        alerta_txt = f" · ¡Excedido {uso:.0f}%!"
                    elif uso >= 80:
                        barra_color = ACCENT_AMBER
                        alerta_txt = f" · {uso:.0f}% tope"

                cat_controls.append(
                    ft.Column(
                        spacing=4,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(
                                        f"{emoji} {cat}{alerta_txt}",
                                        color=barra_color if alerta_txt else TEXT_MAIN,
                                        weight=ft.FontWeight.BOLD,
                                        size=13,
                                    ),
                                    ft.Text(
                                        f"{pct:.0f}% · {self.formato_dinero(monto)}",
                                        color=color,
                                        weight=ft.FontWeight.BOLD,
                                        size=12,
                                    ),
                                ],
                            ),
                            barra_progreso(pct, barra_color, height=11),
                        ],
                    )
                )
        self.content.controls.append(card_box(ft.Column(spacing=8, controls=cat_controls)))

        # Últimos movimientos
        ult_controls = [
            ft.Text("Últimos movimientos", size=14, weight=ft.FontWeight.BOLD, color=TEXT_MAIN)
        ]
        if not movs:
            ult_controls.append(ft.Text("Sin movimientos en este mes.", color=TEXT_MUTED, size=12))
        else:
            for m in reversed(movs[-4:]):
                es_ing = m["tipo"] == "Ingreso"
                color = ACCENT_GREEN if es_ing else ACCENT_RED
                signo = "+" if es_ing else "-"
                ult_controls.append(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(truncar(m["concepto"], 24), color=TEXT_MAIN, size=13),
                            ft.Text(f"{signo} {self.formato_dinero(m['monto'])}", color=color, weight=ft.FontWeight.BOLD, size=13),
                        ],
                    )
                )       
        self.content.controls.append(self.crear_grafico_torta())
        self.content.controls.append(card_box(ft.Column(spacing=6, controls=ult_controls)))

    # -------- PÁGINA 2: AGREGAR --------
    def page_agregar(self):
        tipo_dd = crear_dropdown(
            label="Tipo",
            value="Gasto",
            options=[ft.dropdown.Option("Gasto"), ft.dropdown.Option("Ingreso")],
            bgcolor=BG_INPUT,
        )
        cat_dd = crear_dropdown(
            label="Categoría",
            value="Comida",
            options=[ft.dropdown.Option(n, f"{e} {n}") for n, e, _ in CATEGORIAS],
            bgcolor=BG_INPUT,
        )
        e_concepto = ft.TextField(label="Concepto", bgcolor=BG_INPUT, color=TEXT_MAIN)
        e_monto = ft.TextField(
            label=f"Monto ({self.moneda()})",
            keyboard_type=ft.KeyboardType.NUMBER,
            bgcolor=BG_INPUT,
            color=TEXT_MAIN,
        )

        def guardar(_):
            concepto = (e_concepto.value or "").strip()
            if not concepto:
                self._toast("Escribe un concepto para el movimiento.", ACCENT_RED_DARK)
                return
            try:
                monto = leer_monto(e_monto.value)
                if monto <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Ingresa un monto numérico mayor a 0.", ACCENT_RED_DARK)
                return

            if not self._modificar(
                lambda datos: agregar_movimiento(
                    datos,
                    tipo_dd.value or "Gasto",
                    cat_dd.value or "Comida",
                    concepto,
                    monto,
                    self.mes_seleccionado,
                )
            ):
                return
            self._toast("Tu movimiento se guardó.", ACCENT_GREEN_DARK)
            self.mostrar_pagina("inicio")

        self.content.controls.append(
            card_box(
                ft.Column(
                    spacing=12,
                    controls=[
                        tipo_dd,
                        cat_dd,
                        e_concepto,
                        e_monto,
                        boton_relleno(
                            "✅ Guardar movimiento",
                            ACCENT_GREEN_DARK,
                            on_click=guardar,
                        ),
                    ],
                )
            )
        )

    # -------- PÁGINA 3: RECURRENTES --------
    def page_recurrentes(self):
        v_tipo = crear_dropdown(
            label="Tipo",
            value="Gasto",
            options=[ft.dropdown.Option("Gasto"), ft.dropdown.Option("Ingreso")],
            width=120,
        )
        v_cat = crear_dropdown(
            label="Categoría",
            value="Alquiler",
            options=[ft.dropdown.Option(c[0]) for c in CATEGORIAS],
            expand=True,
        )
        e_conc = ft.TextField(label="Concepto", value="Alquiler")
        e_monto = ft.TextField(
            label="Monto", value="0.00", keyboard_type=ft.KeyboardType.NUMBER
        )

        def agregar(_):
            conc = (e_conc.value or "").strip()
            try:
                monto = leer_monto(e_monto.value)
                if not conc or monto <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Ingresa concepto y monto mayor a 0.", ACCENT_RED_DARK)
                return
            if not self._modificar(
                lambda datos: datos["recurrentes"].append(
                    {
                        "id": siguiente_id(datos["recurrentes"]),
                        "tipo": v_tipo.value or "Gasto",
                        "categoria": v_cat.value or "Otros",
                        "concepto": conc,
                        "monto": round(monto, 2),
                    }
                )
            ):
                return
            self._toast("Plantilla guardada.", ACCENT_GREEN_DARK)
            self.mostrar_pagina("recurrentes")

        self.content.controls.append(
            card_box(
                ft.Column(
                    spacing=8,
                    controls=[
                        ft.Text("Nueva plantilla fija", weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                        ft.Row([v_tipo, v_cat]),
                        e_conc,
                        e_monto,
                        boton_relleno("➕ Guardar plantilla", ACCENT_GREEN_DARK, on_click=agregar),
                    ],
                )
            )
        )

        recs = self.datos["recurrentes"]
        if not recs:
            self.content.controls.append(
                card_box(ft.Text("Aún no tienes plantillas recurrentes.", color=TEXT_MUTED))
            )
            return

        for r in recs:
            color = ACCENT_GREEN if r["tipo"] == "Ingreso" else ACCENT_RED
            emoji = EMOJI_MAP.get(r.get("categoria", "Otros"), "📦")
            self.content.controls.append(
                card_box(
                    ft.Column(
                        spacing=6,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(f"{emoji} {r['concepto']}", weight=ft.FontWeight.BOLD, color=TEXT_MAIN),
                                    ft.Text(self.formato_dinero(r["monto"]), color=color, weight=ft.FontWeight.BOLD),
                                ],
                            ),
                            ft.Text(f"{r['tipo']} · {r['categoria']}", size=12, color=TEXT_MUTED),
                            ft.Row(
                                controls=[
                                    boton_relleno(
                                        "⚡ Aplicar al mes",
                                        ACCENT_BLUE,
                                        on_click=lambda _, rec=r: self._aplicar_recurrente(rec),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_OUTLINE,
                                        icon_color=ACCENT_RED,
                                        on_click=lambda _, rid=r["id"]: self._borrar_recurrente(rid),
                                    ),
                                ]
                            ),
                        ],
                    )
                )
            )

    def _aplicar_recurrente(self, rec):
        if not self._modificar(
            lambda datos: agregar_movimiento(
                datos,
                rec["tipo"],
                rec["categoria"],
                rec["concepto"],
                float(rec["monto"]),
                self.mes_seleccionado,
            )
        ):
            return
        self._toast(f"Aplicado '{rec['concepto']}' a {etiqueta_mes(self.mes_seleccionado)}.", ACCENT_GREEN_DARK)
        self.mostrar_pagina("inicio")

    def _borrar_recurrente(self, rid):
        def quitar(datos):
            datos["recurrentes"] = [r for r in datos["recurrentes"] if r.get("id") != rid]

        if not self._modificar(quitar):
            return
        self._toast("Plantilla eliminada.", ACCENT_RED_DARK)
        self.mostrar_pagina("recurrentes")

    # -------- PÁGINA 4: ESTADÍSTICAS --------
    def page_estadisticas(self):
        ingresos, gastos, saldo, por_cat, _ = self._resumen_mes()
        prev_clave = mes_anterior(self.mes_seleccionado)
        _, gas_prev, saldo_prev, _, _ = self._resumen_de_mes(prev_clave)
        diff_gas = gastos - gas_prev
        pct_gas = ((gastos - gas_prev) / gas_prev * 100.0) if gas_prev > 0 else 0.0
        signo_gas = "+" if diff_gas >= 0 else ""

        self.content.controls.append(
            card_box(
                ft.Column(
                    spacing=4,
                    controls=[
                        ft.Text(f"Distribución de {etiqueta_mes(self.mes_seleccionado)}", weight=ft.FontWeight.BOLD, size=15),
                        ft.Text(
                            f"Ganado: {self.formato_dinero(ingresos)} | Gastado: {self.formato_dinero(gastos)} | Balance: {self.formato_dinero(saldo)}",
                            color=ACCENT_CYAN,
                            size=12,
                        ),
                        ft.Text(
                            f"vs. {etiqueta_mes(prev_clave)}: Gastos {signo_gas}{self.formato_dinero(diff_gas)} ({signo_gas}{pct_gas:.1f}%) · Saldo ant.: {self.formato_dinero(saldo_prev)}",
                            color=ACCENT_RED if diff_gas > 0 else ACCENT_GREEN,
                            size=12,
                        ),
                    ],
                )
            )
        )

        barras = []
        for nombre, emoji, color in CATEGORIAS:
            monto = por_cat.get(nombre, 0.0)
            pct = (monto / gastos) * 100.0 if gastos > 0 else 0.0
            pres = float(self.datos["presupuestos"].get(nombre, 0.0) or 0.0)
            b_color = color
            extra = ""
            if pres > 0:
                uso = (monto / pres) * 100.0
                extra = f" [Tope {uso:.0f}%]"
                if uso >= 100:
                    b_color = ACCENT_RED
                elif uso >= 80:
                    b_color = ACCENT_AMBER
            barras.append(
                ft.Column(
                    spacing=4,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(f"{emoji} {nombre}{extra}", weight=ft.FontWeight.BOLD, size=13),
                                ft.Text(f"{pct:.1f}% — {self.formato_dinero(monto)}", color=color, size=12),
                            ],
                        ),
                        barra_progreso(pct, b_color, height=14),
                    ],
                )
            )
        self.content.controls.append(card_box(ft.Column(spacing=10, controls=barras)))

    # -------- PÁGINA 5: HISTORIAL --------
    def page_historial(self):
        e_bus = ft.TextField(label="Buscar", value=self.filtro_texto, expand=True)
        dd_tipo = crear_dropdown(
            label="Tipo",
            value=self.filtro_tipo,
            options=[ft.dropdown.Option(x) for x in ["Todos", "Ingreso", "Gasto"]],
            width=120,
        )
        dd_cat = crear_dropdown(
            label="Categoría",
            value=self.filtro_cat,
            options=[ft.dropdown.Option(x) for x in (["Todas"] + [c[0] for c in CATEGORIAS])],
            width=140,
        )

        def aplicar(_):
            self.filtro_texto = (e_bus.value or "").strip()
            self.filtro_tipo = dd_tipo.value or "Todos"
            self.filtro_cat = dd_cat.value or "Todas"
            self.mostrar_pagina("historial")

        def limpiar(_):
            self.filtro_texto = ""
            self.filtro_tipo = "Todos"
            self.filtro_cat = "Todas"
            self.mostrar_pagina("historial")

        self.content.controls.append(
            card_box(
                ft.Column(
                    spacing=8,
                    controls=[
                        e_bus,
                        ft.Row([dd_tipo, dd_cat]),
                        ft.Row(
                            controls=[
                                boton_relleno("Filtrar", ACCENT_BLUE, on_click=aplicar),
                                ft.OutlinedButton("Limpiar", on_click=limpiar),
                                boton_relleno("CSV", ACCENT_GREEN_DARK, on_click=lambda _: self.exportar_csv()),
                            ]
                        ),
                    ],
                )
            )
        )

        movs = list(reversed(self._movimientos_mes()))
        if self.filtro_texto:
            q = self.filtro_texto.lower()
            movs = [
                m
                for m in movs
                if q in m.get("concepto", "").lower() or q in m.get("categoria", "").lower()
            ]
        if self.filtro_tipo != "Todos":
            movs = [m for m in movs if m.get("tipo") == self.filtro_tipo]
        if self.filtro_cat != "Todas":
            movs = [m for m in movs if m.get("categoria") == self.filtro_cat]

        subtotal = sum(
            float(m["monto"]) if m["tipo"] == "Ingreso" else -float(m["monto"])
            for m in movs
        )
        self.content.controls.append(
            ft.Text(
                f"Mostrando {len(movs)} mov. · Subtotal: {self.formato_dinero(subtotal)}",
                color=ACCENT_CYAN,
                weight=ft.FontWeight.BOLD,
                size=12,
            )
        )

        if not movs:
            self.content.controls.append(
                card_box(ft.Text("No hay movimientos con ese filtro.", color=TEXT_MUTED))
            )
            return

        for m in movs:
            es_ing = m["tipo"] == "Ingreso"
            color = ACCENT_GREEN if es_ing else ACCENT_RED
            signo = "+" if es_ing else "-"
            emoji = EMOJI_MAP.get(m.get("categoria", "Otros"), "📦")
            self.content.controls.append(
                card_box(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                expand=True,
                                spacing=2,
                                controls=[
                                    ft.Text(
                                        f"{emoji} {m['concepto']} ({m.get('categoria', 'Otros')})",
                                        weight=ft.FontWeight.BOLD,
                                        color=TEXT_MAIN,
                                        size=13,
                                    ),
                                    ft.Text(f"{m['tipo']} · {m.get('fecha', '')}", color=TEXT_MUTED, size=11),
                                ],
                            ),
                            ft.Text(f"{signo} {self.formato_dinero(m['monto'])}", color=color, weight=ft.FontWeight.BOLD, size=13),
                            ft.IconButton(
                                icon=ft.Icons.EDIT_OUTLINED,
                                icon_color=ACCENT_BLUE,
                                on_click=lambda _, mov=m: self.editar_movimiento(mov),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.DELETE_OUTLINE,
                                icon_color=ACCENT_RED,
                                on_click=lambda _, mid=m["id"]: self.eliminar_movimiento(mid),
                            ),
                        ],
                    ),
                    padding=10,
                )
            )

    def editar_movimiento(self, mov):
        e_conc = ft.TextField(label="Concepto", value=mov.get("concepto", ""))
        e_monto = ft.TextField(
            label="Monto",
            value=str(mov.get("monto", 0)),
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        dd_tipo = crear_dropdown(
            label="Tipo",
            value=mov.get("tipo", "Gasto"),
            options=[ft.dropdown.Option("Ingreso"), ft.dropdown.Option("Gasto")],
        )
        dd_cat = crear_dropdown(
            label="Categoría",
            value=mov.get("categoria", "Otros"),
            options=[ft.dropdown.Option(c[0]) for c in CATEGORIAS],
        )
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Editar movimiento"),
            content=ft.Column([e_conc, e_monto, dd_tipo, dd_cat], tight=True),
        )

        def guardar(_):
            conc = (e_conc.value or "").strip()
            try:
                monto = leer_monto(e_monto.value)
                if not conc or monto <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Revisa concepto y monto.", ACCENT_RED_DARK)
                return

            def editar(datos):
                buscar_por_id(datos["movimientos"], mov["id"], "Ese movimiento").update(
                    concepto=conc,
                    monto=round(monto, 2),
                    tipo=dd_tipo.value or "Gasto",
                    categoria=dd_cat.value or "Otros",
                )

            self._cerrar_dialogo(dlg)
            if self._modificar(editar):
                self.mostrar_pagina("historial")

        dlg.actions = [
            ft.TextButton("Cancelar", on_click=lambda _: self._cerrar_dialogo(dlg)),
            boton_relleno("Guardar", ACCENT_GREEN_DARK, on_click=guardar),
        ]
        self._abrir_dialogo(dlg)

    def eliminar_movimiento(self, mov_id):
        def _borrar():
            def quitar(datos):
                datos["movimientos"] = [m for m in datos["movimientos"] if m.get("id") != mov_id]

            if not self._modificar(quitar):
                return
            self._toast("Movimiento eliminado.", ACCENT_RED_DARK)
            self.mostrar_pagina("historial")

        self._confirmar("Eliminar", "¿Seguro que deseas eliminar este movimiento?", _borrar)

    # -------- PÁGINA 6: METAS --------
    def page_metas(self):
        self.content.controls.append(
            card_box(
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        boton_relleno(
                            "➕ Nueva meta",
                            ACCENT_GREEN_DARK,
                            on_click=lambda _: self.crear_meta(),
                        ),
                        ft.Text(
                            "Descuenta del saldo" if self.descontar_meta_del_saldo() else "Solo seguimiento",
                            color=ACCENT_CYAN,
                            size=11,
                        ),
                    ],
                )
            )
        )

        for meta in self.datos["metas"]:
            objetivo = max(1.0, float(meta.get("objetivo", 400.0)))
            ahorrado = float(meta.get("ahorrado", 0.0))
            pct = min(100.0, (ahorrado / objetivo) * 100.0)
            alcanzado = ahorrado >= objetivo
            es_activa = meta.get("id") == self.datos.get("meta_activa_id")
            tag = " [ACTIVA]" if es_activa else ""

            acciones = [
                boton_relleno(
                    "➕ Aportar",
                    ACCENT_GREEN_DARK,
                    on_click=lambda _, m=meta: self.aportar_a_meta(m),
                ),
                boton_relleno(
                    "⭐ Activar",
                    ACCENT_BLUE,
                    on_click=lambda _, mid=meta["id"]: self.activar_meta(mid),
                ),
                ft.IconButton(
                    icon=ft.Icons.EDIT_OUTLINED,
                    on_click=lambda _, m=meta: self.editar_meta(m),
                ),
            ]
            if len(self.datos["metas"]) > 1:
                acciones.append(
                    ft.IconButton(
                        icon=ft.Icons.DELETE_OUTLINE,
                        icon_color=ACCENT_RED,
                        on_click=lambda _, mid=meta["id"]: self.eliminar_meta(mid),
                    )
                )

            self.content.controls.append(
                card_box(
                    ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text(
                                f"🎯 {meta.get('nombre', 'Meta')}{tag}",
                                weight=ft.FontWeight.BOLD,
                                color=ACCENT_CYAN if es_activa else TEXT_MAIN,
                                size=15,
                            ),
                            ft.Text(
                                f"{self.formato_dinero(ahorrado)} / {self.formato_dinero(objetivo)} ({pct:.1f}%)",
                                color=ACCENT_GREEN if alcanzado else ACCENT_AMBER,
                                weight=ft.FontWeight.BOLD,
                            ),
                            barra_progreso(pct, ACCENT_GREEN if alcanzado else ACCENT_AMBER, height=13),
                            ft.Row(acciones, wrap=True),
                        ],
                    )
                )
            )

    def crear_meta(self):
        e_nom = ft.TextField(label="Nombre de la meta")
        e_obj = ft.TextField(label="Monto objetivo", keyboard_type=ft.KeyboardType.NUMBER)
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Nueva meta"),
            content=ft.Column([e_nom, e_obj], tight=True),
        )

        def guardar(_):
            nom = (e_nom.value or "").strip()
            try:
                obj = leer_monto(e_obj.value)
                if not nom or obj <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Datos inválidos.", ACCENT_RED_DARK)
                return

            def crear(datos):
                nuevo_id = siguiente_id(datos["metas"])
                datos["metas"].append(
                    {"id": nuevo_id, "nombre": nom, "objetivo": round(obj, 2), "ahorrado": 0.0}
                )
                datos["meta_activa_id"] = nuevo_id

            self._cerrar_dialogo(dlg)
            if self._modificar(crear):
                self.mostrar_pagina("metas")

        dlg.actions = [
            ft.TextButton("Cancelar", on_click=lambda _: self._cerrar_dialogo(dlg)),
            boton_relleno("Crear", ACCENT_GREEN_DARK, on_click=guardar),
        ]
        self._abrir_dialogo(dlg)

    def activar_meta(self, meta_id):
        def activar(datos):
            buscar_por_id(datos["metas"], meta_id, "Esa meta")
            datos["meta_activa_id"] = meta_id

        if self._modificar(activar):
            self.mostrar_pagina("metas")

    def aportar_a_meta(self, meta=None):
        meta = meta or self._meta_activa()
        e_monto = ft.TextField(
            label="¿Cuánto deseas aportar?", keyboard_type=ft.KeyboardType.NUMBER
        )
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Aportar a {meta.get('nombre', 'Meta')}"),
            content=e_monto,
        )

        def guardar(_):
            try:
                monto = leer_monto(e_monto.value)
                if monto <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Monto inválido.", ACCENT_RED_DARK)
                return

            alcanzada = []

            def aportar(datos):
                actual = buscar_por_id(datos["metas"], meta["id"], "Esa meta")
                antes = float(actual.get("ahorrado", 0.0))
                actual["ahorrado"] = round(antes + monto, 2)
                if antes < float(actual.get("objetivo", 400.0)) <= actual["ahorrado"]:
                    alcanzada.append(True)
                if datos["ajustes"]["descontar_meta_del_saldo"]:
                    agregar_movimiento(
                        datos,
                        "Gasto",
                        "Otros",
                        f"Aporte meta: {actual.get('nombre', 'Meta')}",
                        monto,
                        self.mes_seleccionado,
                    )

            self._cerrar_dialogo(dlg)
            if not self._modificar(aportar):
                return
            if alcanzada:
                self._toast(f"🎉 ¡Meta alcanzada: {meta.get('nombre')}!", ACCENT_GREEN_DARK)
            else:
                self._toast("Aporte guardado.", ACCENT_GREEN_DARK)
            self.mostrar_pagina(self.pagina_actual)

        dlg.actions = [
            ft.TextButton("Cancelar", on_click=lambda _: self._cerrar_dialogo(dlg)),
            boton_relleno("Aportar", ACCENT_GREEN_DARK, on_click=guardar),
        ]
        self._abrir_dialogo(dlg)

    def editar_meta(self, meta):
        e_nom = ft.TextField(label="Nombre", value=meta.get("nombre", ""))
        e_obj = ft.TextField(
            label="Objetivo",
            value=str(meta.get("objetivo", 400.0)),
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Editar meta"),
            content=ft.Column([e_nom, e_obj], tight=True),
        )

        def guardar(_):
            try:
                obj = leer_monto(e_obj.value)
                if obj <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Objetivo inválido.", ACCENT_RED_DARK)
                return

            def editar(datos):
                buscar_por_id(datos["metas"], meta["id"], "Esa meta").update(
                    nombre=(e_nom.value or "").strip() or "Mi meta",
                    objetivo=round(obj, 2),
                )

            self._cerrar_dialogo(dlg)
            if self._modificar(editar):
                self.mostrar_pagina("metas")

        dlg.actions = [
            ft.TextButton("Cancelar", on_click=lambda _: self._cerrar_dialogo(dlg)),
            boton_relleno("Guardar", ACCENT_GREEN_DARK, on_click=guardar),
        ]
        self._abrir_dialogo(dlg)

    def eliminar_meta(self, meta_id):
        def _borrar():
            def quitar(datos):
                quedan = [m for m in datos["metas"] if m.get("id") != meta_id]
                if not quedan:
                    raise ErrorCambio("Debe quedar al menos una meta.")
                datos["metas"] = quedan
                if datos["meta_activa_id"] == meta_id:
                    datos["meta_activa_id"] = quedan[0]["id"]

            if self._modificar(quitar):
                self.mostrar_pagina("metas")

        self._confirmar("Eliminar meta", "¿Eliminar esta meta?", _borrar)

    # -------- PÁGINA 7: DEUDAS --------
    def page_deudas(self):
        v_dir = crear_dropdown(
            label="Tipo",
            value="Por cobrar",
            options=[ft.dropdown.Option("Por cobrar"), ft.dropdown.Option("Por pagar")],
        )
        e_persona = ft.TextField(label="Persona / Cliente")
        e_monto = ft.TextField(label="Monto", keyboard_type=ft.KeyboardType.NUMBER)

        def agregar(_):
            persona = (e_persona.value or "").strip()
            try:
                monto = leer_monto(e_monto.value)
                if not persona or monto <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Ingresa persona y monto válido.", ACCENT_RED_DARK)
                return
            if self._modificar(
                lambda datos: datos["deudas"].append(
                    {
                        "id": siguiente_id(datos["deudas"]),
                        "tipo": v_dir.value or "Por cobrar",
                        "persona": persona,
                        "total": round(monto, 2),
                        "pendiente": round(monto, 2),
                    }
                )
            ):
                self.mostrar_pagina("deudas")

        self.content.controls.append(
            card_box(
                ft.Column(
                    spacing=8,
                    controls=[
                        v_dir,
                        e_persona,
                        e_monto,
                        boton_relleno("➕ Registrar", ACCENT_BLUE, on_click=agregar),
                    ],
                )
            )
        )

        if not self.datos["deudas"]:
            self.content.controls.append(
                card_box(ft.Text("No tienes deudas ni préstamos registrados.", color=TEXT_MUTED))
            )
            return

        for d in self.datos["deudas"]:
            pend = float(d.get("pendiente", 0.0))
            es_cobrar = d.get("tipo") == "Por cobrar"
            color = ACCENT_GREEN if es_cobrar else ACCENT_AMBER
            estado = "SALDADO" if pend <= 0 else f"Pendiente: {self.formato_dinero(pend)}"
            btns = [
                ft.IconButton(
                    icon=ft.Icons.DELETE_OUTLINE,
                    icon_color=ACCENT_RED,
                    on_click=lambda _, did=d["id"]: self._borrar_deuda(did),
                )
            ]
            if pend > 0:
                btns.insert(
                    0,
                    boton_relleno(
                        "💵 Abonar",
                        ACCENT_GREEN_DARK,
                        on_click=lambda _, deuda=d: self._abonar_deuda(deuda),
                    ),
                )
            self.content.controls.append(
                card_box(
                    ft.Column(
                        spacing=6,
                        controls=[
                            ft.Text(
                                f"{'📥' if es_cobrar else '📤'} {d['persona']} ({d['tipo']})",
                                weight=ft.FontWeight.BOLD,
                            ),
                            ft.Text(f"{estado} / {self.formato_dinero(d['total'])}", color=color, weight=ft.FontWeight.BOLD),
                            ft.Row(btns),
                        ],
                    )
                )
            )

    def _abonar_deuda(self, deuda):
        pend = float(deuda.get("pendiente", 0.0))
        e_abono = ft.TextField(
            label=f"Abono (máx {pend:.2f})", keyboard_type=ft.KeyboardType.NUMBER
        )
        dlg = ft.AlertDialog(modal=True, title=ft.Text("Abonar deuda"), content=e_abono)

        def guardar(_):
            try:
                abono = leer_monto(e_abono.value)
                if abono <= 0 or abono > pend:
                    raise ValueError
            except ValueError:
                self._toast("Monto de abono inválido.", ACCENT_RED_DARK)
                return

            def abonar(datos):
                actual = buscar_por_id(datos["deudas"], deuda["id"], "Esa deuda")
                queda = float(actual.get("pendiente", 0.0))
                if abono > queda:
                    raise ErrorCambio(
                        f"No se guardó: ahora solo quedan {self.formato_dinero(queda)} pendientes."
                    )
                actual["pendiente"] = round(queda - abono, 2)

            self._cerrar_dialogo(dlg)
            if self._modificar(abonar):
                self.mostrar_pagina("deudas")

        dlg.actions = [
            ft.TextButton("Cancelar", on_click=lambda _: self._cerrar_dialogo(dlg)),
            boton_relleno("Guardar", ACCENT_GREEN_DARK, on_click=guardar),
        ]
        self._abrir_dialogo(dlg)

    def _borrar_deuda(self, did):
        def quitar(datos):
            datos["deudas"] = [d for d in datos["deudas"] if d.get("id") != did]

        if self._modificar(quitar):
            self.mostrar_pagina("deudas")

    # -------- PÁGINA 8: AJUSTES --------
    def page_ajustes(self):
        v_mon = crear_dropdown(
            label="Moneda",
            value=self.moneda(),
            options=[ft.dropdown.Option(x) for x in ["S/", "$", "€", "MX$"]],
        )
        v_conf = ft.Checkbox(
            label="Pedir confirmación al borrar/eliminar",
            value=self.confirmaciones_activas(),
        )
        v_desc = ft.Checkbox(
            label="Descontar aportes a meta del saldo mensual",
            value=self.descontar_meta_del_saldo(),
        )

        al_abrir = {clave: dict(self.datos[clave]) for clave in ("ajustes", "presupuestos")}
        entradas_pres = {}
        pres_controls = []
        for nombre, emoji, _ in CATEGORIAS:
            ent = ft.TextField(
                label=f"{emoji} {nombre}",
                value=str(self.datos["presupuestos"].get(nombre, 0.0)),
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            entradas_pres[nombre] = ent
            pres_controls.append(ent)

        def guardar_aj(_):
            # Se validan todos los topes antes de cambiar nada: un error de
            # escritura no debe borrar un presupuesto en silencio.
            nuevos_pres = {}
            for nombre, ent in entradas_pres.items():
                try:
                    nuevos_pres[nombre] = leer_monto((ent.value or "").strip() or "0")
                except ValueError:
                    self._toast(f"Revisa el presupuesto de {nombre}.", ACCENT_RED_DARK)
                    return
            nuevos_aj = {
                "moneda": v_mon.value or "S/",
                "confirmaciones": bool(v_conf.value),
                "descontar_meta_del_saldo": bool(v_desc.value),
            }

            def cambiar(datos):
                # Solo lo que se tocó en esta pantalla, para no deshacer ajustes
                # hechos en otro dispositivo.
                for clave, nuevos in (("ajustes", nuevos_aj), ("presupuestos", nuevos_pres)):
                    for nombre, valor in nuevos.items():
                        if valor != al_abrir[clave].get(nombre):
                            datos[clave][nombre] = valor

            if not self._modificar(cambiar):
                return
            self._toast("Ajustes guardados.", ACCENT_GREEN_DARK)
            self.mostrar_pagina("ajustes")

        self.content.controls.append(
            card_box(
                ft.Column(
                    spacing=8,
                    controls=[
                        ft.Text("Preferencias generales", weight=ft.FontWeight.BOLD, size=14),
                        v_mon,
                        v_conf,
                        v_desc,
                        ft.Text("Presupuestos mensuales por categoría:", weight=ft.FontWeight.BOLD),
                        *pres_controls,
                        ft.Row(
                            wrap=True,
                            controls=[
                                boton_relleno("💾 Guardar ajustes", ACCENT_GREEN_DARK, on_click=guardar_aj),
                                boton_relleno("📦 Respaldo JSON", ACCENT_BLUE, on_click=lambda _: self.crear_respaldo()),
                                boton_relleno("📄 Exportar CSV", "#0284C7", on_click=lambda _: self.exportar_csv()),
                            ],
                        ),
                    ],
                )
            )
        )

        c_controls = [
            ft.Text("Cierres mensuales guardados", weight=ft.FontWeight.BOLD, size=14)
        ]
        if not self.cierres:
            c_controls.append(ft.Text("Aún no has cerrado ningún mes.", color=TEXT_MUTED))
        else:
            for c in reversed(self.cierres[-5:]):
                c_controls.append(
                    ft.Text(
                        f"• {c['etiqueta']} — Ganado: {c['ingresos']:.2f} | Gastado: {c['gastos']:.2f} | Saldo: {c['saldo']:.2f}",
                        color=ACCENT_CYAN,
                        size=12,
                    )
                )
        self.content.controls.append(card_box(ft.Column(spacing=4, controls=c_controls)))

    def _descargar(self, nombre, contenido):
        """Entrega el archivo a este usuario, sin dejar copia en el servidor."""

        async def guardar():
            try:
                ruta = await ft.FilePicker().save_file(file_name=nombre, src_bytes=contenido)
            except Exception as ex:
                print(f"No se pudo descargar {nombre}: {ex!r}")
                self._toast("No se pudo descargar el archivo.", ACCENT_RED_DARK)
                return
            # En la web no se devuelve ruta; en escritorio, None es "cancelado".
            if ruta or self.page.web:
                self._toast(f"Archivo listo: {nombre}", ACCENT_GREEN_DARK)

        self.page.run_task(guardar)

    def crear_respaldo(self):
        texto = json.dumps(self.datos, ensure_ascii=False, indent=2)
        nombre = f"respaldo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        self._descargar(nombre, texto.encode("utf-8"))

    def exportar_csv(self):
        salida = io.StringIO(newline="")
        writer = csv.writer(salida)
        writer.writerow(["Fecha", "Mes", "Tipo", "Categoria", "Concepto", "Monto"])
        for m in self._movimientos_mes():
            writer.writerow(
                [
                    m.get("fecha", ""),
                    m.get("mes", ""),
                    m.get("tipo", ""),
                    m.get("categoria", ""),
                    m.get("concepto", ""),
                    m.get("monto", 0),
                ]
            )
        self._descargar(
            f"mi_plata_{self.mes_seleccionado}.csv", salida.getvalue().encode("utf-8-sig")
        )

    def _copiar_portapapeles(self, texto):
        if hasattr(self.page, "clipboard") and hasattr(self.page.clipboard, "set"):
            try:
                self.page.clipboard.set(texto)
                self._toast("Reporte copiado.", ACCENT_GREEN_DARK)
                return
            except Exception:
                pass
        if hasattr(self.page, "set_clipboard"):
            try:
                self.page.set_clipboard(texto)
                self._toast("Reporte copiado.", ACCENT_GREEN_DARK)
                return
            except Exception:
                pass
        self._toast("Copia el texto manualmente desde el cuadro.", ACCENT_AMBER)

    # -------- REPORTE RÁPIDO --------
    def abrir_reporte_rapido(self):
        ingresos, gastos, saldo, por_cat, movs = self._resumen_mes()
        meta = self._meta_activa()
        cobrar = sum(
            float(d.get("pendiente", 0.0))
            for d in self.datos["deudas"]
            if d.get("tipo") == "Por cobrar"
        )
        pagar = sum(
            float(d.get("pendiente", 0.0))
            for d in self.datos["deudas"]
            if d.get("tipo") == "Por pagar"
        )
        lineas = [
            f"📊 MI PLATA — {etiqueta_mes(self.mes_seleccionado)}",
            f"Ganado: {self.formato_dinero(ingresos)}",
            f"Gastado: {self.formato_dinero(gastos)}",
            f"Saldo: {self.formato_dinero(saldo)} ({len(movs)} mov.)",
            f"Meta activa ({meta.get('nombre')}): {self.formato_dinero(float(meta.get('ahorrado', 0.0)))} / {self.formato_dinero(float(meta.get('objetivo', 1.0)))}",
            f"Deudas — Por cobrar: {self.formato_dinero(cobrar)} | Por pagar: {self.formato_dinero(pagar)}",
        ]
        if por_cat:
            lineas.append("Top gastos:")
            for cat, monto in sorted(por_cat.items(), key=lambda x: x[1], reverse=True)[:3]:
                lineas.append(f"  - {cat}: {self.formato_dinero(monto)}")
        texto = "\n".join(lineas)

        dlg = ft.AlertDialog(
            title=ft.Text("Reporte rápido"),
            content=ft.Text(texto, selectable=True),
        )
        dlg.actions = [
            ft.TextButton("Cerrar", on_click=lambda _: self._cerrar_dialogo(dlg)),
            boton_relleno(
                "Copiar",
                ACCENT_GREEN_DARK,
                on_click=lambda _: self._copiar_portapapeles(texto),
            ),
        ]
        self._abrir_dialogo(dlg)

    # -------- CIERRE Y BORRADO DE MES --------
    def cerrar_mes_actual(self):
        mes = self.mes_seleccionado
        saldo = self._resumen_de_mes(mes)[2]

        def _cerrar():
            self._recargar()
            ingresos, gastos, saldo, _, movs = self._resumen_de_mes(mes)
            cierre = {
                "mes": mes,
                "etiqueta": etiqueta_mes(mes),
                "fecha_cierre": datetime.now().strftime("%d/%m/%Y %H:%M"),
                "ingresos": round(ingresos, 2),
                "gastos": round(gastos, 2),
                "saldo": round(saldo, 2),
                "cantidad_movimientos": len(movs),
            }
            try:
                self.cuentas.agregar_cierres(self.usuario_id, [cierre])
            except ErrorCuenta as ex:
                self._toast(str(ex), ACCENT_RED_DARK)
                return
            self._toast("Cierre guardado.", ACCENT_GREEN_DARK)
            self.mostrar_pagina("ajustes")

        self._confirmar(
            "Cerrar mes",
            f"¿Guardar el cierre de {etiqueta_mes(self.mes_seleccionado)}?\nSaldo: {self.formato_dinero(saldo)}",
            _cerrar,
        )

    def borrar_mes_actual(self):
        mes = self.mes_seleccionado

        def _borrar():
            def quitar(datos):
                datos["movimientos"] = [m for m in datos["movimientos"] if m.get("mes") != mes]

            if not self._modificar(quitar):
                return
            self._toast("Se borraron los movimientos del mes.", ACCENT_RED_DARK)
            self.mostrar_pagina("inicio")

        self._confirmar(
            "Borrar todo el mes",
            f"¿Borrar todos los movimientos de {etiqueta_mes(self.mes_seleccionado)}?\n(Tus metas, deudas, recurrentes y ajustes se mantienen).",
            _borrar,
        )

    # ===== BLOQUE 1 - TORTA =====
    def crear_grafico_torta(self):
        """Torta con los gastos reales del mes seleccionado, agrupados por categoría."""
        _, _, _, por_cat, _ = self._resumen_mes()
        categorias = sorted(
            ((cat, monto) for cat, monto in por_cat.items() if monto > 0),
            key=lambda x: x[1],
            reverse=True,
        )
        total = sum(monto for _, monto in categorias)

        controles = [
            ft.Text("🥧 ¿EN QUE GASTE?", size=17, color=ft.Colors.BLACK, weight=ft.FontWeight.BOLD),
        ]
        if not categorias:
            controles.append(
                ft.Text(
                    f"Aún no hay gastos en {etiqueta_mes(self.mes_seleccionado)}.",
                    size=13,
                    color=ft.Colors.BLACK,
                )
            )
        else:
            secciones = []
            leyenda = []
            for nombre, monto in categorias:
                porc = monto / total * 100
                color = COLOR_MAP.get(nombre, ACCENT_CYAN)
                secciones.append(
                    fch.PieChartSection(
                        value=monto,
                        # En porciones muy finas el texto no entra; el % queda en la leyenda.
                        title=f"{porc:.0f}%" if porc >= 5 else "",
                        title_style=ft.TextStyle(
                            size=13, color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD
                        ),
                        color=color,
                        radius=55,
                    )
                )
                leyenda.append(
                    ft.Row(
                        spacing=8,
                        controls=[
                            ft.Container(width=12, height=12, bgcolor=color, border_radius=6),
                            ft.Text(
                                f"{nombre} - {self.formato_dinero(monto)} ({porc:.1f}%)",
                                size=13,
                                color=ft.Colors.BLACK,
                            ),
                        ],
                    )
                )
            controles += [
                fch.PieChart(
                    sections=secciones,
                    sections_space=2,
                    center_space_radius=35,
                    width=220,
                    height=220,
                ),
                ft.Column(leyenda, spacing=4),
                ft.Text(
                    f"Total gastado: {self.formato_dinero(total)}",
                    color=ft.Colors.BLACK,
                    weight=ft.FontWeight.BOLD,
                ),
            ]

        return ft.Container(
            content=ft.Column(
                controles, horizontal_alignment=ft.CrossAxisAlignment.CENTER
            ),
            padding=16,
            border_radius=16,
            bgcolor=ft.Colors.WHITE,
            margin=ft.Margin.only(top=10, bottom=10),
        )
    # ===== FIN BLOQUE 1 - TORTA =====


# =========================
# ACCESO: ENTRAR O CREAR CUENTA
# =========================
class PantallaAcceso:
    def __init__(self, page: ft.Page, cuentas: Cuentas):
        self.page = page
        self.cuentas = cuentas
        page.title = APP_TITLE
        page.theme_mode = ft.ThemeMode.DARK
        page.bgcolor = BG_MAIN
        page.padding = 12
        self.mostrar()

    def mostrar(self, registro=False):
        self.page.clean()
        self.page.navigation_bar = None

        self.e_usuario = ft.TextField(
            label="Usuario", bgcolor=BG_INPUT, color=TEXT_MAIN, autofocus=True
        )
        self.e_clave = campo_clave("Contraseña", None if registro else self._entrar)
        self.e_repite = campo_clave("Repite la contraseña", self._registrar)
        self.lbl_error = ft.Text("", color="#FCA5A5", size=13)

        controles = [
            ft.Text("💰 MI PLATA", size=26, weight=ft.FontWeight.BOLD, color=ACCENT_CYAN),
            ft.Text(
                "Crea tu cuenta" if registro else "Entra a tu cuenta",
                size=16,
                color=TEXT_MAIN,
            ),
            self.e_usuario,
            self.e_clave,
        ]
        if registro:
            controles += [
                self.e_repite,
                ft.Text(
                    f"Mínimo {CLAVE_MIN} caracteres. Guárdala bien: "
                    "no se puede recuperar desde la app.",
                    size=12,
                    color=TEXT_MUTED,
                ),
            ]
        controles += [
            self.lbl_error,
            boton_relleno(
                "Crear cuenta" if registro else "Entrar",
                ACCENT_GREEN_DARK,
                on_click=self._registrar if registro else self._entrar,
            ),
            ft.TextButton(
                "Ya tengo cuenta" if registro else "Crear una cuenta nueva",
                on_click=lambda _: self.mostrar(registro=not registro),
            ),
        ]
        tarjeta = card_box(
            ft.Column(
                controles,
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            padding=20,
        )
        tarjeta.width = 380
        self.page.add(
            ft.Column(
                [ft.Container(content=tarjeta, alignment=ft.Alignment.TOP_CENTER)],
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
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
        self.page.clean()
        MiPlataApp(self.page, self.cuentas, usuario_id, usuario, al_salir=self.mostrar)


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
