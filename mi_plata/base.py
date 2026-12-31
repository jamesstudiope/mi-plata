"""Reglas de la app que no dependen de la pantalla: categorías, montos, fechas y datos."""
import json
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

APP = "Mi Finanzas"

# El servidor de internet trabaja en hora UTC: sin esto, desde las 7 p. m. en
# Perú los gastos quedarían con la fecha del día siguiente.
ZONA = ZoneInfo(os.environ.get("MI_PLATA_ZONA") or "America/Lima")

# nombre, emoji, color, imagen
CATEGORIAS = [
    ("Comida", "🍔", "#FFB020", "iconos/comida.png"),
    ("Transporte", "🚌", "#2F8CFF", "iconos/transporte.png"),
    ("Ropa", "👕", "#A855F7", "iconos/ropa.png"),
    ("Diversión", "🎮", "#10E08C", "iconos/diversion.png"),
    ("Alquiler", "🏠", "#FF4560", "iconos/alquiler.png"),
    ("Otros", "📦", "#19C8F5", "iconos/otros.png"),
]
NOMBRES_CATEGORIAS = [c[0] for c in CATEGORIAS]
COLOR_MAP = {c[0]: c[2] for c in CATEGORIAS}
ICONO_MAP = {c[0]: c[3] for c in CATEGORIAS}

TIPOS_CUENTA = ["Efectivo", "Banco", "Yape / Plin", "Ahorros", "Otro"]
MONEDAS = ["S/", "$", "€", "MX$"]

MESES_ES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]


class ErrorCambio(Exception):
    """El cambio no se puede hacer; el texto se muestra al usuario."""


# -------- TEXTO Y MONTOS --------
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


def monto_corto(valor):
    """1500 -> 1.5k, para que quepa en el calendario."""
    valor = float(valor)
    for limite, letra in ((1_000_000, "M"), (1_000, "k")):
        if valor >= limite:
            return f"{valor / limite:.1f}".rstrip("0").rstrip(".") + letra
    return f"{valor:.0f}"


# -------- FECHAS --------
def ahora():
    return datetime.now(ZONA).replace(tzinfo=None)


def clave_mes(fecha):
    return f"{fecha.year}-{fecha.month:02d}"


def clave_mes_actual():
    return clave_mes(ahora())


def mover_mes(clave, pasos):
    try:
        anio, mes = map(int, clave.split("-"))
        total = anio * 12 + (mes - 1) + pasos
        return f"{total // 12}-{total % 12 + 1:02d}"
    except ValueError:
        return clave


def mes_anterior(clave):
    return mover_mes(clave, -1)


def etiqueta_mes(clave):
    try:
        anio, mes = clave.split("-")
        return f"{MESES_ES[int(mes) - 1]} de {anio}"
    except (ValueError, IndexError):
        return clave


def etiqueta_corta(clave):
    try:
        anio, mes = clave.split("-")
        return f"{MESES_ES[int(mes) - 1][:3]} {anio}"
    except (ValueError, IndexError):
        return clave


def leer_fecha(texto):
    """'31/12/2026' o '31/12/2026 - 18:30' -> datetime. ValueError si no es válida."""
    return datetime.strptime(str(texto or "").strip()[:10].strip(), "%d/%m/%Y")


def fecha_con_hora(dia):
    return f"{dia.strftime('%d/%m/%Y')} - {ahora().strftime('%H:%M')}"


def orden_movimiento(mov):
    """Clave para ordenar del más antiguo al más nuevo."""
    texto = str(mov.get("fecha", ""))
    try:
        cuando = datetime.strptime(texto, "%d/%m/%Y - %H:%M")
    except ValueError:
        try:
            cuando = leer_fecha(texto)
        except ValueError:
            cuando = datetime.min
    # "mes" manda: los registros antiguos podían guardarse en un mes distinto al de su fecha.
    return (str(mov.get("mes", "")), cuando, mov.get("id", 0))


def dia_del_mes(mov, clave):
    """Día del calendario donde va el movimiento, o None si su fecha es de otro mes."""
    try:
        fecha = leer_fecha(mov.get("fecha"))
    except ValueError:
        return None
    return fecha.day if clave_mes(fecha) == clave else None


# -------- DATOS DE UNA CUENTA --------
def buscar_por_id(lista, id_, que):
    for item in lista:
        if item.get("id") == id_:
            return item
    raise ErrorCambio(f"{que} ya no existe: se borró en otro dispositivo.")


def siguiente_id(lista):
    return max([x.get("id", 0) for x in lista] + [0]) + 1


