"""Prueba el APK en un celular simulado, contra la app corriendo en esta máquina.

Lo ejecuta GitHub (.github/workflows/android.yml). Deja fotos en pantallas/.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

AQUI = Path(__file__).parent
RAIZ = AQUI.parent.parent
FOTOS = AQUI / "pantallas"
APK = RAIZ / "android/app/build/outputs/apk/debug/app-debug.apk"
APP = "com.jamesstudiope.mifinanzas"
CLAVE = "clave-de-prueba"
pagina = None  # La última página abierta, para contar qué se veía si algo falla.


def adb(*partes, texto=True):
    return subprocess.run(["adb", *partes], capture_output=True, text=texto, timeout=90).stdout


def shell(orden):
    return adb("shell", orden)


def foto(nombre):
    (FOTOS / f"{nombre}.png").write_bytes(adb("exec-out", "screencap", "-p", texto=False))
    if os.environ.get("FOTOS_EN_REGISTRO"):  # TEMPORAL
        import base64, io
        from PIL import Image
        im = Image.open(FOTOS / f"{nombre}.png").convert("RGB")
        im.thumbnail((420, 950)); b = io.BytesIO(); im.save(b, "JPEG", quality=70)
        print("FOTO", nombre, base64.b64encode(b.getvalue()).decode(), flush=True)


def esperar(que, condicion, segundos=40):
    limite = time.time() + segundos
    while time.time() < limite:
        try:
            valor = condicion()
        except Exception:  # La página puede estar recargándose.
            valor = None
        if valor:
            print("bien:", que, flush=True)
            return valor
        time.sleep(0.7)
    foto("fallo")
    if pagina:
        print(pagina.js("[...document.querySelectorAll('flt-semantics, input')].map(e => e.getAttribute('aria-label')"
                        " || (e.children.length ? '' : e.textContent)).filter(Boolean).join(' | ')"))
        print("DIAG", pagina.js("""(async () => JSON.stringify({ua: navigator.userAgent, vis: document.visibilityState, size: [innerWidth, innerHeight],
          raf: await Promise.race([new Promise(r => requestAnimationFrame(() => r('si'))), new Promise(r => setTimeout(() => r('NO'), 3000))]),
          gl: !!document.createElement('canvas').getContext('webgl2'), html: document.body.innerHTML.slice(0, 1500),
          res: performance.getEntriesByType('resource').map(e => e.name.slice(-70) + ' ' + e.responseStatus + ' ' + Math.round(e.startTime) + '+' + Math.round(e.duration))}))()"""))
        if not getattr(pagina, "diag", 0):
            pagina.diag = 1  # TEMPORAL: compara sin el puente y con el otro dibujador
            for puerto, dib in ((8551, "auto"), (8552, "canvaskit")):
                adb("reverse", f"tcp:{puerto}", f"tcp:{puerto}")
                subprocess.Popen([sys.executable, "-c", f"import main, flet as ft; ft.run(main.main, view=None, host='0.0.0.0', port={puerto}, web_renderer='{dib}')"], cwd=RAIZ, env={**os.environ, "MI_PLATA_DATOS": tempfile.mkdtemp()})
                time.sleep(6)
                pagina.orden("Page.navigate", url=f"http://localhost:{puerto}/")
                time.sleep(25)
                print("PRUEBA", puerto, dib, "cargando:", pagina.js("!!document.getElementById('loading')"))
                foto(f"z-{puerto}")
        print("CONSOLA", *pagina.mensajes[-25:], sep="\n  ")
    print(shell("logcat -d -t 400 chromium:V AndroidRuntime:E ActivityTaskManager:I *:S")[-6000:])
    sys.exit(f"FALLÓ: {que}")


def delante():
    """La ventana que está usando la persona ahora mismo."""
    return next((l for l in shell("dumpsys window").splitlines() if "mCurrentFocus" in l), "")


class Pagina:
    """La página dentro de la app, vista por las herramientas de depuración."""

    def __init__(self):
        self.n = 0
        self.mensajes = []  # Lo que la página escribe en su consola.
        pid = esperar("la app está abierta", lambda: shell(f"pidof {APP}").strip())
        adb("forward", "tcp:9222", f"localabstract:webview_devtools_remote_{pid}")
        destino = esperar("la página abrió", self._destino, 90)
        self.ws = connect(destino, max_size=None).__enter__()
        self.orden("Runtime.enable")
        self.orden("Log.enable")

    @staticmethod
    def _destino():
        with urllib.request.urlopen("http://127.0.0.1:9222/json", timeout=5) as r:
            return next(
                (p["webSocketDebuggerUrl"] for p in json.load(r) if p["type"] == "page" and ":8550" in p["url"]), None
            )

    def orden(self, metodo, **datos):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": metodo, "params": datos}))
        while True:
            r = json.loads(self.ws.recv(timeout=30))
            if r.get("id") == self.n:
                return r.get("result", {})
            if r.get("method") in ("Runtime.consoleAPICalled", "Runtime.exceptionThrown", "Log.entryAdded"):
                d = r["params"].get("exceptionDetails", r["params"])
                self.mensajes.append(json.dumps(d.get("exception") or d.get("args") or d)[:900])

    def js(self, codigo):
        r = self.orden("Runtime.evaluate", expression=codigo, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    def activar(self):
        """Pide a Flutter que describa la pantalla. En el celular solo acepta un toque en el centro."""
        return self.js(
            """(() => {
              const e = document.querySelector('flt-semantics-placeholder');
              if (!e) return true;
              const r = e.getBoundingClientRect();
              e.dispatchEvent(new MouseEvent('click', {bubbles: true,
                clientX: r.left + r.width / 2, clientY: r.top + r.height / 2}));
              return false;
            })()"""
        )

    def centro(self, rotulo):
        """Centro en pantalla del control más pequeño con ese texto."""
        return self.js(
            """(t => {
              const de = e => e.getAttribute('aria-label') ||
                (e.matches('flt-semantics') && !e.querySelector('flt-semantics') ? e.textContent : '');
              const v = [...document.querySelectorAll('flt-semantics, input, textarea')]
                .filter(e => (de(e) || '').trim() === t)
                .map(e => e.getBoundingClientRect())
                .filter(r => r.width && r.height && r.top >= 0 && r.top + r.height / 2 < innerHeight)
                .sort((a, b) => a.width * a.height - b.width * b.height)[0];
              return v && [v.left + v.width / 2, v.top + v.height / 2];
            })(%s)""" % json.dumps(rotulo)
        )

    def tocar(self, rotulo):
        x, y = esperar(f"se ve «{rotulo}»", lambda: self.centro(rotulo))
        time.sleep(0.4)
        x, y = self.centro(rotulo) or (x, y)
        punto = [{"x": x, "y": y}]
        self.orden("Input.dispatchTouchEvent", type="touchStart", touchPoints=punto)
        self.orden("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
        time.sleep(0.8)

    def menu(self, pantalla):
        self.tocar("Menú")
        shell("input swipe 300 1900 300 500 300")  # Las últimas opciones quedan abajo.
        time.sleep(1)
        foto("05-menu")
        self.tocar(pantalla)

    def escribir(self, campo, valor):
        self.tocar(campo)
        shell(f"input text '{valor}'")
        time.sleep(0.6)


def volver():
    """Cierra la ventana de otra app y regresa a Mi Finanzas."""
    for _ in range(4):
        if APP in delante():
            return
        shell("input keyevent BACK")
        time.sleep(1.2)
    esperar("se vuelve a la app", lambda: APP in delante(), 5)


def tocar_sistema(rotulo):
    """Toca un botón de Android (no de la página)."""

    def buscar():
        shell("uiautomator dump /sdcard/v.xml")
        nodo = re.search(
            r'text="%s"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"' % rotulo, shell("cat /sdcard/v.xml"), re.I
        )
        return nodo and [int(n) for n in nodo.groups()]

    x1, y1, x2, y2 = esperar(f"Android muestra «{rotulo}»", buscar)
    shell(f"input tap {(x1 + x2) // 2} {(y1 + y2) // 2}")
    time.sleep(1.5)


def probar():
    print(adb("install", "-r", str(APK)))
    # "localhost" cuenta como dirección segura, igual que el https de Render.
    adb("reverse", "tcp:8550", "tcp:8550")
    shell("settings put secure show_ime_with_hard_keyboard 1")
    shell(f"am start -n {APP}/.MainActivity")
    time.sleep(1)
    foto("01-abriendo")
    global pagina
    p = pagina = Pagina()
    esperar("la app cargó", lambda: p.js("!!document.querySelector('flt-semantics-placeholder')"), 120)
    esperar("pantalla de entrada", lambda: p.activar() and p.centro("Crear una cuenta nueva"), 90)
    assert "MiFinanzasAPK/" in p.js("navigator.userAgent")
    assert not p.centro("Descargar para Android"), "dentro del APK no se ofrece descargarlo"
    foto("02-entrada")

    p.tocar("Crear una cuenta nueva")
    alto = p.js("innerHeight")
    p.escribir("Usuario", "ana")
    esperar("el teclado achica la página en vez de taparla", lambda: p.js("innerHeight") < alto - 100, 10)
    foto("03-teclado")
    p.escribir("Contraseña", CLAVE)
    p.escribir("Repite la contraseña", CLAVE)
    shell("input keyevent ENTER")
    esperar("la cuenta se creó", lambda: p.centro("Agregar"))
    shell("input keyevent BACK")  # Esconde el teclado si quedó abierto.
    time.sleep(2)
    foto("04-inicio")

    p.menu("Compartir app")
    time.sleep(1)
    foto("06-compartir")
    p.tocar("Más opciones")
    esperar("se abre la ventana de compartir de Android",
            lambda: re.search("chooser|resolver", delante(), re.I), 20)
    time.sleep(1)
    foto("07-compartir-android")
    volver()
    p.tocar("Enviar por WhatsApp")
    esperar("el enlace se abre fuera de la app", lambda: delante() and APP not in delante(), 20)
    time.sleep(2)
    foto("08-whatsapp")
    volver()
    assert ":8550" in p.js("location.href"), "la app no debe irse a otra página"

    p.menu("Copia de seguridad")
    time.sleep(1)
    p.tocar("Descargar copia")
    esperar("Android pregunta dónde guardar", lambda: "documentsui" in delante(), 20)
    time.sleep(2)
    foto("09-guardar")
    tocar_sistema("save")
    esperar("el archivo quedó guardado",
            lambda: "mi_finanzas_copia" in shell("find /sdcard/Download /sdcard/Documents -name '*.json'"), 20)
    archivo = shell("find /sdcard/Download /sdcard/Documents -name 'mi_finanzas_copia*.json'").split()[0]
    assert "movimientos" in json.loads(shell(f"cat '{archivo}'"))["datos"], "la copia debe estar completa"
    esperar("se vuelve a la app", lambda: APP in delante(), 10)
    p.tocar("Elegir archivo")
    esperar("Android deja elegir un archivo", lambda: "documentsui" in delante(), 20)
    time.sleep(2)
    foto("10-elegir")
    nombre = os.path.basename(archivo)
    tocar_sistema(re.escape(nombre))
    esperar("la copia se lee", lambda: p.centro("Sí, continuar"), 20)
    foto("11-restaurar")
    p.tocar("Cancelar")

    shell("input keyevent BACK")
    time.sleep(0.3)
    assert APP in delante(), "un solo toque en atrás no cierra"
    shell("input keyevent BACK")
    esperar("dos toques en atrás salen", lambda: APP not in delante(), 10)
    shell(f"am start -n {APP}/.MainActivity")
    esperar("al volver sigue la sesión", lambda: p.centro("Descargar copia"), 20)

    shell("am force-stop " + APP)
    servidor.terminate()
    servidor.wait(20)
    shell(f"am start -n {APP}/.MainActivity")
    tocar_sistema("Reintentar")
    foto("12-sin-conexion")
    print("TODO BIEN")


if __name__ == "__main__":
    FOTOS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as carpeta:
        entorno = {**os.environ, "PORT": "8550", "MI_PLATA_DATOS": carpeta}
        entorno.pop("DATABASE_URL", None)
        servidor = subprocess.Popen([sys.executable, "main.py"], cwd=RAIZ, env=entorno)
        try:
            probar()
        finally:
            servidor.kill()
