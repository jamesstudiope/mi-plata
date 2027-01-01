"""El marco de la app: menú, encabezado, navegación y guardado."""
import flet as ft

from .base import (
    APP, ErrorCambio, clave_mes_actual, etiqueta_corta, normalizar_datos,
)
from .cuentas import Cuentas, ErrorCuenta
from .paginas.aplicacion import PaginasAplicacion
from .paginas.analisis import PaginasAnalisis
from .paginas.configuracion import PaginasConfiguracion
from .paginas.dinero import PaginasDinero
from .paginas.inicio import PaginaInicio
from .paginas.movimientos import PaginasMovimientos
from .ui import (
    AMARILLO, AZUL, BARRA, BORDE, CELESTE, FONDO, FONDO_APP, MORADO, ROJO, ROJO_OSCURO, SUAVE,
    TEXTO, TURQUESA, VERDE, alfa, boton, chip_icono, columna, degradado, lista, texto,
)

I = ft.Icons
# ruta: (nombre en el menú, título de la pantalla, icono, color)
PAGINAS = {
    "inicio": ("Inicio", "Inicio", I.HOME, AZUL),
    "agregar": ("Agregar movimiento", "Agregar movimiento", I.ADD_CIRCLE_OUTLINE, VERDE),
    "historial": ("Historial", "Historial de movimientos", I.RECEIPT_LONG, CELESTE),
    "calendario": ("Calendario", "Calendario financiero", I.CALENDAR_MONTH, CELESTE),
    "cuentas": ("Mis cuentas", "Mis cuentas", I.ACCOUNT_BALANCE_WALLET_OUTLINED, AZUL),
    "metas": ("Mis metas", "Metas de ahorro", I.TRACK_CHANGES, ROJO),
    "presupuestos": ("Presupuestos", "Presupuesto por categoría", I.SPEED, AMARILLO),
    "recurrentes": ("Recurrentes", "Movimientos recurrentes", I.REPEAT, TURQUESA),
    "deudas": ("Deudas y préstamos", "Deudas y préstamos", I.HANDSHAKE_OUTLINED, MORADO),
    "estadisticas": ("Estadísticas", "Estadísticas", I.BAR_CHART, VERDE),
    "reportes": ("Mis reportes", "Mis reportes", I.DESCRIPTION_OUTLINED, CELESTE),
    "cierres": ("Cierres de mes", "Cierres de mes", I.LOCK_CLOCK, AMARILLO),
    "ajustes": ("Ajustes", "Ajustes", I.SETTINGS_OUTLINED, SUAVE),
    "respaldo": ("Copia de seguridad", "Copia de seguridad", I.VERIFIED_USER_OUTLINED, VERDE),
    "usuario": ("Mi usuario", "Mi usuario", I.PERSON_OUTLINE, MORADO),
    "descargar": ("Descargar app", "Descargar app", I.INSTALL_MOBILE, VERDE),
    "compartir": ("Compartir app", "Compartir app", I.SHARE, CELESTE),
}
MENU = [
    ("PRINCIPAL", ["inicio", "agregar", "historial", "calendario"]),
    ("MI DINERO", ["cuentas", "metas", "presupuestos", "recurrentes", "deudas"]),
    ("ANÁLISIS", ["estadisticas", "reportes", "cierres"]),
    ("CONFIGURACIÓN", ["ajustes", "respaldo", "usuario"]),
    ("LA APP", ["descargar", "compartir"]),
]
BARRA_INFERIOR = [
    ("inicio", "Inicio"), ("agregar", "Agregar"), ("historial", "Historial"),
    ("metas", "Mis metas"), ("cuentas", "Mis cuentas"),
]
# Pantallas que dependen del mes elegido arriba.
CON_MES = {"inicio", "historial", "presupuestos", "recurrentes", "estadisticas", "reportes", "cierres"}
# Pantallas sin formularios: se pueden redibujar sin borrar lo que se escribe.
SOLO_LECTURA = {"inicio", "historial", "calendario", "estadisticas", "reportes", "cierres"}

ANCHO_PC = 1000
ANCHO_MENU = 250


