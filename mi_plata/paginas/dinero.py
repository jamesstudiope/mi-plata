"""Mi dinero: cuentas, metas, presupuestos, plantillas recurrentes y deudas."""
import flet as ft

from ..base import (
    NOMBRES_CATEGORIAS, TIPOS_CUENTA, ErrorCambio, agregar_movimiento, ahora, buscar_por_id,
    clave_mes_actual, cuenta_de, etiqueta_mes, leer_monto, resumen_de_mes, saldos_por_cuenta,
    siguiente_id,
)
from ..ui import (
    AMARILLO, AZUL, BORDE, CELESTE, MORADO, ROJO, ROJO_OSCURO, SUAVE, TEXTO, TURQUESA,
    VERDE, VERDE_OSCURO, barra, boton, boton_borde, boton_icono, campo, chip_icono, columna,
    icono_categoria, lista, tarjeta, texto, titulo_tarjeta, vacio,
)

ICONOS_CUENTA = {
    "Efectivo": (ft.Icons.PAYMENTS_OUTLINED, VERDE),
    "Banco": (ft.Icons.ACCOUNT_BALANCE_OUTLINED, CELESTE),
    "Yape / Plin": (ft.Icons.PHONE_ANDROID, MORADO),
    "Ahorros": (ft.Icons.SAVINGS_OUTLINED, "#FF8FB8"),
    "Otro": (ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, AMARILLO),
}


