"""Reporte mensual en PDF."""
import os

from fpdf import FPDF

from .base import (
    APP, CATEGORIAS, ahora, cuenta_de, etiqueta_mes, resumen_de_mes, saldos_por_cuenta,
)

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
AZUL, GRIS, VERDE, ROJO = (10, 28, 84), (100, 116, 139), (5, 150, 105), (220, 38, 38)


def _texto(valor):
    """Quita emojis y símbolos que la letra del PDF no puede dibujar."""
    return "".join(c for c in str(valor) if 32 <= ord(c) < 0x2BFF).strip()


class _Pdf(FPDF):
    def footer(self):
        self.set_y(-12)
        self.set_font("Roboto", size=8)
        self.set_text_color(*GRIS)
        self.cell(0, 6, f"{APP} · {ahora().strftime('%d/%m/%Y %H:%M')} · Página {self.page_no()}/{{nb}}", align="C")

    def titulo(self, texto):
        if self.get_y() > 250:
            self.add_page()
        self.ln(5)
        self.set_font("Roboto", "B", 13)
        self.set_text_color(*AZUL)
        self.cell(0, 8, texto, new_x="LMARGIN", new_y="NEXT")

    def recortado(self, ancho, texto, **kw):
        """Celda de una línea: acorta el texto si no cabe."""
        texto = _texto(texto)
        while texto and self.get_string_width(texto) > ancho - 2:
            texto = texto[:-2].rstrip() + "…" if len(texto) > 2 else ""
        self.cell(ancho, 7, texto, **kw)


def pdf_del_mes(datos, clave, usuario, dinero):
    ingresos, gastos, ahorro, por_cat, movs = resumen_de_mes(datos, clave)
    pdf = _Pdf()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_font("Roboto", "", os.path.join(ASSETS, "fuentes", "Roboto_400Regular.ttf"))
    pdf.add_font("Roboto", "B", os.path.join(ASSETS, "fuentes", "Roboto_700Bold.ttf"))
    pdf.set_title(f"{APP} - {etiqueta_mes(clave)}")
    pdf.add_page()

    pdf.set_fill_color(*AZUL)
    pdf.rect(0, 0, 210, 34, "F")
    pdf.image(os.path.join(ASSETS, "logo.png"), x=10, y=6, h=20)
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(110, 8)
    pdf.set_font("Roboto", "B", 14)
    pdf.cell(90, 8, etiqueta_mes(clave), align="R")
    pdf.set_xy(110, 17)
    pdf.set_font("Roboto", size=10)
    pdf.cell(90, 6, f"Reporte de {_texto(usuario)}", align="R")

    pdf.set_y(40)
    for i, (rotulo, valor, color) in enumerate(
        (("Ingresos", ingresos, VERDE), ("Gastos", gastos, ROJO), ("Ahorro del mes", ahorro, AZUL))
    ):
        x = 10 + i * 64
        pdf.set_fill_color(241, 245, 249)
        pdf.rect(x, 40, 62, 20, "F", round_corners=True, corner_radius=3)
        pdf.set_xy(x, 42)
        pdf.set_font("Roboto", size=9)
        pdf.set_text_color(*GRIS)
        pdf.cell(62, 6, rotulo, align="C")
        pdf.set_xy(x, 49)
        pdf.set_font("Roboto", "B", 13)
        pdf.set_text_color(*color)
        pdf.cell(62, 8, dinero(valor), align="C")
    pdf.set_xy(10, 62)

    pdf.titulo("Gastos por categoría")
    if not gastos:
        pdf.set_font("Roboto", size=10)
        pdf.set_text_color(*GRIS)
        pdf.cell(0, 7, "Sin gastos en este mes.", new_x="LMARGIN", new_y="NEXT")
    for nombre, _, color, _ in sorted(CATEGORIAS, key=lambda c: -por_cat.get(c[0], 0)):
        monto = por_cat.get(nombre, 0)
        if not monto:
            continue
        y = pdf.get_y()
        pdf.set_font("Roboto", size=10)
        pdf.set_text_color(30, 41, 59)
        pdf.cell(32, 7, nombre)
        pdf.set_fill_color(226, 232, 240)
        pdf.rect(44, y + 2, 92, 3.4, "F")
        pdf.set_fill_color(*(int(color[i:i + 2], 16) for i in (1, 3, 5)))
        pdf.rect(44, y + 2, max(0.5, 92 * monto / gastos), 3.4, "F")
        pdf.set_x(138)
        pdf.cell(62, 7, f"{monto / gastos * 100:.1f}%   {dinero(monto)}", align="R", new_x="LMARGIN", new_y="NEXT")

    pdf.titulo("Mis cuentas (saldo de hoy)")
    saldos = saldos_por_cuenta(datos)
    pdf.set_font("Roboto", size=10)
    pdf.set_text_color(30, 41, 59)
    for c in datos["cuentas"]:
        pdf.recortado(120, f"{c['nombre']} ({c['tipo']})", border="B")
        pdf.cell(70, 7, dinero(saldos[c["id"]]), align="R", border="B", new_x="LMARGIN", new_y="NEXT")

    pdf.titulo(f"Movimientos ({len(movs)})")
    nombres = {c["id"]: c["nombre"] for c in datos["cuentas"]}
    anchos = (22, 74, 28, 30, 36)

    def cabecera():
        pdf.set_font("Roboto", "B", 9)
        pdf.set_fill_color(*AZUL)
        pdf.set_text_color(255, 255, 255)
        for ancho, rotulo in zip(anchos, ("Fecha", "Concepto", "Categoría", "Cuenta", "Monto")):
            pdf.cell(ancho, 7, rotulo, fill=True, align="R" if rotulo == "Monto" else "L")
        pdf.ln(7)

    cabecera()
    for m in movs:
        if pdf.get_y() > 272:
            pdf.add_page()
            cabecera()
        es_ingreso = m["tipo"] == "Ingreso"
        pdf.set_font("Roboto", size=9)
        pdf.set_text_color(30, 41, 59)
        pdf.recortado(anchos[0], str(m.get("fecha", ""))[:10], border="B")
        pdf.recortado(anchos[1], m["concepto"], border="B")
        pdf.recortado(anchos[2], m.get("categoria", "Otros"), border="B")
        pdf.recortado(anchos[3], nombres[cuenta_de(datos, m)], border="B")
        pdf.set_text_color(*(VERDE if es_ingreso else ROJO))
        pdf.cell(anchos[4], 7, f"{'+' if es_ingreso else '-'} {dinero(m['monto'])}", border="B", align="R")
        pdf.ln(7)
    return bytes(pdf.output())
