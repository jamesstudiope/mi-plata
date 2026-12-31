"""Registrar y consultar ingresos y gastos: agregar, historial y calendario."""
import calendar
from datetime import datetime

import flet as ft

from ..base import (
    MESES_ES, NOMBRES_CATEGORIAS, ahora, agregar_movimiento, buscar_por_id, clave_mes,
    clave_mes_actual, cuenta_de, dia_del_mes, etiqueta_mes, fecha_con_hora, leer_fecha,
    leer_monto, monto_corto, mover_mes, resumen_de_mes,
)
from ..ui import (
    AZUL, BORDE, CELESTE, ROJO, ROJO_OSCURO, SUAVE, TEXTO, VERDE, VERDE_OSCURO,
    alfa, boton, boton_borde, boton_icono, campo, columna, icono_categoria, lista, tarjeta,
    texto, titulo_tarjeta, vacio,
)

DIAS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"]


class PaginasMovimientos:
    def fila_movimiento(self, m, acciones=False):
        es_ingreso = m["tipo"] == "Ingreso"
        cuentas = {c["id"]: c["nombre"] for c in self.datos["cuentas"]}
        detalle = f"{str(m.get('fecha', ''))[:10]} · {m.get('categoria', 'Otros')}"
        if len(cuentas) > 1:
            detalle += f" · {cuentas[cuenta_de(self.datos, m)]}"
        controles = [
            icono_categoria(m.get("categoria", "Otros"), 32),
            columna(
                [
                    texto(m["concepto"], 14, negrita=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                    texto(detalle, 11, SUAVE),
                ],
                spacing=2,
                expand=True,
            ),
            texto(
                f"{'+' if es_ingreso else '-'} {self.formato_dinero(m['monto'])}",
                13,
                VERDE if es_ingreso else ROJO,
                True,
                no_wrap=True,
            ),
        ]
        if acciones:
            controles.append(
                ft.Row(
                    [
                        boton_icono(
                            ft.Icons.EDIT_OUTLINED, CELESTE, "Editar", lambda _: self.editar_movimiento(m)
                        ),
                        boton_icono(
                            ft.Icons.DELETE_OUTLINE, ROJO, "Eliminar",
                            lambda _: self.eliminar_movimiento(m["id"]),
                        ),
                    ],
                    spacing=0,
                )
            )
        return ft.Row(controles, spacing=10)

    def _opciones_cuenta(self):
        return [(c["id"], c["nombre"]) for c in self.datos["cuentas"]]

    def lista_cuentas(self, cuenta_id=None):
        """Selector de cuenta. Solo se ve si hay más de una."""
        return lista(
            "Cuenta",
            str(cuenta_id or self.datos["cuentas"][0]["id"]),
            self._opciones_cuenta(),
            visible=len(self.datos["cuentas"]) > 1,
        )

    # -------- AGREGAR --------
    def page_agregar(self):
        dia = self.dia_nuevo
        self.dia_nuevo = None
        if dia is None:
            # Si está viendo otro mes, se propone ese mes y no el actual.
            if self.mes_seleccionado == clave_mes_actual():
                dia = ahora()
            else:
                dia = datetime.strptime(self.mes_seleccionado + "-01", "%Y-%m-%d")

        tipo = {"valor": "Gasto"}
        selector = ft.Row(spacing=10)

        def pintar_tipo():
            selector.controls = [
                ft.Container(
                    ft.Row(
                        [
                            ft.Icon(icono, color=color if tipo["valor"] == nombre else SUAVE),
                            texto(nombre, 15, TEXTO if tipo["valor"] == nombre else SUAVE, True),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                    ),
                    expand=1,
                    padding=12,
                    border_radius=12,
                    ink=True,
                    bgcolor=alfa(color, 0.28 if tipo["valor"] == nombre else 0.04),
                    border=ft.Border.all(1.4, color if tipo["valor"] == nombre else BORDE),
                    on_click=lambda _, n=nombre: elegir_tipo(n),
                )
                for nombre, icono, color in (
                    ("Gasto", ft.Icons.ARROW_DOWNWARD_ROUNDED, ROJO),
                    ("Ingreso", ft.Icons.ARROW_UPWARD_ROUNDED, VERDE),
                )
            ]

        def elegir_tipo(nombre):
            tipo["valor"] = nombre
            if nombre == "Ingreso" and dd_cat.value == "Comida":
                dd_cat.value = "Otros"
            pintar_tipo()
            self.page.update()

        pintar_tipo()
        e_monto = campo(f"Monto ({self.moneda()})", numero=True, text_size=22)
        e_concepto = campo("Concepto", hint_text="Ej.: almuerzo, pago de trabajo")
        dd_cat = lista("Categoría", "Comida", NOMBRES_CATEGORIAS)
        dd_cuenta = self.lista_cuentas()
        e_fecha = campo("Fecha (día/mes/año)", dia.strftime("%d/%m/%Y"), expand=True)

        def abrir_calendario(_):
            def elegido(e):
                valor = e.control.value
                if valor:
                    e_fecha.value = valor.strftime("%d/%m/%Y")
                    self.page.update()

            try:
                actual = leer_fecha(e_fecha.value)
            except ValueError:
                actual = ahora()
            self._abrir_dialogo(
                ft.DatePicker(
                    value=datetime(actual.year, actual.month, actual.day, 12),
                    first_date=datetime(2000, 1, 1),
                    last_date=datetime(2100, 12, 31),
                    help_text="Elige la fecha",
                    cancel_text="Cancelar",
                    confirm_text="Aceptar",
                    on_change=elegido,
                )
            )

        def guardar(_):
            concepto = (e_concepto.value or "").strip()
            if not concepto:
                self._toast("Escribe un concepto para el movimiento.", ROJO_OSCURO)
                return
            try:
                monto = leer_monto(e_monto.value)
                if monto <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Ingresa un monto numérico mayor a 0.", ROJO_OSCURO)
                return
            try:
                fecha = leer_fecha(e_fecha.value)
                if not 2000 <= fecha.year <= 2100:
                    raise ValueError
            except ValueError:
                self._toast("Escribe la fecha así: 31/12/2026.", ROJO_OSCURO)
                return
            if not self._modificar(
                lambda datos: agregar_movimiento(
                    datos, tipo["valor"], dd_cat.value or "Otros", concepto, monto, fecha,
                    int(dd_cuenta.value),
                )
            ):
                return
            self.mes_seleccionado = clave_mes(fecha)
            self._toast("Tu movimiento se guardó.", VERDE_OSCURO)
            self.mostrar_pagina("inicio")

        self.content.controls.append(
            tarjeta(
                columna(
                    [
                        selector,
                        e_monto,
                        e_concepto,
                        dd_cat,
                        dd_cuenta,
                        ft.Row(
                            [
                                e_fecha,
                                boton_icono(
                                    ft.Icons.CALENDAR_MONTH, CELESTE, "Elegir en el calendario", abrir_calendario
                                ),
                            ]
                        ),
                        boton("Guardar movimiento", VERDE_OSCURO, guardar, ft.Icons.CHECK),
                    ],
                    spacing=14,
                )
            )
        )

    # -------- HISTORIAL --------
    def page_historial(self):
        e_buscar = campo("Buscar", self.filtro_texto, prefix_icon=ft.Icons.SEARCH)
        dd_tipo = lista("Tipo", self.filtro_tipo, ["Todos", "Ingreso", "Gasto"])
        dd_cat = lista("Categoría", self.filtro_cat, ["Todas"] + NOMBRES_CATEGORIAS)

        def aplicar(_):
            self.filtro_texto = (e_buscar.value or "").strip()
            self.filtro_tipo = dd_tipo.value or "Todos"
            self.filtro_cat = dd_cat.value or "Todas"
            self.mostrar_pagina("historial")

        def limpiar(_):
            self.filtro_texto, self.filtro_tipo, self.filtro_cat = "", "Todos", "Todas"
            self.mostrar_pagina("historial")

        e_buscar.on_submit = aplicar
        self.content.controls.append(
            tarjeta(
                columna(
                    [
                        e_buscar,
                        ft.Row([dd_tipo, dd_cat], spacing=10),
                        ft.Row(
                            [
                                boton("Filtrar", AZUL, aplicar, ft.Icons.FILTER_ALT),
                                boton_borde("Limpiar", limpiar),
                            ],
                            wrap=True,
                        ),
                    ],
                    spacing=12,
                )
            )
        )

        movs = list(reversed(resumen_de_mes(self.datos, self.mes_seleccionado)[4]))
        q = self.filtro_texto.lower()
        movs = [
            m
            for m in movs
            if (q in m.get("concepto", "").lower() or q in m.get("categoria", "").lower())
            and self.filtro_tipo in ("Todos", m.get("tipo"))
            and self.filtro_cat in ("Todas", m.get("categoria"))
        ]
        subtotal = sum(
            float(m["monto"]) if m["tipo"] == "Ingreso" else -float(m["monto"]) for m in movs
        )
        self.content.controls.append(
            texto(f"{len(movs)} movimientos · Subtotal: {self.formato_dinero(subtotal)}", 13, CELESTE, True)
        )
        if not movs:
            self.content.controls.append(vacio("No hay movimientos con ese filtro."))
        for m in movs:
            self.content.controls.append(tarjeta(self.fila_movimiento(m, acciones=True), padding=10))

    def editar_movimiento(self, mov):
        e_conc = campo("Concepto", mov.get("concepto", ""))
        e_monto = campo("Monto", str(mov.get("monto", 0)), numero=True)
        dd_tipo = lista("Tipo", mov.get("tipo", "Gasto"), ["Ingreso", "Gasto"])
        dd_cat = lista("Categoría", mov.get("categoria", "Otros"), NOMBRES_CATEGORIAS)
        dd_cuenta = self.lista_cuentas(cuenta_de(self.datos, mov))
        fecha_antes = str(mov.get("fecha", ""))[:10]
        e_fecha = campo("Fecha (día/mes/año)", fecha_antes)

        def guardar(dlg):
            conc = (e_conc.value or "").strip()
            cambios = {}
            try:
                monto = leer_monto(e_monto.value)
                if not conc or monto <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Revisa concepto y monto.", ROJO_OSCURO)
                return
            if (e_fecha.value or "").strip() != fecha_antes:
                try:
                    fecha = leer_fecha(e_fecha.value)
                    if not 2000 <= fecha.year <= 2100:
                        raise ValueError
                except ValueError:
                    self._toast("Escribe la fecha así: 31/12/2026.", ROJO_OSCURO)
                    return
                cambios = {"fecha": fecha_con_hora(fecha), "mes": clave_mes(fecha)}

            def editar(datos):
                buscar_por_id(datos["movimientos"], mov["id"], "Ese movimiento").update(
                    concepto=conc,
                    monto=monto,
                    tipo=dd_tipo.value or "Gasto",
                    categoria=dd_cat.value or "Otros",
                    cuenta_id=int(dd_cuenta.value),
                    **cambios,
                )

            self._cerrar_dialogo(dlg)
            if self._modificar(editar):
                self.mostrar_pagina(self.pagina_actual)

        self._formulario(
            "Editar movimiento", [e_conc, e_monto, dd_tipo, dd_cat, dd_cuenta, e_fecha], "Guardar", guardar
        )

    def eliminar_movimiento(self, mov_id):
        def borrar():
            def quitar(datos):
                datos["movimientos"] = [m for m in datos["movimientos"] if m.get("id") != mov_id]

            if not self._modificar(quitar):
                return
            self._toast("Movimiento eliminado.", ROJO_OSCURO)
            self.mostrar_pagina(self.pagina_actual)

        self._confirmar("Eliminar", "¿Seguro que deseas eliminar este movimiento?", borrar)

    # -------- CALENDARIO --------
    def page_calendario(self):
        clave = self.mes_seleccionado
        anio, mes = map(int, clave.split("-"))
        movs = resumen_de_mes(self.datos, clave)[4]
        por_dia, sin_dia = {}, []
        for m in movs:
            dia = dia_del_mes(m, clave)
            por_dia.setdefault(dia, []).append(m) if dia else sin_dia.append(m)
        hoy = ahora()
        es_mes_actual = clave == clave_mes_actual()
        if self.dia_calendario is None or self.dia_calendario[0] != clave:
            self.dia_calendario = (clave, hoy.day if es_mes_actual else 1)
        elegido = self.dia_calendario[1]
        celda_ancha = self.ancho_util >= 620

        def ir(pasos):
            self.mes_seleccionado = mover_mes(clave, pasos)
            self.mostrar_pagina("calendario")

        def elegir(dia):
            self.dia_calendario = (clave, dia)
            self.mostrar_pagina("calendario")

        def celda(dia):
            if not dia:
                return ft.Container(expand=1)
            del_dia = por_dia.get(dia, [])
            entra = sum(float(m["monto"]) for m in del_dia if m["tipo"] == "Ingreso")
            sale = sum(float(m["monto"]) for m in del_dia if m["tipo"] == "Gasto")
            es_hoy = es_mes_actual and dia == hoy.day
            lineas = [texto(str(dia), 13, CELESTE if es_hoy else TEXTO, es_hoy or bool(del_dia))]
            letra = 12 if celda_ancha else 9.5
            if entra:
                lineas.append(texto(f"+{monto_corto(entra)}", letra, VERDE, True, no_wrap=True))
            if sale:
                lineas.append(texto(f"-{monto_corto(sale)}", letra, ROJO, True, no_wrap=True))
            return ft.Container(
                ft.Column(lineas, spacing=1, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                expand=1,
                height=76 if celda_ancha else 58,
                padding=ft.Padding.only(top=5),
                border_radius=10,
                ink=True,
                alignment=ft.Alignment.TOP_CENTER,
                bgcolor=alfa(AZUL, 0.5 if dia == elegido else 0.14 if del_dia else 0.04),
                border=ft.Border.all(1.4, CELESTE if dia == elegido else alfa(BORDE, 0.35)),
                on_click=lambda _: elegir(dia),
            )

        semanas = calendar.Calendar().monthdayscalendar(anio, mes)
        self.content.controls.append(
            tarjeta(
                columna(
                    [
                        ft.Row(
                            [
                                boton_icono(ft.Icons.CHEVRON_LEFT, CELESTE, "Mes anterior", lambda _: ir(-1)),
                                texto(
                                    etiqueta_mes(clave), 17, negrita=True, expand=True,
                                    text_align=ft.TextAlign.CENTER,
                                ),
                                boton_icono(ft.Icons.CHEVRON_RIGHT, CELESTE, "Mes siguiente", lambda _: ir(1)),
                            ]
                        ),
                        ft.Row(
                            [
                                texto(d, 12, SUAVE, True, expand=1, text_align=ft.TextAlign.CENTER)
                                for d in DIAS
                            ],
                            spacing=4,
                        ),
                        *(ft.Row([celda(d) for d in semana], spacing=4) for semana in semanas),
                    ],
                    spacing=6,
                ),
                padding=10,
            )
        )

        def agregar_aqui(_):
            self.dia_nuevo = datetime(anio, mes, elegido)
            self.mostrar_pagina("agregar")

        detalle = [
            titulo_tarjeta(
                f"{elegido} de {MESES_ES[mes - 1].lower()}",
                ft.Icon(ft.Icons.EVENT, color=CELESTE),
                boton_borde("Agregar", agregar_aqui, ft.Icons.ADD, VERDE),
            )
        ]
        del_dia = por_dia.get(elegido, [])
        if not del_dia:
            detalle.append(texto("Sin movimientos este día.", 13, SUAVE))
        detalle += [self.fila_movimiento(m, acciones=True) for m in reversed(del_dia)]
        self.content.controls.append(tarjeta(columna(detalle, spacing=12)))
        if sin_dia:
            self.content.controls.append(
                tarjeta(
                    columna(
                        [
                            titulo_tarjeta("Registrados con fecha de otro mes", ft.Icon(ft.Icons.INFO_OUTLINE, color=SUAVE)),
                            *(self.fila_movimiento(m, acciones=True) for m in sin_dia),
                        ],
                        spacing=12,
                    )
                )
            )