def agregar_movimiento(datos, tipo, categoria, concepto, monto, dia, cuenta_id=None):
    usados = {m.get("id") for m in datos["movimientos"]}
    nuevo_id = int(datetime.now().timestamp() * 1000)
    while nuevo_id in usados:
        nuevo_id += 1
    datos["movimientos"].append(
        {
            "id": nuevo_id,
            "tipo": tipo,
            "categoria": categoria,
            "concepto": concepto,
            "monto": round(monto, 2),
            "fecha": fecha_con_hora(dia),
            "mes": clave_mes(dia),
            "cuenta_id": cuenta_id,
        }
    )


def cuenta_de(datos, mov):
    """Id de la cuenta del movimiento. Los antiguos, sin cuenta, van a la primera."""
    ids = [c["id"] for c in datos["cuentas"]]
    return mov.get("cuenta_id") if mov.get("cuenta_id") in ids else ids[0]


def saldos_por_cuenta(datos):
    saldos = {c["id"]: float(c.get("saldo_inicial", 0.0)) for c in datos["cuentas"]}
    for m in datos["movimientos"]:
        signo = 1 if m["tipo"] == "Ingreso" else -1
        saldos[cuenta_de(datos, m)] += signo * float(m["monto"])
    return {k: round(v, 2) for k, v in saldos.items()}


def resumen_de_mes(datos, clave):
    movs = sorted(
        (m for m in datos["movimientos"] if m.get("mes") == clave), key=orden_movimiento
    )
    ingresos = sum(float(m["monto"]) for m in movs if m["tipo"] == "Ingreso")
    por_cat = {}
    for m in movs:
        if m["tipo"] == "Gasto":
            cat = m.get("categoria", "Otros")
            por_cat[cat] = por_cat.get(cat, 0.0) + float(m["monto"])
    gastos = sum(por_cat.values())
    return ingresos, gastos, ingresos - gastos, por_cat, movs


def consejo_del_mes(datos, clave, dinero):
    """(texto, tono) según lo que pasó en el mes. Lo entre ** va resaltado."""
    ingresos, gastos, ahorro, por_cat, _ = resumen_de_mes(datos, clave)
    mayor = max(por_cat, key=por_cat.get) if por_cat else None
    topes = {c: float(datos["presupuestos"].get(c) or 0.0) for c in por_cat}
    usos = {c: por_cat[c] / t for c, t in topes.items() if t > 0}
    peor = max(usos, key=usos.get) if usos else None

    if not ingresos and not gastos:
        return "Registra tu primer ingreso o gasto del mes y aquí verás **cómo vas**.", "info"
    if peor and usos[peor] > 1:
        exceso = dinero(por_cat[peor] - topes[peor])
        return f"Te pasaste **{exceso}** del presupuesto de {peor}. Frena ese gasto este mes.", "alerta"
    if not ingresos:
        return f"Llevas **{dinero(gastos)}** en gastos. Registra tus ingresos para ver cuánto ahorras.", "info"
    if ahorro < 0:
        return f"Gastaste **{dinero(-ahorro)}** más de lo que ganaste. Lo que más pesa es {mayor}.", "alerta"
    if peor and usos[peor] >= 0.8:
        return f"Ya usaste el **{usos[peor] * 100:.0f}%** del presupuesto de {peor}. Ve con cuidado.", "alerta"
    pct = ahorro / ingresos * 100
    if pct >= 20:
        return f"¡Muy bien! Has ahorrado el **{pct:.0f}%** de tus ingresos este mes. Sigue así.", "bien"
    return f"Has ahorrado el **{pct:.0f}%** de tus ingresos. Intenta llegar al 20% gastando menos en {mayor}.", "info"


