// Lo que un navegador hace solo y la ventana de la app no: guardar archivos,
// compartir, copiar y abrir enlaces de fuera. "Celular" es MainActivity.Puente.
(() => {
  if (window.puenteListo) return;
  window.puenteListo = true;

  // La app web crea el archivo en memoria y "hace clic" en un enlace de descarga.
  const archivos = new Map();
  const crear = URL.createObjectURL.bind(URL);
  URL.createObjectURL = (objeto) => {
    const url = crear(objeto);
    if (objeto instanceof Blob) {
      archivos.set(url, objeto);
      setTimeout(() => archivos.delete(url), 60000);
    }
    return url;
  };
  const clic = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    const archivo = this.download && archivos.get(this.href);
    if (!archivo) return clic.call(this);
    const lector = new FileReader();
    lector.onload = () => Celular.guardar(this.download, archivo.type, lector.result.split(",")[1] || "");
    lector.readAsDataURL(archivo);
  };

  const poner = (objeto, nombre, valor) =>
    Object.defineProperty(objeto, nombre, { value: valor, configurable: true });
  poner(navigator, "canShare", (datos) => !!datos && !datos.files);
  poner(navigator, "share", async (datos) =>
    Celular.compartir([datos.text, datos.url].filter(Boolean).join("\n")));
  const copiar = async (texto) => Celular.copiar(String(texto));
  if (navigator.clipboard) poner(navigator.clipboard, "writeText", copiar);
  else poner(navigator, "clipboard", { writeText: copiar, readText: async () => "" });

  window.open = (url) => {
    Celular.abrir(new URL(url, location.href).href);
    return null;
  };
})();
