# Publicar Mi Finanzas en Render

La app necesita un **Web Service** de Python y una base **Postgres**. Un "Static
Site" con la carpeta `build/web` no sirve: no hay servidor que guarde las cuentas.

## 1. Crear la base de datos

El plan gratis de Render borra los archivos del servidor cada vez que se
reinicia o se duerme, así que las cuentas van en Postgres:

- **Neon** (neon.com): tiene plan gratis sin fecha de vencimiento.
- **Render Postgres**: el plan gratis vence a los 30 días; de pago, no vence.

Copia la dirección de conexión. Empieza con `postgresql://` y lleva la
contraseña dentro: no la subas a GitHub ni la compartas.

## 2. Configurar el servicio en Render

| Campo | Valor |
|---|---|
| Language | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python main.py` |
| Environment → `DATABASE_URL` | la dirección del paso 1 |
| Instancias | 1 |

Las fechas usan la hora de Perú. Para otro país, agrega la variable
`MI_PLATA_ZONA`, por ejemplo `America/Bogota`.

Si falta `DATABASE_URL`, la app no arranca y lo dice en los Logs. Es a
propósito: sin base, las cuentas se perderían en el siguiente reinicio.

## 3. Pasar tus datos antiguos (opcional)

Crea tu cuenta en la app publicada. Luego, en tu computadora y en la carpeta
del proyecto (Windows PowerShell):

    pip install -r requirements.txt
    $env:DATABASE_URL="postgresql://..."
    python administrar.py importar TU_USUARIO

Con la misma variable, `python administrar.py clave USUARIO` cambia la
contraseña de alguien que la olvidó.

## 4. La app para Android

Se compila en GitHub y se descarga desde **Descargar app**, en el menú. Los
detalles están en [`android/LEEME.md`](android/LEEME.md).