def datos_por_defecto():
    return {
        "movimientos": [],
        "cuentas": [{"id": 1, "nombre": "Efectivo", "tipo": "Efectivo", "saldo_inicial": 0.0}],
        "metas": [{"id": 1, "nombre": "Mi primera meta", "objetivo": 1000.0, "ahorrado": 0.0}],
        "meta_activa_id": 1,
        "presupuestos": {nombre: 0.0 for nombre in NOMBRES_CATEGORIAS},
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

    for clave in ("movimientos", "recurrentes", "deudas"):
        if isinstance(data.get(clave), list):
            base[clave] = data[clave]
    for clave in ("cuentas", "metas"):
        if isinstance(data.get(clave), list) and data[clave]:
            base[clave] = data[clave]
    if not data.get("metas") and isinstance(data.get("meta"), dict):
        m = data["meta"]  # Formato de las primeras versiones.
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
    base["meta_activa_id"] = activa if activa in ids else ids[0]

    if isinstance(data.get("presupuestos"), dict):
        for nombre in NOMBRES_CATEGORIAS:
            try:
                base["presupuestos"][nombre] = max(0.0, float(data["presupuestos"].get(nombre) or 0.0))
            except (TypeError, ValueError):
                pass

    aj = data.get("ajustes")
    if isinstance(aj, dict):
        base["ajustes"]["moneda"] = str(aj.get("moneda") or "S/").strip()
        for clave in ("sonidos", "confirmaciones", "descontar_meta_del_saldo"):
            base["ajustes"][clave] = bool(aj.get(clave, True))
    return base


# -------- COPIA DE SEGURIDAD --------
def crear_copia(datos, cierres):
    copia = {"app": APP, "version": 2, "datos": datos, "cierres": cierres}
    return json.dumps(copia, ensure_ascii=False, indent=2).encode("utf-8")


def leer_copia(contenido):
    """Valida un archivo de copia y devuelve (datos, cierres).

    Acepta también los respaldos antiguos. Revisa cada registro, porque uno
    dañado dejaría la cuenta sin poder abrirse. ErrorCambio si no sirve.
    """
    no_sirve = ErrorCambio("Ese archivo no es una copia de seguridad válida. No se cambió nada.")
    try:
        crudo = json.loads(contenido.decode("utf-8-sig"))
        cierres = []
        if "datos" in crudo:
            crudo, cierres = crudo["datos"], crudo.get("cierres") or []
        if not isinstance(crudo["movimientos"], list):
            raise no_sirve

        def numero(valor, minimo=0.0):
            valor = float(valor)
            if not minimo <= valor < 1e15:  # También descarta nan e infinito.
                raise ValueError(valor)
            return round(valor, 2)

        def tipo(valor):
            if valor not in ("Ingreso", "Gasto"):
                raise ValueError(valor)
            return valor

        def lista(clave, convertir):
            items = [convertir(x) for x in crudo.get(clave) or []]
            if len({x["id"] for x in items}) != len(items):
                raise ValueError(f"ids repetidos en {clave}")
            return items

        def categoria(x):
            return x.get("categoria") if x.get("categoria") in NOMBRES_CATEGORIAS else "Otros"

        def movimiento(x):
            if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", x["mes"]):
                raise ValueError(x["mes"])
            return {
                "id": int(x["id"]), "tipo": tipo(x["tipo"]), "categoria": categoria(x),
                "concepto": str(x["concepto"]), "monto": numero(x["monto"]),
                "fecha": str(x.get("fecha", "")), "mes": x["mes"], "cuenta_id": x.get("cuenta_id"),
            }

        datos = normalizar_datos(
            {
                **crudo,
                "movimientos": lista("movimientos", movimiento),
                "cuentas": lista("cuentas", lambda x: {
                    "id": int(x["id"]), "nombre": str(x["nombre"]),
                    "tipo": x.get("tipo") if x.get("tipo") in TIPOS_CUENTA else "Otro",
                    "saldo_inicial": numero(x.get("saldo_inicial", 0)),
                }),
                "metas": lista("metas", lambda x: {
                    "id": int(x["id"]), "nombre": str(x["nombre"]),
                    "objetivo": numero(x["objetivo"]), "ahorrado": numero(x.get("ahorrado", 0)),
                }),
                "recurrentes": lista("recurrentes", lambda x: {
                    "id": int(x["id"]), "tipo": tipo(x["tipo"]), "categoria": categoria(x),
                    "concepto": str(x["concepto"]), "monto": numero(x["monto"]),
                    "cuenta_id": x.get("cuenta_id"),
                }),
                "deudas": lista("deudas", lambda x: {
                    "id": int(x["id"]),
                    "tipo": "Por pagar" if x.get("tipo") == "Por pagar" else "Por cobrar",
                    "persona": str(x["persona"]), "total": numero(x["total"]),
                    "pendiente": numero(x["pendiente"]),
                }),
            }
        )
        if datos["ajustes"]["moneda"] not in MONEDAS:
            datos["ajustes"]["moneda"] = "S/"
        json.dumps(datos, allow_nan=False)
        cierres = [
            {
                **{k: str(c[k]) for k in ("mes", "etiqueta", "fecha_cierre")},
                **{k: numero(c[k], -1e15) for k in ("ingresos", "gastos", "saldo")},
                "cantidad_movimientos": int(c["cantidad_movimientos"]),
            }
            for c in cierres
        ]
        return datos, cierres
    except ErrorCambio:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        raise no_sirve from None