class PaginasDinero:
    # -------- CUENTAS --------
    def page_cuentas(self):
        saldos = saldos_por_cuenta(self.datos)
        total = sum(saldos.values())
        self.content.controls.append(
            tarjeta(
                columna(
                    [
                        texto("TOTAL EN MIS CUENTAS", 13, "#8CC4FF", True),
                        texto(self.formato_dinero(total), 30, TEXTO if total >= 0 else "#FF9DAE", True),
                        texto("Suma todos los meses, más el saldo inicial de cada cuenta.", 12, SUAVE),
                    ],
                    spacing=4,
                ),
                AZUL,
                intenso=True,
            )
        )
        self.content.controls.append(
            ft.Row([boton("Nueva cuenta", VERDE_OSCURO, lambda _: self.editar_cuenta(), ft.Icons.ADD)])
        )
        for c in self.datos["cuentas"]:
            icono, color = ICONOS_CUENTA.get(c.get("tipo"), ICONOS_CUENTA["Otro"])
            saldo = saldos[c["id"]]
            acciones = [
                boton_icono(ft.Icons.EDIT_OUTLINED, CELESTE, "Editar", lambda _, c=c: self.editar_cuenta(c))
            ]
            if len(self.datos["cuentas"]) > 1:
                acciones.append(
                    boton_icono(
                        ft.Icons.DELETE_OUTLINE, ROJO, "Eliminar", lambda _, c=c: self.eliminar_cuenta(c)
                    )
                )
            self.content.controls.append(
                tarjeta(
                    ft.Row(
                        [
                            chip_icono(icono, color, 46),
                            columna(
                                [
                                    texto(c["nombre"], 15, negrita=True),
                                    texto(c.get("tipo", "Otro"), 12, SUAVE),
                                    texto(self.formato_dinero(saldo), 17, VERDE if saldo >= 0 else ROJO, True),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            *acciones,
                        ],
                        spacing=12,
                    ),
                    color,
                )
            )

    def editar_cuenta(self, cuenta=None):
        cuenta = cuenta or {}
        e_nombre = campo("Nombre", cuenta.get("nombre", ""), hint_text="Ej.: BCP, Yape, billetera")
        dd_tipo = lista("Tipo", cuenta.get("tipo", "Banco"), TIPOS_CUENTA)
        e_saldo = campo(
            f"Saldo inicial ({self.moneda()})", str(cuenta.get("saldo_inicial", "0")), numero=True
        )
        ayuda = texto("Es lo que había antes de registrar movimientos en la app.", 12, SUAVE)

        def guardar(dlg):
            nombre = (e_nombre.value or "").strip()
            try:
                saldo = leer_monto((e_saldo.value or "").strip() or "0")
                if not nombre:
                    raise ValueError
            except ValueError:
                self._toast("Escribe un nombre y un saldo válido.", ROJO_OSCURO)
                return
            nuevos = {"nombre": nombre, "tipo": dd_tipo.value or "Otro", "saldo_inicial": saldo}

            def cambiar(datos):
                if cuenta:
                    buscar_por_id(datos["cuentas"], cuenta["id"], "Esa cuenta").update(nuevos)
                else:
                    datos["cuentas"].append({"id": siguiente_id(datos["cuentas"]), **nuevos})

            self._cerrar_dialogo(dlg)
            if self._modificar(cambiar):
                self.mostrar_pagina("cuentas")

        self._formulario(
            "Editar cuenta" if cuenta else "Nueva cuenta", [e_nombre, dd_tipo, e_saldo, ayuda], "Guardar", guardar
        )

    def eliminar_cuenta(self, cuenta):
        def borrar():
            def quitar(datos):
                if len(datos["cuentas"]) <= 1:
                    raise ErrorCambio("Debe quedar al menos una cuenta.")
                usos = sum(cuenta_de(datos, m) == cuenta["id"] for m in datos["movimientos"])
                if usos:
                    raise ErrorCambio(
                        f"No se eliminó: tiene {usos} movimientos. Pásalos antes a otra cuenta."
                    )
                datos["cuentas"] = [c for c in datos["cuentas"] if c["id"] != cuenta["id"]]

            if self._modificar(quitar):
                self.mostrar_pagina("cuentas")

        self._confirmar("Eliminar cuenta", f"¿Eliminar la cuenta {cuenta['nombre']}?", borrar)

    # -------- METAS --------
    def _meta_activa(self):
        for m in self.datos["metas"]:
            if m.get("id") == self.datos.get("meta_activa_id"):
                return m
        return self.datos["metas"][0]

    def page_metas(self):
        self.content.controls.append(
            ft.Row(
                [
                    boton("Nueva meta", VERDE_OSCURO, lambda _: self.editar_meta(), ft.Icons.ADD),
                    texto(
                        "Los aportes se descuentan de tu saldo"
                        if self.datos["ajustes"]["descontar_meta_del_saldo"]
                        else "Los aportes no tocan tu saldo",
                        12,
                        SUAVE,
                    ),
                ],
                wrap=True,
                spacing=12,
            )
        )
        for meta in self.datos["metas"]:
            objetivo = max(1.0, float(meta.get("objetivo", 400.0)))
            ahorrado = float(meta.get("ahorrado", 0.0))
            pct = min(100.0, ahorrado / objetivo * 100.0)
            color = VERDE if ahorrado >= objetivo else AMARILLO
            activa = meta.get("id") == self.datos.get("meta_activa_id")
            acciones = [
                boton("Aportar", VERDE_OSCURO, lambda _, m=meta: self.aportar_a_meta(m), ft.Icons.ADD)
            ]
            if not activa:
                acciones.append(
                    boton_borde(
                        "Mostrar en Inicio", lambda _, mid=meta["id"]: self.activar_meta(mid), ft.Icons.STAR_OUTLINE
                    )
                )
            acciones.append(
                boton_icono(ft.Icons.EDIT_OUTLINED, CELESTE, "Editar", lambda _, m=meta: self.editar_meta(m))
            )
            if len(self.datos["metas"]) > 1:
                acciones.append(
                    boton_icono(
                        ft.Icons.DELETE_OUTLINE, ROJO, "Eliminar",
                        lambda _, mid=meta["id"]: self.eliminar_meta(mid),
                    )
                )
            controles = [
                titulo_tarjeta(meta.get("nombre", "Meta"), "iconos/meta.png", texto(f"{pct:.0f}%", 20, color, True)),
                barra(pct, color, 13),
                texto(f"{self.formato_dinero(ahorrado)} / {self.formato_dinero(objetivo)}", 14, color, True),
                ft.Row(acciones, wrap=True, spacing=8),
            ]
            if activa:
                controles.insert(1, texto("⭐ Se muestra en Inicio", 12, CELESTE))
            self.content.controls.append(tarjeta(columna(controles), CELESTE if activa else BORDE))

    def editar_meta(self, meta=None):
        meta = meta or {}
        e_nom = campo("Nombre de la meta", meta.get("nombre", ""), hint_text="Ej.: comprar mi carro")
        e_obj = campo(f"Monto objetivo ({self.moneda()})", str(meta.get("objetivo", "")), numero=True)

        def guardar(dlg):
            nom = (e_nom.value or "").strip()
            try:
                obj = leer_monto(e_obj.value)
                if not nom or obj <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Escribe un nombre y un monto mayor a 0.", ROJO_OSCURO)
                return

            def cambiar(datos):
                if meta:
                    buscar_por_id(datos["metas"], meta["id"], "Esa meta").update(nombre=nom, objetivo=obj)
                else:
                    nuevo = siguiente_id(datos["metas"])
                    datos["metas"].append({"id": nuevo, "nombre": nom, "objetivo": obj, "ahorrado": 0.0})
                    datos["meta_activa_id"] = nuevo

            self._cerrar_dialogo(dlg)
            if self._modificar(cambiar):
                self.mostrar_pagina("metas")

        self._formulario("Editar meta" if meta else "Nueva meta", [e_nom, e_obj], "Guardar", guardar)

    def activar_meta(self, meta_id):
        def activar(datos):
            buscar_por_id(datos["metas"], meta_id, "Esa meta")
            datos["meta_activa_id"] = meta_id

        if self._modificar(activar):
            self.mostrar_pagina("metas")

    def aportar_a_meta(self, meta=None):
        meta = meta or self._meta_activa()
        descuenta = self.datos["ajustes"]["descontar_meta_del_saldo"]
        e_monto = campo(f"¿Cuánto deseas aportar? ({self.moneda()})", numero=True)
        dd_cuenta = self.lista_cuentas()
        dd_cuenta.visible = dd_cuenta.visible and descuenta

        def guardar(dlg):
            try:
                monto = leer_monto(e_monto.value)
                if monto <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Monto inválido.", ROJO_OSCURO)
                return
            # Si está viendo otro mes, el aporte se registra en ese mes.
            dia = self.dia_para_registrar()
            alcanzada = []

            def aportar(datos):
                actual = buscar_por_id(datos["metas"], meta["id"], "Esa meta")
                antes = float(actual.get("ahorrado", 0.0))
                actual["ahorrado"] = round(antes + monto, 2)
                if antes < float(actual.get("objetivo", 400.0)) <= actual["ahorrado"]:
                    alcanzada.append(True)
                if datos["ajustes"]["descontar_meta_del_saldo"]:
                    agregar_movimiento(
                        datos, "Gasto", "Otros", f"Aporte meta: {actual.get('nombre', 'Meta')}",
                        monto, dia, int(dd_cuenta.value),
                    )

            self._cerrar_dialogo(dlg)
            if not self._modificar(aportar):
                return
            self._toast(
                f"🎉 ¡Meta alcanzada: {meta.get('nombre')}!" if alcanzada else "Aporte guardado.", VERDE_OSCURO
            )
            self.mostrar_pagina(self.pagina_actual)

        self._formulario(f"Aportar a {meta.get('nombre', 'Meta')}", [e_monto, dd_cuenta], "Aportar", guardar)

    def eliminar_meta(self, meta_id):
        def borrar():
            def quitar(datos):
                quedan = [m for m in datos["metas"] if m.get("id") != meta_id]
                if not quedan:
                    raise ErrorCambio("Debe quedar al menos una meta.")
                datos["metas"] = quedan
                if datos["meta_activa_id"] == meta_id:
                    datos["meta_activa_id"] = quedan[0]["id"]

            if self._modificar(quitar):
                self.mostrar_pagina("metas")

        self._confirmar("Eliminar meta", "¿Eliminar esta meta?", borrar)

    # -------- PRESUPUESTOS --------
    def page_presupuestos(self):
        por_cat = resumen_de_mes(self.datos, self.mes_seleccionado)[3]
        al_abrir = dict(self.datos["presupuestos"])
        entradas = {}
        filas = [
            texto(f"Tope de gasto por mes. Uso de {etiqueta_mes(self.mes_seleccionado)}. Pon 0 para no poner tope.", 13, SUAVE)
        ]
        for nombre in NOMBRES_CATEGORIAS:
            tope, gastado = float(al_abrir[nombre]), por_cat.get(nombre, 0.0)
            uso = gastado / tope * 100 if tope else 0
            color = ROJO if uso > 100 else AMARILLO if uso >= 80 else VERDE
            entradas[nombre] = campo("Tope", f"{tope:g}" if tope < 1e6 else str(tope), numero=True, width=130, dense=True)
            filas.append(
                ft.Row(
                    [
                        icono_categoria(nombre, 34),
                        columna(
                            [
                                texto(nombre, 14, negrita=True),
                                barra(uso, color),
                                texto(
                                    f"{self.formato_dinero(gastado)} · {uso:.0f}%" if tope
                                    else f"{self.formato_dinero(gastado)} · sin tope",
                                    12,
                                    color if tope else SUAVE,
                                ),
                            ],
                            spacing=4,
                            expand=True,
                        ),
                        entradas[nombre],
                    ],
                    spacing=12,
                )
            )

        def guardar(_):
            nuevos = {}
            for nombre, entrada in entradas.items():
                try:
                    nuevos[nombre] = leer_monto((entrada.value or "").strip() or "0")
                except ValueError:
                    self._toast(f"Revisa el presupuesto de {nombre}.", ROJO_OSCURO)
                    return

            def cambiar(datos):
                # Solo lo que se tocó, para no deshacer lo hecho en otro dispositivo.
                for nombre, valor in nuevos.items():
                    if valor != al_abrir[nombre]:
                        datos["presupuestos"][nombre] = valor

            if self._modificar(cambiar):
                self._toast("Presupuestos guardados.", VERDE_OSCURO)
                self.mostrar_pagina("presupuestos")

        filas.append(boton("Guardar presupuestos", VERDE_OSCURO, guardar, ft.Icons.CHECK))
        self.content.controls.append(tarjeta(columna(filas, spacing=14)))

    # -------- RECURRENTES --------
    def page_recurrentes(self):
        self.content.controls += [
            texto("Guarda lo que se repite cada mes (alquiler, sueldo…) y regístralo con un toque.", 13, SUAVE),
            ft.Row([boton("Nueva plantilla", VERDE_OSCURO, lambda _: self.crear_recurrente(), ft.Icons.ADD)]),
        ]
        if not self.datos["recurrentes"]:
            self.content.controls.append(vacio("Aún no tienes plantillas recurrentes.", ft.Icons.REPEAT))
        for r in self.datos["recurrentes"]:
            color = VERDE if r["tipo"] == "Ingreso" else ROJO
            self.content.controls.append(
                tarjeta(
                    columna(
                        [
                            titulo_tarjeta(
                                r["concepto"],
                                icono_categoria(r.get("categoria", "Otros"), 32),
                                texto(self.formato_dinero(r["monto"]), 15, color, True),
                            ),
                            texto(f"{r['tipo']} · {r.get('categoria', 'Otros')}", 12, SUAVE),
                            ft.Row(
                                [
                                    boton(
                                        "Registrar en el mes", AZUL,
                                        lambda _, rec=r: self._aplicar_recurrente(rec), ft.Icons.BOLT,
                                    ),
                                    boton_icono(
                                        ft.Icons.DELETE_OUTLINE, ROJO, "Eliminar",
                                        lambda _, rid=r["id"]: self._borrar_recurrente(rid),
                                    ),
                                ]
                            ),
                        ]
                    )
                )
            )

    def crear_recurrente(self):
        dd_tipo = lista("Tipo", "Gasto", ["Gasto", "Ingreso"])
        dd_cat = lista("Categoría", "Alquiler", NOMBRES_CATEGORIAS)
        e_conc = campo("Concepto", hint_text="Ej.: alquiler del cuarto")
        e_monto = campo(f"Monto ({self.moneda()})", numero=True)
        dd_cuenta = self.lista_cuentas()

        def guardar(dlg):
            conc = (e_conc.value or "").strip()
            try:
                monto = leer_monto(e_monto.value)
                if not conc or monto <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Ingresa concepto y monto mayor a 0.", ROJO_OSCURO)
                return
            self._cerrar_dialogo(dlg)
            if self._modificar(
                lambda datos: datos["recurrentes"].append(
                    {
                        "id": siguiente_id(datos["recurrentes"]),
                        "tipo": dd_tipo.value or "Gasto",
                        "categoria": dd_cat.value or "Otros",
                        "concepto": conc,
                        "monto": monto,
                        "cuenta_id": int(dd_cuenta.value),
                    }
                )
            ):
                self._toast("Plantilla guardada.", VERDE_OSCURO)
                self.mostrar_pagina("recurrentes")

        self._formulario("Nueva plantilla", [dd_tipo, dd_cat, e_conc, e_monto, dd_cuenta], "Guardar", guardar)

    def _aplicar_recurrente(self, rec):
        dia = self.dia_para_registrar()
        if not self._modificar(
            lambda datos: agregar_movimiento(
                datos, rec["tipo"], rec.get("categoria", "Otros"), rec["concepto"], float(rec["monto"]),
                dia, rec.get("cuenta_id"),
            )
        ):
            return
        self._toast(f"'{rec['concepto']}' registrado en {etiqueta_mes(self.mes_seleccionado)}.", VERDE_OSCURO)
        self.mostrar_pagina("inicio")

    def _borrar_recurrente(self, rid):
        def borrar():
            def quitar(datos):
                datos["recurrentes"] = [r for r in datos["recurrentes"] if r.get("id") != rid]

            if self._modificar(quitar):
                self._toast("Plantilla eliminada.", ROJO_OSCURO)
                self.mostrar_pagina("recurrentes")

        self._confirmar("Eliminar plantilla", "¿Eliminar esta plantilla? Los movimientos ya registrados se quedan.", borrar)

    def dia_para_registrar(self):
        """Hoy, o el día 1 del mes que se está viendo si es otro mes."""
        hoy = ahora()
        if self.mes_seleccionado == clave_mes_actual():
            return hoy
        anio, mes = map(int, self.mes_seleccionado.split("-"))
        return hoy.replace(year=anio, month=mes, day=1)

    # -------- DEUDAS --------
    def page_deudas(self):
        deudas = self.datos["deudas"]
        totales = []
        for tipo, rotulo, color in (("Por cobrar", "ME DEBEN", TURQUESA), ("Por pagar", "DEBO", MORADO)):
            total = sum(float(d.get("pendiente", 0.0)) for d in deudas if d.get("tipo") == tipo)
            totales.append(
                tarjeta(
                    columna([texto(rotulo, 12, SUAVE, True), texto(self.formato_dinero(total), 18, TEXTO, True)], 2),
                    color, intenso=True, expand=1,
                )
            )
        self.content.controls += [
            ft.Row(totales, spacing=10),
            ft.Row([boton("Registrar deuda", VERDE_OSCURO, lambda _: self.crear_deuda(), ft.Icons.ADD)]),
        ]
        if not deudas:
            self.content.controls.append(vacio("No tienes deudas ni préstamos registrados.", ft.Icons.HANDSHAKE_OUTLINED))
        for d in deudas:
            pend, total = float(d.get("pendiente", 0.0)), float(d.get("total", 0.0))
            cobrar = d.get("tipo") == "Por cobrar"
            color = TURQUESA if cobrar else MORADO
            pagado = (total - pend) / total * 100 if total else 100
            acciones = [
                boton_icono(
                    ft.Icons.DELETE_OUTLINE, ROJO, "Eliminar", lambda _, did=d["id"]: self._borrar_deuda(did)
                )
            ]
            if pend > 0:
                acciones.insert(
                    0, boton("Abonar", VERDE_OSCURO, lambda _, deuda=d: self._abonar_deuda(deuda), ft.Icons.PAYMENTS)
                )
            self.content.controls.append(
                tarjeta(
                    columna(
                        [
                            titulo_tarjeta(
                                d["persona"],
                                chip_icono(ft.Icons.CALL_RECEIVED if cobrar else ft.Icons.CALL_MADE, color, 38),
                                texto("Me debe" if cobrar else "Le debo", 12, color, True),
                            ),
                            barra(pagado, VERDE),
                            texto(
                                "✅ Saldado" if pend <= 0
                                else f"Pendiente: {self.formato_dinero(pend)} de {self.formato_dinero(total)}",
                                14, VERDE if pend <= 0 else TEXTO, True,
                            ),
                            ft.Row(acciones),
                        ]
                    ),
                    color,
                )
            )

    def crear_deuda(self):
        dd_tipo = lista("Tipo", "Por cobrar", [("Por cobrar", "Me deben (por cobrar)"), ("Por pagar", "Debo (por pagar)")])
        e_persona = campo("Persona o cliente")
        e_monto = campo(f"Monto ({self.moneda()})", numero=True)

        def guardar(dlg):
            persona = (e_persona.value or "").strip()
            try:
                monto = leer_monto(e_monto.value)
                if not persona or monto <= 0:
                    raise ValueError
            except ValueError:
                self._toast("Ingresa persona y monto válido.", ROJO_OSCURO)
                return
            self._cerrar_dialogo(dlg)
            if self._modificar(
                lambda datos: datos["deudas"].append(
                    {
                        "id": siguiente_id(datos["deudas"]),
                        "tipo": dd_tipo.value or "Por cobrar",
                        "persona": persona,
                        "total": monto,
                        "pendiente": monto,
                    }
                )
            ):
                self.mostrar_pagina("deudas")

        self._formulario("Registrar deuda", [dd_tipo, e_persona, e_monto], "Registrar", guardar)

    def _abonar_deuda(self, deuda):
        pend = float(deuda.get("pendiente", 0.0))
        e_abono = campo(f"Abono (máximo {self.formato_dinero(pend)})", numero=True)

        def guardar(dlg):
            try:
                abono = leer_monto(e_abono.value)
                if abono <= 0 or abono > pend:
                    raise ValueError
            except ValueError:
                self._toast("Monto de abono inválido.", ROJO_OSCURO)
                return

            def abonar(datos):
                actual = buscar_por_id(datos["deudas"], deuda["id"], "Esa deuda")
                queda = float(actual.get("pendiente", 0.0))
                if abono > queda:
                    raise ErrorCambio(f"No se guardó: ahora solo quedan {self.formato_dinero(queda)} pendientes.")
                actual["pendiente"] = round(queda - abono, 2)

            self._cerrar_dialogo(dlg)
            if self._modificar(abonar):
                self.mostrar_pagina("deudas")

        self._formulario("Abonar deuda", [e_abono], "Guardar", guardar)

    def _borrar_deuda(self, did):
        def borrar():
            def quitar(datos):
                datos["deudas"] = [d for d in datos["deudas"] if d.get("id") != did]

            if self._modificar(quitar):
                self.mostrar_pagina("deudas")

        self._confirmar("Eliminar deuda", "¿Eliminar esta deuda?", borrar)
