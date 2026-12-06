# Control del mouse Attack Shark X11

Abre **`X11.bat`**: la primera vez instala solo lo necesario (una carpeta
`.venv` aquí mismo) y abre el control del mouse: DPI por etapa y su color,
luces, tasa de sondeo, temporizadores, botones/macros y batería.

Esta carpeta funciona sola: no necesita la del teclado. Trae además una
copia mínima de tres módulos del teclado (el reportador de errores, el tema
y el códec de macros) que el control del mouse usa por dentro. Sus datos
(respaldos y diagnósticos) viven en `x11-control` dentro de tu carpeta de
usuario.

- Requisitos: Windows 10 u 11, Python 3.10+ (marca «Add python.exe to PATH»).
- Mouse: Attack Shark X11 (`1D57:FA55` cable / `FA60` o `FA65` dongle 2.4 GHz).
- Las capturas y el análisis del protocolo, en `docs\`.
- Con la carpeta del teclado presente, `Control.bat` (un nivel arriba) abre
  los dos en una sola ventana.
