"""Análisis: estadísticas, reportes y cierres de mes."""
import csv
import io

import flet as ft

from ..base import (
    ahora, clave_mes_actual, etiqueta_corta, etiqueta_mes, mes_anterior, mover_mes, resumen_de_mes,
)
from ..cuentas import ErrorCuenta
from ..reportes import pdf_del_mes
from ..ui import (
    AZUL, CELESTE, MORADO, ROJO, ROJO_OSCURO, SUAVE, TEXTO, VERDE, VERDE_OSCURO,
    boton, boton_borde, chip_icono, columna, degradado, tarjeta, texto, titulo_tarjeta, alfa,
)


class PaginasAnalisis:
    # -------- ESTADÍSTICAS --------
    def page_estadisticas(self):
        clave = self.mes_seleccionado
        ingresos, gastos, saldo, por_cat, _ = resumen_de_mes(self.datos, clave)
        previo = mes_anterior(clave)
        _, gastos_prev, saldo_prev, _, _ = resumen_de_mes(self.datos, previo)
        dif = gastos - gastos_prev
        if not gastos_prev:
            frase, color = f"No hay gastos en {etiqueta_mes(previo)} para comparar.", SUAVE
        elif dif > 0:
            frase = f"Gastaste {self.formato_dinero(dif)} más que en {etiqueta_mes(previo)} (+{dif / gastos_prev * 100:.0f}%)."
            color = ROJO
        else:
            frase = f"Gastaste {self.formato_dinero(-dif)} menos que en {etiqueta_mes(previo)} ({dif / gastos_prev * 100:.0f}%)."
            color = VERDE
        self.content.controls.append(
            tarjeta(
                columna(
                    [
                        titulo_tarjeta(etiqueta_mes(clave), "iconos/resumen.png"),
                        texto(
                            f"Ganado: {self.formato_dinero(ingresos)}  ·  Gastado: {self.formato_dinero(gastos)}  ·  "
                            f"Ahorro: {self.formato_dinero(saldo)}",
                            13, CELESTE,
                        ),
                        texto(frase, 14, color, True),
                        texto(f"Ahorro de {etiqueta_mes(previo)}: {self.formato_dinero(saldo_prev)}", 12, SUAVE),
                    ],
                    spacing=8,
                )
            )
        )
        self.content.controls.append(self._grafico_seis_meses(clave))
        filas = [titulo_tarjeta("Gastos por categoría", ft.Icon(ft.Icons.LEADERBOARD, color=CELESTE))]
        if not gastos:
            filas.append(texto("Sin gastos en este mes.", 13, SUAVE))
        for cat, monto in sorted(por_cat.items(), key=lambda x: -x[1]):
            filas.append(self.fila_categoria(cat, monto, gastos, decimales=1))
        self.content.controls.append(tarjeta(columna(filas, spacing=14)))

    def _grafico_seis_meses(self, clave):
        meses = [mover_mes(clave, -i) for i in range(5, -1, -1)]
        valores = [resumen_de_mes(self.datos, m)[:2] for m in meses]
        mayor = max(max(v) for v in valores) or 1.0
        alto = 130

        def columna_mes(mes, ingreso, gasto):
            def palo(valor, color):
                return ft.Container(
                    width=16,
                    height=max(2, alto * valor / mayor),
                    border_radius=ft.BorderRadius.only(top_left=5, top_right=5),
                    gradient=degradado(color, alfa(color, 0.45), vertical=True),
                    tooltip=self.formato_dinero(valor),
                )

            return ft.Column(
                [
                    ft.Row(
                        [palo(ingreso, VERDE), palo(gasto, ROJO)],
                        spacing=3,
                        height=alto,
                        alignment=ft.MainAxisAlignment.CENTER,
                        vertical_alignment=ft.CrossAxisAlignment.END,
                    ),
                    texto(etiqueta_corta(mes)[:3], 12, TEXTO if mes == clave else SUAVE, mes == clave),
                ],
                expand=1,
                spacing=6,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )

        def marca(color, nombre):
            return ft.Row(
                [ft.Container(width=12, height=12, border_radius=4, bgcolor=color), texto(nombre, 12, SUAVE)],
                spacing=6, tight=True,
            )

        return tarjeta(
            columna(
                [
                    titulo_tarjeta("Últimos 6 meses", ft.Icon(ft.Icons.BAR_CHART, color=VERDE)),
                    ft.Row([columna_mes(m, *v) for m, v in zip(meses, valores)], spacing=4),
                    ft.Row(
                        [marca(VERDE, "Ingresos"), marca(ROJO, "Gastos")],
                        alignment=ft.MainAxisAlignment.CENTER, spacing=20,
                    ),
                ],
                spacing=12,
            )
        )

    # -------- REPORTES --------
    def page_reportes(self):
        mes = etiqueta_mes(self.mes_seleccionado)
        for titulo, detalle, icono, color, rotulo, accion in (
            ("Reporte en PDF", f"Resumen, categorías, cuentas y movimientos de {mes}.",
             ft.Icons.PICTURE_AS_PDF, ROJO, "Descargar PDF", self.exportar_pdf),
            ("Hoja de cálculo (CSV)", f"Movimientos de {mes}, para abrir en Excel.",
             ft.Icons.TABLE_CHART, VERDE, "Descargar CSV", self.exportar_csv),
            ("Reporte rápido", "Un resumen corto para copiar y enviar por WhatsApp.",
             ft.Icons.CONTENT_PASTE, CELESTE, "Ver y copiar", self.abrir_reporte_rapido),
        ):
            self.content.controls.append(
                tarjeta(
                    columna(
                        [
                            ft.Row(
                                [
                                    chip_icono(icono, color, 46),
                                    columna(
                                        [texto(titulo, 16, negrita=True), texto(detalle, 13, SUAVE)], 2, expand=True
                                    ),
                                ],
                                spacing=12,
                            ),
                            ft.Row([boton(rotulo, AZUL, lambda _, a=accion: a(), ft.Icons.DOWNLOAD if "Descargar" in rotulo else ft.Icons.CONTENT_COPY)]),
                        ],
                        spacing=12,
                    ),
                    color,
                )
            )

    def exportar_pdf(self):
        try:
            contenido = pdf_del_mes(self.datos, self.mes_seleccionado, self.usuario, self.formato_dinero)
        except Exception as ex:
            print(f"No se pudo crear el PDF: {ex!r}")
            self._toast("No se pudo crear el PDF.", ROJO_OSCURO)
            return
        self._descargar(f"mi_finanzas_{self.mes_seleccionado}.pdf", contenido)

    def exportar_csv(self):
        nombres = {c["id"]: c["nombre"] for c in self.datos["cuentas"]}
        salida = io.StringIO(newline="")
        writer = csv.writer(salida)
        writer.writerow(["Fecha", "Mes", "Tipo", "Categoria", "Concepto", "Monto", "Cuenta"])
        for m in resumen_de_mes(self.datos, self.mes_seleccionado)[4]:
            writer.writerow(
                [m.get("fecha", ""), m["mes"], m["tipo"], m.get("categoria", ""), m["concepto"], m["monto"],
                 nombres.get(m.get("cuenta_id"), self.datos["cuentas"][0]["nombre"])]
            )
        self._descargar(f"mi_finanzas_{self.mes_seleccionado}.csv", salida.getvalue().encode("utf-8-sig"))

    def abrir_reporte_rapido(self):
        ingresos, gastos, saldo, por_cat, movs = resumen_de_mes(self.datos, self.mes_seleccionado)
        meta = self._meta_activa()
        cobrar, pagar = (
            sum(float(d.get("pendiente", 0.0)) for d in self.datos["deudas"] if d.get("tipo") == tipo)
            for tipo in ("Por cobrar", "Por pagar")
        )
        dinero = self.formato_dinero
        lineas = [
            f"📊 Mi Finanzas — {etiqueta_mes(self.mes_seleccionado)}",
            f"Ganado: {dinero(ingresos)}",
            f"Gastado: {dinero(gastos)}",
            f"Saldo: {dinero(saldo)} ({len(movs)} mov.)",
            f"Meta ({meta.get('nombre')}): {dinero(meta.get('ahorrado', 0.0))} / {dinero(meta.get('objetivo', 1.0))}",
            f"Me deben: {dinero(cobrar)} | Debo: {dinero(pagar)}",
        ]
        if por_cat:
            lineas.append("Top gastos:")
            lineas += [f"  - {c}: {dinero(m)}" for c, m in sorted(por_cat.items(), key=lambda x: -x[1])[:3]]
        contenido = "\n".join(lineas)

        async def copiar():
            try:
                await ft.Clipboard().set(contenido)
                self._toast("Reporte copiado.", VERDE_OSCURO)
            except Exception as ex:
                print(f"No se pudo copiar: {ex!r}")
                self._toast("Copia el texto manualmente desde el cuadro.", MORADO)

        self._formulario(
            "Reporte rápido", [ft.Text(contenido, selectable=True, color=TEXTO)], "Copiar",
            lambda _dlg: self.page.run_task(copiar), cancelar="Cerrar",
        )

    # -------- CIERRES --------
    def page_cierres(self):
        clave = self.mes_seleccionado
        ingresos, gastos, saldo, _, movs = resumen_de_mes(self.datos, clave)
        self.content.controls.append(
            tarjeta(
                columna(
                    [
                        titulo_tarjeta(f"Cerrar {etiqueta_mes(clave)}", ft.Icon(ft.Icons.LOCK_CLOCK, color=CELESTE)),
                        texto("Guarda una foto de los totales del mes. Tus movimientos no se borran.", 13, SUAVE),
                        texto(
                            f"Ganado: {self.formato_dinero(ingresos)}  ·  Gastado: {self.formato_dinero(gastos)}  ·  "
                            f"Saldo: {self.formato_dinero(saldo)}",
                            13, CELESTE,
                        ),
                        ft.Row(
                            [
                                boton("Cerrar mes", AZUL, lambda _: self.cerrar_mes(), ft.Icons.LOCK),
                                boton_borde(
                                    "Borrar movimientos del mes", lambda _: self.borrar_mes(), ft.Icons.DELETE_OUTLINE, ROJO
                                ),
                            ],
                            wrap=True,
                        ),
                    ]
                )
            )
        )
        filas = [titulo_tarjeta("Cierres guardados", ft.Icon(ft.Icons.INVENTORY_2_OUTLINED, color=VERDE))]
        if not self.cierres:
            filas.append(texto("Aún no has cerrado ningún mes.", 13, SUAVE))
        for c in reversed(self.cierres):
            filas.append(
                columna(
                    [
                        ft.Row(
                            [
                                texto(c["etiqueta"], 14, negrita=True, expand=True),
                                texto(self.formato_dinero(c["saldo"]), 14, VERDE if c["saldo"] >= 0 else ROJO, True),
                            ]
                        ),
                        texto(
                            f"Ganado {self.formato_dinero(c['ingresos'])} · Gastado {self.formato_dinero(c['gastos'])} · "
                            f"{c['cantidad_movimientos']} mov. · {c['fecha_cierre']}",
                            12, SUAVE,
                        ),
                    ],
                    spacing=2,
                )
            )
        self.content.controls.append(tarjeta(columna(filas, spacing=14)))

    def cerrar_mes(self):
        mes = self.mes_seleccionado
        saldo = resumen_de_mes(self.datos, mes)[2]
        ya = any(c["mes"] == mes for c in self.cierres)

        def cerrar():
            self._recargar()
            ingresos, gastos, saldo, _, movs = resumen_de_mes(self.datos, mes)
            cierre = {
                "mes": mes,
                "etiqueta": etiqueta_mes(mes),
                "fecha_cierre": ahora().strftime("%d/%m/%Y %H:%M"),
                "ingresos": round(ingresos, 2),
                "gastos": round(gastos, 2),
                "saldo": round(saldo, 2),
                "cantidad_movimientos": len(movs),
            }
            try:
                self.cuentas.agregar_cierres(self.usuario_id, [cierre])
            except ErrorCuenta as ex:
                self._toast(str(ex), ROJO_OSCURO)
                return
            self._toast("Cierre guardado.", VERDE_OSCURO)
            self.mostrar_pagina("cierres")

        self._confirmar(
            "Cerrar mes",
            ("Ya cerraste este mes; se guardará otro cierre.\n" if ya else "")
            + f"¿Guardar el cierre de {etiqueta_mes(mes)}?\nSaldo: {self.formato_dinero(saldo)}",
            cerrar,
        )

    def borrar_mes(self):
        mes = self.mes_seleccionado

        def borrar():
            def quitar(datos):
                datos["movimientos"] = [m for m in datos["movimientos"] if m.get("mes") != mes]

            if not self._modificar(quitar):
                return
            self._toast("Se borraron los movimientos del mes.", ROJO_OSCURO)
            self.mostrar_pagina("cierres")

        aviso = "" if mes == clave_mes_actual() else "Ojo: no es el mes actual.\n"
        self._confirmar(
            "Borrar todo el mes",
            f"{aviso}¿Borrar todos los movimientos de {etiqueta_mes(mes)}? También cambia el saldo de tus cuentas.\n"
            "Tus metas, deudas, plantillas y ajustes se mantienen.",
            borrar,
        )
