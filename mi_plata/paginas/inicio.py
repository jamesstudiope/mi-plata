"""Pantalla de inicio: el resumen completo del mes."""
import flet as ft
import flet_charts as fch

from ..base import COLOR_MAP, consejo_del_mes, resumen_de_mes, truncar
from ..ui import (
    AMARILLO, AZUL, CELESTE, MORADO, ROJO, SUAVE, TEXTO, TURQUESA, VERDE, VERDE_OSCURO,
    barra, boton, boton_borde, chip_icono, columna, fila_igual, icono_categoria, imagen,
    resaltado, tam, tarjeta, texto, titulo_tarjeta,
)


class PaginaInicio:
    def page_inicio(self):
        resumen = resumen_de_mes(self.datos, self.mes_seleccionado)
        ingresos, gastos, saldo, por_cat, movs = resumen
        ancho = self.ancho_util
        medio = ancho >= 620  # Tablet o PC: hay sitio para tarjetas lado a lado.

        self.content.controls.append(self._totales(ingresos, gastos, saldo, ancho))
        meta = self._tarjeta_meta()
        categorias = self._tarjeta_categorias(gastos, por_cat)
        torta = self._tarjeta_torta(gastos, por_cat)
        consejo = self._tarjeta_consejo()

        if ancho >= 960:
            resumen_mes = self._tarjeta_resumen(ingresos, gastos, saldo, ancho / 3)
            categorias.expand, torta.expand = 7, 5
            meta.expand = resumen_mes.expand = consejo.expand = 1
            filas = [
                fila_igual([categorias, torta]),
                fila_igual([meta, resumen_mes, consejo]),
            ]
        elif medio:
            resumen_mes = self._tarjeta_resumen(ingresos, gastos, saldo, ancho / 2)
            resumen_mes.expand = consejo.expand = 1
            torta.expand, accesos = 3, self._accesos(True, apilados=True)
            accesos.expand = 2
            filas = [
                meta, categorias, fila_igual([resumen_mes, consejo]), fila_igual([torta, accesos]),
            ]
        else:
            resumen_mes = self._tarjeta_resumen(ingresos, gastos, saldo, ancho)
            filas = [meta, categorias, resumen_mes, consejo, torta]
        if not medio or ancho >= 960:
            filas.append(self._accesos(medio))
        self.content.controls += [*filas, self._ultimos(movs)]

    # -------- TOTALES --------
    def _totales(self, ingresos, gastos, saldo, ancho):
        cada = (ancho - 20) / 3
        grande = cada >= 200
        tarjetas = []
        for rotulo, valor, icono, color, color_texto in (
            ("SALDO DISPONIBLE", saldo, ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, AZUL, "#8CC4FF"),
            ("TOTAL GANADO", ingresos, ft.Icons.EMOJI_EVENTS_OUTLINED, TURQUESA, "#3DF5DF"),
            ("TOTAL GASTADO", gastos, ft.Icons.CREDIT_CARD, MORADO, "#FF6B86"),
        ):
            monto = self.formato_dinero(valor)
            libre = cada - (92 if grande else 18)
            color_monto = "#FF9DAE" if valor < 0 else TEXTO
            centrado = None if grande else ft.TextAlign.CENTER
            textos = columna(
                [
                    texto(
                        rotulo if grande else rotulo.replace(" ", "\n"),
                        13 if grande else 10.5, color_texto, True, text_align=centrado,
                    ),
                    texto(monto, tam(monto, libre, 26, 8), color_monto, True, no_wrap=True, text_align=centrado),
                ],
                spacing=4,
            )
            if grande:
                textos.expand = True
                textos.alignment = ft.MainAxisAlignment.CENTER
                contenido = ft.Row([ft.Icon(icono, color=color_texto, size=44), textos], spacing=16)
            else:
                contenido = columna([ft.Icon(icono, color=color_texto, size=28), textos], spacing=6)
            tarjetas.append(
                tarjeta(contenido, color, intenso=True, padding=16 if grande else 8, expand=1)
            )
        return fila_igual(tarjetas, spacing=10)

    # -------- META --------
    def _tarjeta_meta(self):
        meta = self._meta_activa()
        objetivo = max(1.0, float(meta.get("objetivo", 400.0)))
        ahorrado = float(meta.get("ahorrado", 0.0))
        pct = min(100.0, ahorrado / objetivo * 100.0)
        lista = ahorrado >= objetivo
        color = VERDE if lista else AMARILLO
        estado = (
            "🎉 ¡Meta alcanzada!" if lista else f"Te faltan {self.formato_dinero(objetivo - ahorrado)}"
        )
        return tarjeta(
            columna(
                [
                    titulo_tarjeta(
                        f"Meta: {truncar(meta.get('nombre', 'Mi meta'), 26)}",
                        "iconos/meta.png",
                        texto(f"{pct:.0f}%", 20, color, True),
                    ),
                    barra(pct, color, 12),
                    texto(
                        f"{self.formato_dinero(ahorrado)} / {self.formato_dinero(objetivo)}  •  {estado}",
                        13,
                        VERDE if lista else SUAVE,
                    ),
                    ft.Row(
                        [
                            boton(
                                "Aportar a mi meta",
                                VERDE,
                                lambda _: self.aportar_a_meta(),
                                ft.Icons.ADD,
                                "#03210F",
                            )
                        ]
                    ),
                ]
            )
        )

    # -------- CATEGORÍAS --------
    def _tarjeta_categorias(self, gastos, por_cat):
        filas = [
            titulo_tarjeta(
                "Gastos por categoría",
                ft.Icon(ft.Icons.LEADERBOARD, color=CELESTE, size=26),
                boton_borde("Ver más  ›", lambda _: self.mostrar_pagina("estadisticas")),
            )
        ]
        if not gastos:
            filas.append(texto("Aún no registras gastos este mes. Toca Agregar para empezar.", 13, SUAVE))
        for cat, monto in sorted(por_cat.items(), key=lambda x: x[1], reverse=True)[:6]:
            filas.append(self.fila_categoria(cat, monto, gastos))
        return tarjeta(columna(filas, spacing=12))

    def fila_categoria(self, cat, monto, gastos, decimales=0):
        color = COLOR_MAP.get(cat, CELESTE)
        pct = monto / gastos * 100.0 if gastos else 0.0
        tope = float(self.datos["presupuestos"].get(cat) or 0.0)
        aviso = []
        if tope:
            uso = monto / tope * 100.0
            aviso = [
                texto(
                    f"¡Pasaste el tope! {uso:.0f}%" if uso > 100 else f"{uso:.0f}% del tope",
                    11,
                    ROJO if uso > 100 else AMARILLO if uso >= 80 else SUAVE,
                    uso >= 80,
                )
            ]
        return ft.Row(
            [
                icono_categoria(cat, 32),
                columna(
                    [
                        ft.Row(
                            [
                                texto(cat, 14, negrita=True, expand=True, no_wrap=True),
                                texto(
                                    f"{pct:.{decimales}f}% - {self.formato_dinero(monto)}", 13, color, True
                                ),
                            ]
                        ),
                        barra(pct, color),
                        *aviso,
                    ],
                    spacing=5,
                    expand=True,
                ),
            ],
            spacing=12,
        )

    # -------- RESUMEN Y CONSEJO --------
    def _tarjeta_resumen(self, ingresos, gastos, ahorro, ancho):
        cada = (ancho - 60) / 3
        partes = []
        for rotulo, valor, icono, color in (
            ("Ingresos", ingresos, ft.Icon(ft.Icons.ARROW_UPWARD_ROUNDED, color=VERDE, size=28), TEXTO),
            ("Gastos", gastos, ft.Icon(ft.Icons.ARROW_DOWNWARD_ROUNDED, color=ROJO, size=28), TEXTO),
            ("Ahorro", ahorro, imagen("chanchito.png", 28), VERDE if ahorro >= 0 else ROJO),
        ):
            monto = self.formato_dinero(valor)
            if partes:
                partes.append(ft.Container(width=1, height=72, bgcolor="#2B5BD7"))
            partes.append(
                ft.Column(
                    [
                        icono,
                        texto(rotulo, 12, SUAVE),
                        texto(monto, tam(monto, cada, 16), color, True, no_wrap=True),
                    ],
                    spacing=4,
                    expand=1,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                )
            )
        return tarjeta(
            columna([titulo_tarjeta("Resumen del mes", "iconos/resumen.png"), ft.Row(partes, spacing=6)], 14)
        )

    def _tarjeta_consejo(self):
        mensaje, tono = consejo_del_mes(self.datos, self.mes_seleccionado, self.formato_dinero)
        color = {"bien": VERDE, "alerta": ROJO}.get(tono, AMARILLO)
        return tarjeta(
            columna(
                [
                    titulo_tarjeta("Consejo de Mi Finanzas", "iconos/consejo.png"),
                    ft.Row(
                        [
                            ft.Container(resaltado(mensaje, 14, color), expand=True),
                            imagen("chanchito.png", 80),
                        ],
                        spacing=10,
                    ),
                ]
            )
        )

    # -------- TORTA --------
    def _tarjeta_torta(self, gastos, por_cat):
        titulo = titulo_tarjeta("¿EN QUÉ GASTÉ?", ft.Icon(ft.Icons.PIE_CHART, color=AMARILLO, size=26))
        partes = sorted(((c, m) for c, m in por_cat.items() if m > 0), key=lambda x: -x[1])
        if not partes:
            return tarjeta(
                columna([titulo, texto("Cuando registres un gasto, aquí verás en qué se fue tu dinero.", 13, SUAVE)])
            )
        secciones = [
            fch.PieChartSection(
                value=monto,
                # En porciones finas el texto no entra; el % queda en la lista.
                title=f"{monto / gastos * 100:.0f}%" if monto / gastos >= 0.07 else "",
                title_style=ft.TextStyle(size=13, color="#FFFFFF", weight=ft.FontWeight.BOLD),
                color=COLOR_MAP.get(cat, CELESTE),
                border_side=ft.BorderSide(1.5, "#DCE7FF"),
                radius=44,
            )
            for cat, monto in partes
        ]
        dona = fch.PieChart(
            sections=secciones, sections_space=0, center_space_radius=32, width=160, height=160
        )
        leyenda = columna(
            [
                ft.Row(
                    [
                        ft.Container(width=14, height=14, border_radius=4, bgcolor=COLOR_MAP.get(cat, CELESTE)),
                        columna(
                            [
                                texto(cat, 12, negrita=True, no_wrap=True),
                                texto(self.formato_dinero(monto), 12, SUAVE, no_wrap=True),
                            ],
                            spacing=0,
                            expand=True,
                        ),
                    ],
                    spacing=8,
                )
                for cat, monto in partes
            ],
            spacing=6,
            expand=True,
        )
        return tarjeta(
            columna(
                [
                    titulo,
                    ft.Row([dona, leyenda], spacing=16),
                    texto(
                        f"Total gastado: {self.formato_dinero(gastos)}",
                        14,
                        negrita=True,
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                spacing=12,
            )
        )

    # -------- ACCESOS Y ÚLTIMOS MOVIMIENTOS --------
    def _accesos(self, medio, apilados=False):
        tarjetas = []
        for titulo, detalle, icono, color, ruta in (
            ("Calendario Financiero", "Ver tus movimientos por fecha", ft.Icons.CALENDAR_MONTH, CELESTE, "calendario"),
            ("Mis Reportes", "Descargar en PDF", ft.Icons.DESCRIPTION, "#8CC4FF", "reportes"),
            ("Copia de Seguridad", "Protege tus datos", ft.Icons.VERIFIED_USER, VERDE, "respaldo"),
        ):
            if medio:
                contenido = ft.Row(
                    [
                        chip_icono(icono, color, 46),
                        columna(
                            [texto(titulo, 15, negrita=True), texto(f"{detalle} ›", 12, SUAVE)],
                            spacing=2,
                            expand=True,
                        ),
                    ],
                    spacing=12,
                )
            else:
                contenido = ft.Column(
                    [
                        chip_icono(icono, color, 42),
                        texto(titulo, 12, negrita=True, text_align=ft.TextAlign.CENTER),
                    ],
                    spacing=8,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                )
            tarjetas.append(
                tarjeta(
                    contenido,
                    AZUL,
                    intenso=True,
                    on_click=lambda _, r=ruta: self.mostrar_pagina(r),
                    padding=14 if medio else 10,
                    expand=1,
                )
            )
        return columna(tarjetas, 10) if apilados else fila_igual(tarjetas, spacing=10)

    def _ultimos(self, movs):
        filas = [
            titulo_tarjeta(
                "Últimos movimientos",
                ft.Icon(ft.Icons.HISTORY, color=VERDE_OSCURO if not movs else VERDE, size=26),
                boton_borde("Ver todo  ›", lambda _: self.mostrar_pagina("historial")),
            )
        ]
        if not movs:
            filas.append(texto("Sin movimientos en este mes.", 13, SUAVE))
        for m in reversed(movs[-4:]):
            filas.append(self.fila_movimiento(m))
        return tarjeta(columna(filas, spacing=12))
