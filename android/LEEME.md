# Mi Finanzas para Android

Es la misma app de Render en una ventana propia: las mismas cuentas, los mismos
datos y los cambios que publiques en Render, sin reinstalar. Necesita internet.

## Publicar una versión

GitHub la compila y la publica solo cuando cambia algo de la carpeta `android/`
en la rama `main`. Para hacerlo a mano: pestaña **Actions** → **App Android** →
**Run workflow**. El archivo queda en **Releases** como `mi-finanzas.apk`, que es
el que descarga el botón **Descargar app**.

El repositorio tiene que ser público para que ese botón funcione.

## El enlace de la app

Escribe la dirección de Render en [`enlace.txt`](enlace.txt). Si no hay ninguna,
el APK la pregunta la primera vez que se abre.

## La llave de firma

En **Releases** hay un borrador llamado **NO PUBLICAR - llave de firma del APK**.
Solo lo ves tú. Android exige que todas las versiones se firmen con esa llave:

- No lo publiques: otra persona podría firmar una app haciéndose pasar por la tuya.
- No lo borres. Si se pierde, borra también las versiones publicadas y ejecuta
  **Run workflow**: se crea otra llave, pero habrá que desinstalar la app del
  celular antes de instalar la nueva. Tus datos no se pierden, están en el servidor.
