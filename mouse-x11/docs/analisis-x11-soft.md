# Análisis de «ATTACK SHARK X11 SOFT.exe»

Análisis estático del ejecutable oficial del mouse Attack Shark X11 (7,3 MB, recibido
como `ATTACK SHARK X11 SOFT.exe`), hecho antes de escribir el control libre `x11/`.
**Conclusión: no se encontró nada malicioso.** Todo lo detectado corresponde a un
programa comercial chino de periféricos, algo sucio en su empaquetado pero limpio en
su comportamiento aparente.

## Qué es por dentro

| Capa | Contenido |
|---|---|
| Exterior | Ejecutable **Delphi de 32 bits** (1,2 MB) que actúa de cargador. Firmado. |
| *Overlay* | 6,4 MB con firma `zlb` + flujo zlib: descomprime a 16 MB con la app real y sus recursos (empaquetado tipo *virtualización*, habitual en software OEM chino). |
| App real | `AttackShark.exe` (C++, framework **DuiLib**, PDB `\AP\Code(Read)\Bin\AttackShark.pdb`) + 8.382 PNG de interfaz. |
| DLLs embebidas | `hidapi.dll`, 18 × `hiddriver_N.dll` (una por modelo, exponen `Set_VIDPID`, `Open_ReportDevice`, `Get/SetFeature`), `Hook.dll`, `DuiLib.dll`, runtimes MSVC 120/140. |
| Modelos | 18 dispositivos soportados (X6, X3, R1, **X11 (nº 4)**, X3MAX, X1, X11PRO, X3PRO, V5SE, X11SE, X8SE, X8 Plus, X8 PRO…). |

## Firma digital

- **Authenticode válido** emitido por DigiCert a **Shenzhen Liangxunda Technology
  Co., Ltd.** (fabricante OEM real de estos periféricos). Las DLLs de runtime van
  firmadas por Microsoft.

## Indicadores revisados

- **Red/telemetría: nada.** Ninguna importación de `wininet`, `winhttp`, `ws2_32`,
  etc. ni en el cargador ni en `AttackShark.exe` (que importa `hidapi.dll`,
  `setupapi`, `BluetoothApis` y runtimes). Las únicas URLs del paquete son CRL/OCSP
  de DigiCert/Microsoft (de los certificados) y namespaces XMP de Adobe (metadatos
  de los PNG). Ningún *endpoint* propio.
- **Persistencia sospechosa: nada visible** estáticamente (sin claves de arranque,
  servicios ni tareas programadas en los recursos analizados).
- **Ganchos de teclado/mouse: `Hook.dll`** exporta `installhook`, `installmousehook`,
  `enablehook`, `FWCodeToVK`, `VKToFWCode`… Es el mecanismo normal de **grabación de
  macros** de este tipo de software: solo actúa mientras el programa está abierto y
  grabando. No es un keylogger encubierto según lo observable.
- **El empaquetado «raro»**: la capa `zlb`/virtualización oculta el ejecutable real
  dentro de un overlay comprimido. Es anti-copia/anti-tampering molesto (obliga a
  extraer y analizar a mano), pero no indica malware por sí mismo.
- **Comunicación**: usa `hidapi` + `HidD_GetFeature/SetFeature`, es decir, solo
  habla con el hardware por HID. Encaja con el protocolo documentado en
  [`x11/device.py`](../x11/device.py) (feature reports en la colección 0x0B,
  eventos en la 0x0A, VID `1D57`, PIDs `FA55/FA60/FA65`).

## Límites del análisis

- Es un análisis **estático** (sin ejecutar el binario ni capturar tráfico USB en
  vivo). El empaquetado impide garantizar el 100 % del cargador, aunque la app
  interna quedó extraída y revisada íntegra.
- Para certeza extra, puedes subir tu copia exacta a VirusTotal y comparar el
  hash con el resultado de este análisis (tamaño 7.618.008 bytes, PE32 i386,
  firma DigiCert a nombre de Shenzhen Liangxunda Technology Co., Ltd.).
- Recomendación práctica: si no vas a grabar macros, puedes usar el programa
  oficial sin miedo aparente; y con el control libre de este repo ya no lo
  necesitas para DPI, luces ni sondeo.

*Análisis: secciones PE, tabla de importaciones, firma Authenticode, extracción del
overlay zlib, tallado de los 28 PE embebidos, revisión de exports y strings ASCII/UTF-16
completos, y búsqueda de URLs y patrones de red/persistencia.*
