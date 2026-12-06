# Controles libres para el Redragon Yama y el Attack Shark X11

Tres formas de abrirlo, con el teclado y el mouse separados para que cada
aparato funcione solo:

- **`teclado-yama\Yama.bat`** — solo el teclado Redragon Yama.
- **`mouse-x11\X11.bat`** — solo el mouse Attack Shark X11.
- **`Control.bat`** (aquí mismo) — la ventana unificada: los dos aparatos con
  su estado en una sola ventana y botones para pasar de uno al otro. Usa las
  dos carpetas de arriba, así que no funciona si borras alguna; su código
  vive en la carpeta `control\`.

Cada `.bat` instala solo lo necesario la primera vez (una carpeta `.venv`
dentro de su propia carpeta, sin tocar el resto del PC) y necesita Windows
10 u 11 con Python 3.10+ (marca «Add python.exe to PATH» al instalarlo).

¿Solo te interesa uno? Borra la carpeta del otro y abre el `.bat` que queda:
todo sigue funcionando. Los datos del teclado viven en
`%APPDATA%\yama-control` y los del mouse en `x11-control` dentro de tu
carpeta de usuario: borrar una carpeta no borra lo que guardaste con ella.

Basado en el proyecto original del teclado:
<https://github.com/aldoboomer/redragon-yama-control> (el control del
Yama y buena parte de los módulos del mouse salen de ahí).
