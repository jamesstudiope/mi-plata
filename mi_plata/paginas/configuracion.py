"""Configuración: ajustes, copia de seguridad y usuario."""
import flet as ft

from ..base import MONEDAS, ErrorCambio, ahora, crear_copia, leer_copia
from ..cuentas import CLAVE_MIN, ErrorCuenta
from ..ui import (
    AZUL, CELESTE, ROJO, ROJO_OSCURO, SUAVE, VERDE, VERDE_OSCURO,
    boton, boton_borde, campo, chip_icono, columna, lista, tarjeta, texto, titulo_tarjeta,
)

MAX_COPIA = 10 * 1024 * 1024


class PaginasConfiguracion:
    # -------- AJUSTES --------
    def page_ajustes(self):
        al_abrir = dict(self.datos["ajustes"])
        v_mon = lista("Moneda", self.moneda(), MONEDAS)
        v_conf = ft.Switch(value=al_abrir["confirmaciones"], active_color=VERDE)
        v_desc = ft.Switch(value=al_abrir["descontar_meta_del_saldo"], active_color=VERDE)

        def opcion(interruptor, titulo, detalle):
            return ft.Row(
                [columna([texto(titulo, 14, negrita=True), texto(detalle, 12, SUAVE)], 2, expand=True), interruptor],
                spacing=10,
            )

        def guardar(_):
            nuevos = {
                "moneda": v_mon.value or "S/",
                "confirmaciones": bool(v_conf.value),
                "descontar_meta_del_saldo": bool(v_desc.value),
            }

            def cambiar(datos):
                # Solo lo que se tocó, para no deshacer lo hecho en otro dispositivo.
                for nombre, valor in nuevos.items():
                    if valor != al_abrir[nombre]:
                        datos["ajustes"][nombre] = valor

            if self._modificar(cambiar):
                self._toast("Ajustes guardados.", VERDE_OSCURO)
                self.mostrar_pagina("ajustes")

        self.content.controls.append(
            tarjeta(
                columna(
                    [
                        v_mon,
                        opcion(v_conf, "Pedir confirmación", "Pregunta antes de borrar o cerrar algo."),
                        opcion(v_desc, "Descontar aportes a metas", "Cada aporte se registra como gasto del mes."),
                        boton("Guardar ajustes", VERDE_OSCURO, guardar, ft.Icons.CHECK),
                    ],
                    spacing=18,
                )
            )
        )

    # -------- COPIA DE SEGURIDAD --------
    def page_respaldo(self):
        for titulo, detalle, icono, color, control in (
            (
                "Descargar copia",
                "Guarda en tu celular o PC un archivo con todo: movimientos, cuentas, metas, deudas, ajustes y cierres.",
                ft.Icons.CLOUD_DOWNLOAD_OUTLINED, VERDE,
                boton("Descargar copia", VERDE_OSCURO, lambda _: self.crear_respaldo(), ft.Icons.DOWNLOAD),
            ),
            (
                "Restaurar copia",
                "Vuelve a poner lo que hay en un archivo de copia. Reemplaza todo lo que tienes ahora en tu cuenta.",
                ft.Icons.RESTORE, CELESTE,
                boton_borde("Elegir archivo", lambda _: self.page.run_task(self.restaurar), ft.Icons.UPLOAD_FILE),
            ),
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
                            ft.Row([control]),
                        ],
                        spacing=12,
                    ),
                    color,
                )
            )

    def crear_respaldo(self):
        self._descargar(
            f"mi_finanzas_copia_{ahora().strftime('%Y%m%d_%H%M')}.json", crear_copia(self.datos, self.cierres)
        )

    async def restaurar(self):
        try:
            archivos = await ft.FilePicker().pick_files(
                dialog_title="Elige tu copia de seguridad",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
                with_data=True,
            )
        except Exception as ex:
            print(f"No se pudo abrir el archivo: {ex!r}")
            self._toast("No se pudo abrir el archivo.", ROJO_OSCURO)
            return
        if archivos:
            self.confirmar_restauracion(archivos[0].bytes or b"")

    def confirmar_restauracion(self, contenido):
        try:
            if len(contenido) > MAX_COPIA:
                raise ErrorCambio("Ese archivo es demasiado grande para ser una copia.")
            datos, cierres = leer_copia(contenido)
        except ErrorCambio as ex:
            self._toast(str(ex), ROJO_OSCURO)
            return

        def restaurar():
            try:
                self.cuentas.reemplazar_todo(self.usuario_id, datos, cierres)
            except ErrorCuenta as ex:
                self._toast(str(ex), ROJO_OSCURO)
                return
            self._avisar()
            self._toast("Copia restaurada.", VERDE_OSCURO)
            self.mostrar_pagina("inicio")

        # Siempre pregunta, aunque las confirmaciones estén apagadas.
        self._confirmar(
            "Restaurar copia",
            f"La copia tiene {len(datos['movimientos'])} movimientos y {len(cierres)} cierres.\n"
            f"Se reemplazará lo que tienes ahora ({len(self.datos['movimientos'])} movimientos). "
            "Si dudas, descarga antes una copia de lo actual.",
            restaurar,
            siempre=True,
        )

    # -------- USUARIO --------
    def page_usuario(self):
        self.content.controls.append(
            tarjeta(
                columna(
                    [
                        titulo_tarjeta(self.usuario, chip_icono(ft.Icons.PERSON, CELESTE, 46)),
                        texto("Solo tú ves los gastos de esta cuenta.", 13, SUAVE),
                        boton("Cambiar contraseña", AZUL, lambda _: self.cambiar_clave(), ft.Icons.KEY),
                        boton_borde("Cerrar sesión", lambda _: self._salir(), ft.Icons.LOGOUT, ROJO),
                    ],
                    spacing=14,
                )
            )
        )

    def cambiar_clave(self):
        e_actual = campo("Contraseña actual", clave=True)
        e_nueva = campo("Contraseña nueva", clave=True)
        e_repite = campo("Repite la contraseña nueva", clave=True)
        aviso = ft.Text(f"Mínimo {CLAVE_MIN} caracteres.", color=SUAVE, size=12)

        def guardar(dlg):
            try:
                if e_nueva.value != e_repite.value:
                    raise ErrorCuenta("Las contraseñas nuevas no coinciden.")
                self.cuentas.cambiar_clave(self.usuario, e_actual.value, e_nueva.value)
            except ErrorCuenta as ex:
                aviso.value, aviso.color = str(ex), ROJO
                self.page.update()
                return
            self._cerrar_dialogo(dlg)
            self._toast("Contraseña cambiada.", VERDE_OSCURO)

        self._formulario("Cambiar contraseña", [e_actual, e_nueva, e_repite, aviso], "Guardar", guardar)
