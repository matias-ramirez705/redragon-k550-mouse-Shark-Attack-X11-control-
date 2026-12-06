# Control del teclado Redragon Yama (K550RGB-1)

Abre **`Yama.bat`**: la primera vez instala solo lo necesario (una carpeta
`.venv` aquí mismo, sin tocar el resto del PC) y abre el control del
teclado: iluminación por tecla (grupos de teclas, diseños y degradados),
macros de las teclas G1–G12, perfiles con programa y respaldos.

Esta carpeta funciona sola: no necesita la del mouse. Tus datos (diseños,
perfiles y respaldos) viven en `%APPDATA%\yama-control`.

- Requisitos: Windows 10 u 11, Python 3.10+ (marca «Add python.exe to PATH»).
- Teclado: Redragon Yama por USB (`320F:5000`).
- Las capturas y el análisis, en `docs\`.
- Con la carpeta del mouse presente, `Control.bat` (un nivel arriba) abre
  los dos en una sola ventana.
- Basado en el control original del teclado:
  <https://github.com/aldoboomer/redragon-yama-control>.