class MiFinanzasApp(
    PaginaInicio, PaginasMovimientos, PaginasDinero, PaginasAnalisis, PaginasConfiguracion,
    PaginasAplicacion,
):
    def __init__(self, page: ft.Page, cuentas: Cuentas, usuario_id, usuario, al_salir):
        self.page = page
        self.cuentas = cuentas
        self.usuario_id = usuario_id
        self.usuario = usuario
        self.al_salir = al_salir

        self.datos = normalizar_datos(cuentas.cargar_datos(usuario_id))
        self.cierres = cuentas.cargar_cierres(usuario_id)
        self.mes_seleccionado = clave_mes_actual()
        self.pagina_actual = None
        self.filtro_texto, self.filtro_tipo, self.filtro_cat = "", "Todos", "Todas"
        self.dia_calendario = None  # (mes, día) elegido en el calendario
        self.dia_nuevo = None  # fecha propuesta al agregar desde el calendario

        self.menu_abierto = True  # Solo cuenta en PC.
        self.botones_menu = []  # (ruta, control) del menú lateral y del desplegable
        self._medir()
        self._armar_marco()
        page.on_resize = self._al_cambiar_tamano
        page.pubsub.subscribe_topic(self._canal(), self._al_cambiar_en_otro)
        self.mostrar_pagina("inicio")

    # -------- TAMAÑO DE PANTALLA --------
    def _medir(self):
        self.ancho = self.page.width or 400
        self.es_pc = self.ancho >= ANCHO_PC
        libre = self.ancho - (ANCHO_MENU if self.es_pc and self.menu_abierto else 0)
        margen = 24 if self.es_pc else 12
        self.ancho_libre = max(280, libre - margen * 2)
        self.margen = margen

    @property
    def ancho_util(self):
        """Ancho del contenido: en PC no se estira de borde a borde."""
        maximo = 1240 if self.pagina_actual in ("inicio",) else 760
        return min(self.ancho_libre, maximo)

    def _al_cambiar_tamano(self, _):
        antes = (self.es_pc, self.ancho // 40)
        self._medir()
        if (self.es_pc, self.ancho // 40) == antes:
            return  # Por ejemplo, al abrirse el teclado del celular.
        self._acomodar()
        if self.pagina_actual in SOLO_LECTURA:
            self.mostrar_pagina(self.pagina_actual)
        else:
            self.page.update()

    def _acomodar(self):
        self.menu_lateral.visible = self.es_pc and self.menu_abierto
        self.barra_inferior.visible = not self.es_pc
        self.encabezado.padding = ft.Padding.symmetric(horizontal=self.margen - 6, vertical=8)
        self.content.width = self.ancho_util

    # -------- MARCO --------
    def _armar_marco(self):
        page = self.page
        page.title = APP
        page.padding = 0
        page.bgcolor = FONDO

        self.dropdown_mes = lista(
            "Mes", self.mes_seleccionado, [], self._on_cambio_mes, llenar=False, width=136, dense=True
        )
        self.content = columna([], spacing=14)
        self.zona = ft.Container(expand=True)
        self.menu_lateral = ft.Container(
            self._crear_menu(),
            width=ANCHO_MENU,
            bgcolor=alfa(BARRA, 0.85),
            border=ft.Border.only(right=ft.BorderSide(1, alfa(BORDE, 0.6))),
        )
        self.encabezado = ft.Container(
            ft.Row(
                [
                    ft.IconButton(
                        icon=I.MENU, icon_color=TEXTO, icon_size=28, tooltip="Menú",
                        on_click=self._pulsar_menu,
                    ),
                    ft.Container(
                        ft.Image(src="logo.png", height=58, fit=ft.BoxFit.CONTAIN, semantics_label=APP),
                        expand=True,
                        alignment=ft.Alignment.CENTER_LEFT,
                        on_click=lambda _: self.mostrar_pagina("inicio"),
                    ),
                    self.dropdown_mes,
                ],
                spacing=6,
            )
        )
        self.botones_barra = {}
        for ruta, nombre in BARRA_INFERIOR:
            self.botones_barra[ruta] = ft.Container(
                ft.Column(
                    [
                        ft.Icon(PAGINAS[ruta][2], color=TEXTO, size=24),
                        texto(nombre, 11, TEXTO, no_wrap=True),
                    ],
                    spacing=2,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
                expand=1,
                height=56,
                border_radius=14,
                ink=True,
                on_click=lambda _, r=ruta: self.mostrar_pagina(r),
            )
        self.barra_inferior = ft.Container(
            ft.Row(list(self.botones_barra.values()), spacing=2),
            padding=6,
            bgcolor=BARRA,
            border=ft.Border.only(top=ft.BorderSide(1, alfa(BORDE, 0.8))),
        )
        # En celular el mismo menú se abre desde la izquierda.
        page.drawer = ft.NavigationDrawer(
            controls=[self._crear_menu(desplegable=True)], bgcolor=BARRA, width=290
        )
        self._acomodar()
        # Se dibuja junto con la primera pantalla, para que no parpadee vacío.
        page.controls.clear()
        page.controls.append(
            ft.Container(
                ft.Row(
                    [
                        self.menu_lateral,
                        ft.Column([self.encabezado, self.zona, self.barra_inferior], expand=True, spacing=0),
                    ],
                    expand=True,
                    spacing=0,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                expand=True,
                gradient=FONDO_APP,
            )
        )

    def _crear_menu(self, desplegable=False):
        controles = [
            ft.Container(
                ft.Row(
                    [
                        chip_icono(I.PERSON, CELESTE, 40),
                        columna([texto("Hola,", 12, SUAVE), texto(self.usuario, 15, negrita=True, no_wrap=True)], 0, expand=True),
                    ],
                    spacing=10,
                ),
                padding=ft.Padding.only(left=8, right=8, top=14, bottom=6),
            )
        ]
        for grupo, rutas in MENU:
            controles.append(
                ft.Container(texto(grupo, 11, SUAVE, True), padding=ft.Padding.only(left=12, top=10, bottom=2))
            )
            for ruta in rutas:
                nombre, _, icono, color = PAGINAS[ruta]
                opcion = ft.Container(
                    ft.Row([ft.Icon(icono, color=color, size=22), texto(nombre, 14)], spacing=12),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=9),
                    border_radius=12,
                    ink=True,
                    on_click=lambda _, r=ruta, d=desplegable: self._ir_desde_menu(r, d),
                )
                self.botones_menu.append((ruta, opcion))
                controles.append(opcion)
        controles.append(ft.Container(height=12))
        if desplegable:
            return ft.Container(columna(controles, 2), padding=ft.Padding.symmetric(horizontal=10))
        return ft.Container(
            columna(controles, 2, scroll=ft.ScrollMode.AUTO, expand=True),
            padding=ft.Padding.symmetric(horizontal=10),
        )

    async def _pulsar_menu(self, _):
        if self.es_pc:
            self.menu_abierto = not self.menu_abierto
            self._medir()
            self._acomodar()
            if self.pagina_actual in SOLO_LECTURA:
                self.mostrar_pagina(self.pagina_actual)
            else:
                self.page.update()
        else:
            await self.page.show_drawer()

    async def _ir_desde_menu(self, ruta, desplegable):
        if desplegable:
            await self.page.close_drawer()
        self.mostrar_pagina(ruta)

    # -------- NAVEGACIÓN --------
    def mostrar_pagina(self, pagina):
        self._recargar()
        cambia = pagina != self.pagina_actual
        self.pagina_actual = pagina
        self._refrescar_selector_mes()
        self.dropdown_mes.visible = pagina in CON_MES

        if cambia:  # Una zona nueva empieza arriba; si es la misma, conserva la posición.
            self.content = columna([], spacing=14)
            self.zona.content = ft.Column(
                [
                    ft.Container(
                        self.content,
                        alignment=ft.Alignment.TOP_CENTER,
                        padding=ft.Padding.only(top=6, bottom=24),
                    )
                ],
                scroll=ft.ScrollMode.AUTO,
                expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        self.content.width = self.ancho_util
        self.content.controls.clear()
        if pagina != "inicio":
            _, titulo, icono, color = PAGINAS[pagina]
            self.content.controls.append(
                ft.Row([chip_icono(icono, color, 40), texto(titulo, 21, negrita=True, expand=True)], spacing=12)
            )

        for ruta, opcion in self.botones_menu:
            activa = ruta == pagina
            opcion.gradient = degradado(AZUL, alfa(AZUL, 0.25)) if activa else None
            opcion.content.controls[0].color = TEXTO if activa else PAGINAS[ruta][3]
        for ruta, opcion in self.botones_barra.items():
            activa = ruta == pagina
            opcion.gradient = degradado("#2F7BFF", "#0B3BB5", vertical=True) if activa else None
            opcion.shadow = ft.BoxShadow(blur_radius=12, color=alfa(AZUL, 0.6)) if activa else None

        getattr(self, f"page_{pagina}")()
        self.page.update()

    def _meses_disponibles(self):
        meses = {clave_mes_actual(), self.mes_seleccionado}
        meses.update(m["mes"] for m in self.datos["movimientos"] if m.get("mes"))
        return sorted(meses, reverse=True)

    def _refrescar_selector_mes(self):
        self.dropdown_mes.options = [
            ft.dropdown.Option(key=m, text=etiqueta_corta(m)) for m in self._meses_disponibles()
        ]
        self.dropdown_mes.value = self.mes_seleccionado

    def _on_cambio_mes(self, e):
        if e.control.value:
            self.mes_seleccionado = e.control.value
            self.mostrar_pagina(self.pagina_actual)

    # -------- DATOS COMPARTIDOS ENTRE DISPOSITIVOS --------
    def _canal(self):
        return f"cuenta-{self.usuario_id}"

    def _avisar(self):
        self.page.pubsub.send_others_on_topic(self._canal(), "cambio")

    async def _al_cambiar_en_otro(self, _canal, _mensaje):
        """Otro dispositivo de esta cuenta guardó algo: se muestra al momento.

        En las pantallas con formularios no se redibuja, para no borrar lo que
        se está escribiendo; ahí los datos se releen al guardar o al cambiar.
        """
        if self.pagina_actual in SOLO_LECTURA:
            self.mostrar_pagina(self.pagina_actual)

    def _recargar(self):
        try:
            self.datos = normalizar_datos(self.cuentas.cargar_datos(self.usuario_id))
            self.cierres = self.cuentas.cargar_cierres(self.usuario_id)
        except ErrorCuenta as ex:
            self._toast(str(ex), ROJO_OSCURO)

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
            self._toast(str(ex), ROJO_OSCURO)
            self.mostrar_pagina(self.pagina_actual)
            return False
        except ErrorCuenta as ex:
            self._toast(str(ex), ROJO_OSCURO)
            return False
        self._avisar()
        return True

    def _salir(self):
        self.page.pubsub.unsubscribe_all()
        self.page.on_resize = None
        self.page.drawer = None
        self.al_salir()

    # -------- AYUDAS --------
    def moneda(self):
        return self.datos["ajustes"].get("moneda", "S/")

    def formato_dinero(self, valor):
        valor = float(valor)
        return f"{'-' if valor < 0 else ''}{self.moneda()} {abs(valor):,.2f}"

    def _toast(self, mensaje, color):
        self.page.show_dialog(
            ft.SnackBar(content=ft.Text(mensaje, color=TEXTO, weight=ft.FontWeight.BOLD), bgcolor=color)
        )

    def _abrir_dialogo(self, dialogo):
        self.page.show_dialog(dialogo)

    def _cerrar_dialogo(self, dialogo):
        dialogo.open = False
        self.page.update()

    def _formulario(self, titulo, controles, aceptar, al_aceptar, cancelar="Cancelar"):
        """Ventana con campos. al_aceptar recibe la ventana para poder cerrarla."""
        dlg = ft.AlertDialog(
            modal=True,
            bgcolor="#08184F",
            scrollable=True,
            title=texto(titulo, 19, negrita=True),
            content=ft.Container(
                columna(controles, 12, tight=True),
                width=min(420, self.ancho - 60),
                padding=ft.Padding.only(top=8),
            ),
        )
        dlg.actions = [
            ft.TextButton(cancelar, on_click=lambda _: self._cerrar_dialogo(dlg)),
            boton(aceptar, AZUL, lambda _: al_aceptar(dlg)),
        ]
        self._abrir_dialogo(dlg)

    def _confirmar(self, titulo, mensaje, on_ok, siempre=False):
        if not siempre and not self.datos["ajustes"]["confirmaciones"]:
            on_ok()
            return
        dlg = ft.AlertDialog(
            modal=True, bgcolor="#08184F", title=texto(titulo, 19, negrita=True), content=texto(mensaje, 14)
        )

        def aceptar(_):
            self._cerrar_dialogo(dlg)
            on_ok()

        dlg.actions = [
            ft.TextButton("Cancelar", on_click=lambda _: self._cerrar_dialogo(dlg)),
            boton("Sí, continuar", ROJO_OSCURO, aceptar),
        ]
        self._abrir_dialogo(dlg)

    def _descargar(self, nombre, contenido):
        """Entrega el archivo a este usuario, sin dejar copia en el servidor."""

        async def guardar():
            try:
                ruta = await ft.FilePicker().save_file(file_name=nombre, src_bytes=contenido)
            except Exception as ex:
                print(f"No se pudo descargar {nombre}: {ex!r}")
                self._toast("No se pudo descargar el archivo.", ROJO_OSCURO)
                return
            # En la web no se devuelve ruta; en escritorio, None es "cancelado".
            if ruta or self.page.web:
                self._toast(f"Archivo listo: {nombre}", "#07955C")

        self.page.run_task(guardar)
