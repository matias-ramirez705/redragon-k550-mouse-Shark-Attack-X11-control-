# Redragon Yama (K550RGB-1): control en español

Programa libre para controlar las luces y las macros del teclado **Redragon K550RGB-1 (Yama)**
en Windows. Reemplaza al programa oficial de Redragon y corrige sus fallas.

> Basado en el proyecto original
> [aldoboomer/redragon-yama-control](https://github.com/aldoboomer/redragon-yama-control)
> (el control del teclado Yama), ampliado aquí con el soporte del mouse
> **Attack Shark X11**, las acciones del software en las teclas G y los
> perfiles por programa.

> **Nuevo: cada aparato en su carpeta.** En la raíz quedan solo los `.bat`:
> **`Yama.bat`** (teclado) y **`X11.bat`** (mouse Attack Shark X11: DPI por
> etapa y su color, luces, tasa de sondeo, temporizadores y batería). Todo lo
> del teclado vive en **`yama/`** (su programa, pruebas y capturas) y todo lo
> del mouse en **`x11/`**: cada carpeta funciona sola, así que si solo usas
> uno, el otro no se mete (el control del teclado ni toca al mouse). El
> análisis del ejecutable oficial del mouse está en
> [`x11/docs/analisis-x11-soft.md`](x11/docs/analisis-x11-soft.md).
>
> **Nuevo: acciones del software en las teclas G.** Una tecla G puede **abrir
> un programa** (G10 → Steam) o **repetir en bucle** una tecla o un botón
> del mouse hasta que la vuelvas a pulsar. El teclado manda una combinación
> rara (Ctrl der. + Shift der. + | + tu tecla) y este programa, abierto,
> la detecta y actúa (ver [Macros](#macros-en-g1g12)).
>
> **Nuevo: acción «Texto…» — escribe solo si el programa está corriendo.**
> Deja tu contraseña de KeePass en una tecla G: al pulsarla, si KeePass
> está corriendo, el texto **se escribe de golpe** en la ventana que esté
> al frente (sin la demora de una macro y sin pasar por el portapapeles);
> si no está corriendo, la tecla no escribe nada.
>
> **Arreglado: las macros de las teclas G se escriben de verdad.** Al
> «Guardar macros en el teclado» las asignaciones normales (una macro en
> G3, G12…) se buscaban mal por dentro y **la G quedaba de fábrica**:
> era el «me reinicia las teclas G» y el «no se aplica la macro en G12».
> Además, aplicar un perfil (o que arranque el juego de un perfil) ya no
> vuelve de fábrica las G que ese perfil no define, y guardar exige haber
> leído el teclado (nunca pisa lo que no se leyó).
>
> **Arreglado: el editor ya no salta a P3.** El byte 0x11 del teclado es la
> marca de «activo» que **deja el software** (y con la que arranca el PC);
> cambiar de perfil con las teclas P del teclado no la actualiza, así que
> quedaba clavada (p. ej. en P3) y el programa «saltaba» a ella al abrir y
> al leer. Ahora el perfil a editar se elige arriba (P1–P3) y se recuerda
> entre sesiones; la marca solo se avisa en la barra de estado.
>
> **Nuevo: `\n` y `\t` en la acción «Texto…».** En el texto puedes escribir
> `\n` para un Enter y `\t` para un Tab (usuario + Tab + contraseña en un
> solo texto); al editarla se ven como los escribiste.
>
> **Nuevo: el perfil del programa se carga al arrancar y al cerrarse
> aplica el que elijas.** Cada perfil con nombre trae su programa y su
> ranura destino (P1/P2/P3): al arrancar el juego se carga solo lo que
> falte y el teclado cambia de perfil; al cerrarse, aplica el perfil de
> «Al cerrarse» (o nada). Minimizar no toca nada. Varios programas esperan
> en cola (ver [Perfiles](#perfiles-con-nombre-y-por-programa-como-icue)).
>
> **Nuevo: la pestaña Iluminación rediseñada.** Paleta de colores guardados
> (8 casillas tuyas), **clic derecho** para elegir teclas y atenuarlas con
> **Brillo tecla** (negro = apagada), gotero, secciones simplificadas (color
> o degradado de dos colores), ventana **redimensionable** y el teclado se
> acomoda al tamaño.
>
> **Nuevo: en la barra de tareas y al arrancar Windows.** Cerrar la ventana
> la esconde a la bandeja (sigue funcionando: clic derecho para abrir o
> salir), puede **iniciar con Windows** y usa el `icono.ico` de la raíz del
> repositorio (cámbialo por el tuyo).

> **Nuevo: degradado entre secciones.** En el editor de secciones puedes
> elegir **2 o más** secciones (Ctrl+clic) y ponerles un **degradado entre
> ellas**: una mezcla por sección, del primer color al último.
>
> **Nuevo: perfiles activables.** La casilla **«Activo»** de cada perfil lo
> enciende o lo apaga (en la lista se ve ● activo / ○ desactivado): los
> desactivados no se aplican aunque arranque su programa, así puedes tener
> varios y usar solo algunos.
>
> **Nuevo: «Cargar» sección pinta solo la vista y el degradado del pincel
> admite hasta 8 colores.** Elegir una sección en el desplegable **demarca
> sus teclas** en el teclado de la interfaz; **«Cargar»** la pinta ahí (solo
> la vista) y **«Aplicar al teclado»** escribe el teclado de verdad. El
> degradado del pincel ahora tiene sus **cuadros de colores** bajo los
> botones: uno por color, el **+** añade más (hasta 8) y el color del pincel
> ya no entra en el degradado (ver [Iluminación](#iluminación)).
>
> **Nuevo: «Al cerrarse» en los perfiles con programa.** Al cerrarse el
> programa se aplica el perfil que elijas (o **«Nada»**: no se toca nada,
> porque el cambio de P1/P2/P3 es manual en el teclado) (ver
> [Perfiles](#perfiles-con-nombre-y-por-programa-como-icue)).
>
> **Nuevo: clics del mouse dentro de las macros.** Junto a «Insertar
> tecla…» está **«Insertar botón…»**: eliges el botón del mouse que la
> macro aprieta en ese punto (izquierdo, central, derecho, X1 atrás, X2
> adelante — o lo aprietas en la misma ventana para detectarlo). El
> teclado no puede apretar el mouse, así que la macro manda una
> combinación especial y este programa, abierto, hace el clic de verdad
> (ver [Macros](#macros-en-g1g12)).
>
> **Arreglado: el AltGr ya no se cuela como Ctrl.** Al capturar teclas (la
> base del disparador, las identificadoras, «Cambiar tecla», al grabar, y
> también en la ventana del mouse al elegir la tecla de un botón),
> apretar AltGr quedaba capturado como «Ctrl»: Windows lo avisa con un
> Ctrl izq. de mentira detrás. Ahora se espera un momento y queda como
> **AltGr**.
>
> **Arreglado: las macros ya no vuelven «de fábrica».** Si al abrir el
> programa el teclado no contestaba (se conectó tarde), la lista de macros
> quedaba vacía sin avisar y al guardar cualquier cosa (una acción, un
> perfil) se escribía encima de las macros del teclado. Ahora eso se
> niega: pide «Leer del teclado» primero (y el arranque reintenta solo a
> los 2,5 s).
>
> **Arreglado: el icono de la bandeja ya no se pierde.** Cerrar con la X deja
> el programa en segundo plano y **el clic en el icono lo vuelve a abrir**:
> el icono vivía enganchado a la ventana del programa y se perdía cuando el
> programa reorganizaba su ventana por dentro; ahora tiene su propia
> ventanita. También arreglados los botones **«Programa…»** y **«Bucle…»**
> (reventaban al abrirlos) y las **teclas base** aceptan 1, 2 o 3 teclas
> (una casilla vacía no se usa).
>
> **Distribución del teclado: Español Latinoamérica (ISO).**
> El programa dibuja y corrige el teclado **en español latinoamericano**: con **Ñ**, la tecla
> **`< >`** junto al Shift izquierdo y la tecla **`}`** junto al Enter. El programa oficial
> solo muestra el teclado en inglés (US) y no deja iluminar esas teclas.

![Pestaña de iluminación](yama/docs/iluminacion.png)

## Qué corrige

| Problema del programa oficial | Causa | Con este programa |
|---|---|---|
| El **rojo y el verde salen cambiados** | El teclado espera el color en orden verde-rojo-azul y el programa lo manda como rojo-verde-azul | Los colores salen como los eliges |
| Solo muestra el **teclado en inglés (US)** | Su imagen y su configuración son de un teclado ANSI | Teclado **español latinoamericano (ISO)**: Ñ, `< >` y `}` se ven y se pueden iluminar |
| **No deja asignar macros a G1–G12** | En su configuración las teclas G vienen desactivadas | Cualquier macro en cualquier G, por perfil (P1, P2, P3) |

Además agrega:
- Macros generadas desde un texto, que respetan tu distribución de Windows: ñ, tildes y la @ con AltGr.
- Corrección de teclas en medio de una macro larga, insertar teclas a mano y ajustar los
  retardos de cada pulsación y levante (±10 ms, o el valor que quieras).
- **Clics del mouse dentro de las macros** («Insertar botón…»): el botón que quieras,
  con la ventana abierta delante, mientras el programa esté corriendo.
- **Acciones del software en las teclas G**: abrir programas, bucles (tecla o botón del
  mouse) y **escribir un texto solo si su programa está corriendo** (p. ej. la contraseña
  de KeePass), mientras el programa esté abierto, incluso desde la bandeja.
- **Perfiles con programa**: al arrancar el .exe, su perfil se carga en su ranura P1/P2/P3
  y el teclado cambia a ella; al cerrarse, se aplica el perfil de «Al cerrarse» (o nada;
  ver abajo).
- **Degradado del pincel con hasta 8 colores** (cuadros con un «+», en orden) y el
  **color del pincel reservado para pintar**.
- **Perfiles con nombre** (pestaña Perfiles): luces, colores por tecla y macros G
  guardados con nombre para verlos, editarlos y aplicarlos donde quieras.
- **Secciones de teclas**, como los *lighting layers* de iCUE: un grupo de teclas con
  su color o su degradado de dos colores.
- Pintura por grupos, rectángulo y degradado; **apagar teclas** con la barra «Brillo tecla».
- Paleta de 8 colores guardados y colores recientes.
- Diseños guardados, deshacer y rehacer.
- Vista previa animada de los efectos.
- **Nombres de efectos ajustables a tu teclado** (ver [Iluminación](#iluminación)).
- En la bandeja del sistema y arranque con Windows; icono propio (`icono.ico`).
- Respaldo completo de la memoria del teclado.

## Requisitos

- **Windows 10 u 11.**
- **Python 3.10 o superior.** Descárgalo de [python.org](https://www.python.org/downloads/).
  Durante la instalación **marca la casilla «Add python.exe to PATH»**.
- El teclado **Redragon K550RGB-1 (Yama)** conectado por USB. En Windows aparece como
  «RGB Keyboard», con identificador USB `320F:5000`.
- Para el mouse: un **Attack Shark X11** encendido y enlazado (cable o dongle 2.4 GHz).

## Cómo instalarlo y abrirlo

1. Descarga el programa. Elige una de estas formas:
   - **Sin git:** en esta página, botón verde **Code → Download ZIP**, y descomprímelo
     donde quieras (por ejemplo en `Documentos`).
   - **Con git:**
     ```bash
     git clone https://github.com/matias-ramirez705/redragon-k550-mouse-Shark-Attack-X11-control-.git
     ```
2. **Cierra el programa de Redragon** si está abierto, también desde el área de notificaciones
   junto al reloj. Los dos hablan con el teclado y se pisan. Si ya no lo vas a usar, puedes desinstalarlo.
3. Abre la carpeta y haz doble clic en el `.bat` del aparato que quieras:
   - **`Yama.bat`** — el control del teclado Redragon Yama.
   - **`X11.bat`** — el control del mouse Attack Shark X11.
   - La primera vez aparece una ventana negra unos segundos mientras instala lo necesario
     (la librería `hidapi`, en una carpeta `.venv` junto a los `.bat`, sin tocar el resto del PC).
   - Las siguientes veces abre directamente.
   - Cada control es un programa aparte: abrir `Yama.bat` no toca para nada al mouse,
     y si un aparato no está conectado, su control avisa en su barra de estado, sin ventanas
     de error.

Los dos `.bat` comparten la misma instalación (`.venv`), así que el segundo abre al
instante. Si prefieres usar la consola:

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m yama      :: el teclado
.venv\Scripts\python -m x11       :: el mouse
```

Todo queda guardado **en el teclado** (o en el mouse, si es el control del X11), así que
el programa no necesita quedar abierto ni arrancar con Windows.

## Cómo se usa

Arriba eliges el **perfil (P1, P2, P3)** que vas a editar. Las luces y las teclas G se configuran
por perfil, y en el teclado se cambia de perfil con las teclas P1–P3.

### Iluminación

La ventana se puede **redimensionar**: el teclado dibujado se agranda o
encoge solo. Arriba están los controles en dos filas (efecto, brillo,
velocidad, dirección, colores, diseños…); abajo, a la izquierda la paleta y
las herramientas, y a la derecha el teclado.

- **Efecto**: fijo, respiración, olas, arcoíris, reactivos al pulsar, estrellas, etc. Cada efecto
  deja activos solo los controles que usa: velocidad, dirección, color o multicolor.
- **¿Un efecto no coincide con lo que hace tu teclado?** Con **Ajustar nombres…** (a la derecha
  del efecto) ves el código crudo de cada efecto, lo pruebas en el teclado, lees qué efecto
  quedó activo y le pones el nombre que de verdad tiene. Los nombres quedan guardados en
  este PC (`%APPDATA%\yama-control\efectos.json`) y el teclado no se toca. Los efectos
  `0x0D` (onda senoidal), `0x0E` (recorrido de luces) y `0x11` (cambio lento de color) ya
  vienen corregidos según un teclado real de esta familia.

  ![Ajustar nombres de efectos](yama/docs/ajustar-nombres.png)
- **Personalizado** = un color por tecla:
  - Pinta con clic o arrastrando (*Pincel*), una zona entera con *Rectángulo*, o toma el
    color de una tecla con *Gotero*.
  - Los botones de grupo pintan WASD, flechas, letras, números, F1–F12, numérico,
    navegación o especiales.
  - **Degradado del pincel**: en la fila «Degradado del pincel a», **debajo de
    los botones** va una fila de **cuadros de colores** (los mismos cuadros de
    la paleta): uno por color, en orden. Pulsa un cuadro para cambiar su
    color, el **+** añade otro cuadro (se mueve a la derecha; hasta **8**) y
    el **clic derecho** en un cuadro lo quita (siempre quedan 2). Los botones
    **↔ Horizontal** y **↕ Vertical** pintan el teclado con ese degradado,
    del primer cuadro al último. El **color del pincel no entra** en el
    degradado: sirve solo para pintar teclas.
  - Código hex y colores **recientes**.
- **Apagar una tecla (Brillo tecla)**: con el **clic derecho** eliges teclas en el
  teclado dibujado (quedan marcadas en amarillo): una, varias arrastrando con el
  botón derecho, o de una en una con **Ctrl+clic derecho**. La barra **Brillo
  tecla** atenúa las elegidas desde el negro (0 %, apagada) hasta el color que
  tenían (100 %): es un degradado negro → su color. Si vuelves a elegir las
  teclas, la barra parte de nuevo del 100 %.
- **Paleta guardada**: la fila **«Guardados»** (bajo los 8 colores fijos) son 8
  casillas tuyas: clic en una vacía guarda el color del pincel, clic en una llena
  lo usa y clic derecho la vacía. Se guardan en este PC (`paleta.json`), igual
  que los recientes.
- **Diseños**: guarda tus diseños con nombre y cárgalos después (fila **Diseños**,
  bajo el efecto). Los mismos diseños aparecen también como **fila «Diseño»**
  en el editor de **Perfiles** (ver ahí). **Copiar perfil** pasa la iluminación
  a otro perfil.
- **Vista previa animada**: muestra en pantalla cómo se mueve el efecto, de forma aproximada.
- Nada llega al teclado hasta que presionas **Aplicar al teclado**.

El modo Personalizado del teclado es estático. El firmware no permite animar colores
distintos por tecla: los efectos animados usan un solo color o el arcoíris.

#### Secciones de teclas (un color o degradado por sección, como iCUE)

En el marco **«Secciones»** de la pestaña Iluminación eliges teclas y a cada grupo
le pones su luz:

1. Pulsa **Crear/Editar** (el efecto pasa a **Personalizado**, porque las
   secciones colorean tecla por tecla).
2. **Clic o arrastra** sobre el teclado para meter o sacar teclas de la sección
   elegida; los botones de abajo agregan de una vez WASD, letras, números, F1–F12…
   Una tecla de otra sección pasa a la elegida: no se comparten.
3. Elige el **color** de la sección, o marca **Degradado** y pon el segundo
   color (va del primero al segundo a lo ancho de la sección). El **«Resto del
   teclado»** cubre (solo) las teclas que no estén en ninguna otra.
4. **Guardar** deja las secciones en el perfil; **Guardar y aplicar al teclado**
   además lo escribe ya.

En la pestaña, el **desplegable** lista las secciones del perfil: al elegir una,
sus teclas quedan **demarcadas** en el teclado de la interfaz (la misma marca
amarilla del clic derecho), para ver qué pintaría. **«Cargar»** la pinta en el
**teclado de la interfaz** (solo la vista: sus teclas cambian en el dibujo y
las demás quedan como están) y **«Aplicar al teclado»** escribe la iluminación
en el teclado de verdad. **Borrar** quita la sección (sus teclas pasan al
Resto). Lo que se ve en el editor es **exactamente** lo que queda en el
teclado: el chip solo acepta un color por tecla, así que ni hay efectos animados
por sección ni velocidad (los perfiles viejos con efectos se convierten a fijo
o degradado).

**Degradado entre secciones:** en el editor, elige **dos o más** secciones de la
lista (Ctrl+clic o arrastre sobre la lista) y pulsa **«Degradado entre…»**: la
primera queda con el color inicial, la última con el final y las de en medio con
la mezcla que les toca (una sección, un paso). Los dos colores los eliges en el
diálogo; por defecto son los que ya tenían la primera y la última. Lo demás de
cada sección (sus teclas, su propio degradado interno) no se toca.

Las secciones se guardan con el perfil **P** que estés editando, en los **diseños**
(guardar/cargar) y en los **perfiles con nombre** (los perfiles llevan sus
secciones dentro). Al aplicar un perfil con secciones, la foto se genera de
nuevo: si cambias un color, el teclado recibe la foto nueva.

### Macros en G1–G12

![Pestaña de macros](yama/docs/macros.png)

1. **Nueva** crea una macro. Ponle un nombre.
2. Llénala con **● Grabar** (tecleas la secuencia y luego **■ Detener**), con **Escribir texto…**,
   con **Insertar tecla…** (eliges la tecla y mete su pulsación y su suelta) o con
   **Insertar botón…** (el clic de un botón del mouse; ver abajo).
3. Para corregir, haz doble clic en la *Tecla* equivocada y presiona la correcta. **Borrar tecla**
   quita una pulsación completa. Lo que grabes, escribas o insertes entra después del evento
   seleccionado.
4. Los **retardos** se editan por evento: doble clic en la columna *Espera*, los botones
   **+10 ms / −10 ms / Mínimo**, o selección múltiple + **Cambiar espera** para dejar todos
   iguales. La barra de abajo muestra cuánto dura la macro.
5. En el panel derecho elige qué **G** la ejecuta y presiona **Guardar macros en el teclado**.

- **De fábrica** deja la G como viene: reproduce lo que grabes directamente en el teclado con su tecla **Rec**.
- El teclado tiene **3.072 bytes** para todas las macros juntas, unas 350 pulsaciones simples.
  Abajo de la lista ves cuánto llevas usado.
- Las asignaciones son **por perfil** (P1, P2, P3): cada P puede tener su macro en cada G.
  Ojo: la macro queda en el perfil que estés editando (el de arriba, «Perfil a editar»):
  si en el teclado usas otro, ponla también allí.

#### Clics del mouse dentro de una macro («Insertar botón…»)

El teclado no tiene botones de mouse, así que el clic se guarda como una
**combinación especial** dentro de la macro: **Ctrl der. + Shift der. + AltGr +
un número del 1 al 5** (uno por botón). Al reproducirla, este programa
**abierto** la ve llegar por el gancho de teclado y hace el clic de verdad
(izquierdo, central, derecho, X1 atrás, X2 adelante). Nadie aprieta esos
tres modificadores juntos a mano, así que la combinación no se dispara sola.

- En la ventana eliges el botón en la rejilla o **lo aprietas en la zona de
  abajo** para que se detecte solo.
- En la lista de eventos el clic se ve como **«Clic Derecho (1/8)»**, **«Clic
  Derecho (2/8)»**…: sus 8 filas son la combinación. **Borrar cualquiera de
  sus filas borra el clic entero**; cambiarle la espera (±10 ms) no lo rompe.
- Como las acciones del software, los clics funcionan mientras el programa
  esté abierto (también cerrado a la bandeja); cerrado, la tecla G solo manda
  la combinación especial.

#### Acciones del software: abrir programas, bucles y textos en las teclas G

El teclado no sabe abrir programas ni apretar botones del mouse, así que lo
hace este programa por él, en dos partes que encajan solas:

1. En la tecla G se guarda una **macro de disparo**: una combinación de teclas
   rara que no pasa nunca de forma manual. Por ejemplo, con el disparador de
   fábrica: **Ctrl der. + Shift der. + | ° + S**. Las teclas base del disparador
   son tuyas (botón **Cambiar…**) y pueden ser **1, 2 o 3**: una casilla vacía
   (**«Vaciar»**) no se usa y el disparo funciona igual con menos teclas (por
   si alguna molesta a un juego); la tecla que va después (una o más) es la
   **identificadora** de cada acción.
2. Este programa, **mientras esté abierto**, vigila el teclado con un gancho
   de Windows: cuando ve la combinación exacta, ejecuta la acción.

- **Programa…** crea una acción que **abre una app** (elige el .exe, o un
  acceso directo). Ejemplo: G10 → Steam.
- **Bucle…** crea una acción que **repite una sola pulsación** — una tecla o
  un **botón del mouse** (izquierdo, central, derecho, X1, X2, que salen ahí
  para elegirlos) — cada N milisegundos, **hasta que vuelvas a pulsar la misma
  tecla G**. Sirve para auto-clic o auto-fire en juegos.
- **Texto…** crea una acción que **escribe un texto solo si su programa está
  corriendo**: eliges el .exe (de los que están en ejecución, o examinando el
  disco) y el texto, que queda **oculto** como una contraseña (puedes
  «Mostrar»lo). En el texto puedes escribir `\n` para un **Enter** y `\t`
  para un **Tab** (por ejemplo usuario, Tab y contraseña en un solo texto).
  Al pulsar la tecla G: si el programa está corriendo, el texto
  **se escribe de golpe** en la ventana que esté al frente — sin la demora de
  una macro grabada en el teclado y sin pasar por el portapapeles —; si no
  está corriendo, la tecla no escribe nada. Pensado para dejar la contraseña
  de KeePass en una tecla G sin que se salga en cualquier parte.
- Al crear la acción se avisa si **esa combinación ya la usa otra acción**
  (de programa, bucle o texto): elige otras teclas identificadoras.
- Las acciones se ponen en una tecla G eligiéndolas en su lista desplegable
  («Abrir: Steam», «Bucle: Click…», «Texto: Clave…»), igual que una macro. En
  la lista **Acciones del software** puedes **Editar** o **Quitar** (en la
  lista, el texto no se muestra: solo cuántos caracteres tiene).
- La macro de disparo se **genera sola** al pulsar **Guardar macros en el
  teclado**: si cambias las teclas del disparador, vuelve a guardarlas.
- Las acciones y sus combinaciones viven en este PC
  (`%APPDATA%\yama-control\acciones.json`); funcionan mientras el programa
  esté abierto, incluso **cerrado a la bandeja** (ver Respaldo).
- Solo Windows: el gancho de teclado y las pulsaciones del mouse usan la API
  de Windows.

> **Ojo:** la combinación del disparo también llega a Windows (el gancho no
> bloquea nada). Si te molesta en algún juego o programa, cámbiale las teclas
> base con el botón **Cambiar…**.

### Perfiles (con nombre y por programa, como iCUE)

![Pestaña de perfiles](yama/docs/perfiles.png)

La pestaña **Perfiles** guarda perfiles completos **con nombre** (luces +
colores por tecla + macros G). Además, cada perfil puede **llamar a un
diseño** y traer **un programa asignado** con su ranura de destino:

- **Nueva**: crea un perfil con lo que hay ahora en el editor de arriba
  (iluminación y macros G del perfil P elegido).
- **Activo** (la casilla bajo la lista): enciende o apaga el perfil. En la
  lista se ve el estado: **●** activo, **○** desactivado. Los desactivados
  existen igual (se pueden editar y aplicar a mano) pero **su programa no
  los carga** al arrancar; si estaba al mando cuando lo desactivas, el
  teclado vuelve al perfil de antes, como si el programa se hubiera cerrado.
  Sirve para tener varios perfiles guardados y usar solo algunos.
- Selecciónalo y edítalo a la derecha; **Guardar cambios** lo deja guardado
  (el `*` marca cambios sin guardar).
- **Fila Diseño**: el perfil puede usar un **diseño guardado** como su estilo
  de luces. El perfil guarda el nombre del diseño («lee ambos archivos»): si
  luego retocas el diseño, el perfil usa la versión nueva sin volver a
  editarlo. Si borras el diseño, queda la copia que se guardó con el perfil.
- **Cargar en el editor** lo trae a las pestañas de arriba para retocarlo y
  devolverlo con «Guardar cambios».
- **Aplicar al teclado en [P1/P2/P3]** lo escribe en la ranura que elijas
  (luces + macros G de una vez).
- También **Duplicar**, **Borrar** y **Guardar como…**.

#### El programa asignado: carga al arrancar y al cerrarse aplica el que elijas

En el marco **Programa** de cada perfil: **Elegir…** le asigna un .exe y
**Cargarlo en** elige la ranura destino (P1, P2 o P3). Entonces, con este
programa abierto:

1. **Al arrancar el programa**, su perfil se carga en esa ranura **solo si
   falta algo** (luces, colores o macros: si ya está todo, no se escribe
   nada) y el teclado **cambia a esa ranura**, como si pulsaras sus teclas
   P1–P3.
2. **Minimizar o cambiar de ventana no hace nada**: sigues con el perfil del
   programa. Solo importa que esté corriendo.
3. **Al cerrarse**, se aplica el perfil que elijas en **«Al cerrarse:»**
   (cualquiera de los otros perfiles guardados, escrito en la ranura que
   tenga ese perfil). Con **«Nada»** (lo de fábrica) **no se hace nada**:
   el teclado se queda como esté. El cambio de P1/P2/P3 es **manual en el
   teclado** (el teclado no acepta volver al P anterior por software), así
   que «Al cerrarse» sirve para dejar tu ranura de siempre lista otra vez:
   ponle el perfil que uses a diario.
4. Si arrancan **varios programas con perfil**, manda el **primero** (así no
   se está reescribiendo la memoria a cada rato); los demás quedan **en
   cola** y van pasando cuando el anterior se cierra. El «Al cerrarse» solo
   aplica cuando ya no queda nadie: mientras otro programa siga abierto,
   manda el suyo.

Ejemplo: «The Finals» (que carga en P3) arranca: se escribe lo que falte en
P3 y el teclado pasa a P3. Tabulas para mirar el navegador: sigues en P3.
Cierras el juego con «Al cerrarse: Trabajo» (que va en P1): se aplica
«Trabajo» en P1 y listo. Con «Al cerrarse: Nada», P3 se queda con la luz del
juego hasta que la cambies.

- Cada arranque/cierre escribe **solo lo que difiere**: con un uso normal
  (decenas de cambios al día) está dentro de lo previsto, igual que aplicar
  a mano.
- El perfil se carga **en su ranura destino**, no en la activa: así cada
  juego tiene «su» P y tu P1 queda siempre intacto.
- Funciona **mientras este programa esté abierto** (también desde la
  bandeja); los perfiles viven en este PC
  (`%APPDATA%\yama-control\perfiles.json`).
- Las macros en sí son las mismas para todos; lo que cambia por programa es
  qué macro va en cada G (y las acciones del software siempre ganan: si una
  G tiene una acción en esa ranura, el perfil no la pisa).

### Respaldo

La primera vez que abres el programa se guarda un respaldo automático de todo lo que tenía el
teclado en `%APPDATA%\yama-control\respaldo-inicial.json`. Desde la pestaña **Respaldo** puedes
guardar otros, restaurarlos y **abrir la carpeta de los respaldos** con **Abrir
carpeta de respaldos** (ahí viven también tus diseños, perfiles y acciones).

#### En la barra de tareas y al arrancar Windows

- **Al cerrar, quedarse en la barra de tareas**: el programa sigue corriendo
  en el área de notificación (las acciones de las teclas G siguen
  funcionando). Ábrelo con clic en su icono; con **clic derecho** eliges
  «Abrir ventana» o «Cerrar programa». Se desactiva con la misma casilla de
  la pestaña Respaldo.
- **Iniciar con Windows**: lo deja arrancando solo (ya escondido en la
  bandeja). Lo hace con una entrada en el registro del usuario
  (`HKCU\…\Run`, sin tocar nada más); la casilla de Respaldo lo enciende y
  lo apaga.
- **Icono**: pon tu propio `icono.ico` en la **carpeta `yama/`** (con
  ese nombre) y el programa lo usa solo, para la ventana y para la bandeja.
  Si no existe, usa el que trae.

## Si tu Yama no es latinoamericano

- **Español de España (ISO):** funciona igual, porque las teclas están en las mismas posiciones.
  Solo cambian algunas etiquetas en pantalla, por ejemplo `Ç`.
- **Inglés (US, ANSI):** las luces y las macros funcionan, pero el dibujo no coincide del todo.
  Faltaría la tecla `< >` y el Enter tiene otra forma.
- **Macros de texto:** siempre usan la distribución que tengas activa en Windows, así que
  funcionan con cualquiera.

Si quieres agregar otra distribución, abre un *issue*. Las posiciones están en
[`yama/layout.py`](yama/layout.py).

## Mouse Attack Shark X11

El mouse se controla con **`X11.bat`** (módulo `x11/`): un programa
independiente con el mismo estilo que el del teclado, que no necesita a la
carpeta `yama/` para nada.

![Pestaña de DPI del mouse](x11/docs/x11-dpi.png)

### Qué controla

- **Hasta 8 etapas DPI** (sensor PixArt PAW3311): valor de cada etapa, activación,
  color del indicador y etapa activa.
- **Luces**: modo (fijo, respiración, neón, multicolor, según etapa DPI…), color,
  brillo y velocidad.
- **Tasa de sondeo**: 125 / 250 / 500 / 1000 Hz.
- **Energía**: apagado del LED, sueño profundo y antirrebote de los botones.
- **Batería** (porcentaje y estado de carga) y respaldo/restauración en JSON.
  El mouse manda su reporte en cuanto se establece la comunicación: el programa
  lo espera de forma activa al abrir (y tras cada lectura), así que la batería
  aparece en segundos — no hace falta esperar a su próximo aviso espontáneo.
- **Botones**: remapea los laterales, el botón DPI y la rueda (o deja cada ranura
  como está). Los clics izquierdo, derecho y central no se tocan.
- **Macros con retardos por evento**, guardadas dentro del mouse: pulsaciones de
  teclado, clics y esperas de 10 ms en pasos de 10, con modo de reproducción
  (bucle fijo, hasta pulsar una tecla, mientras se mantiene) y color del LED al
  reproducir. Se asignan a un botón con la acción «Macro del mouse».

![Pestaña de botones y macros del mouse](x11/docs/x11-botones-macros.png)

### Cómo se usa

1. Conecta el mouse: **dongle 2.4 GHz** (USB `1D57:FA60`, o `FA65` en algunas
   unidades) o **cable** (`1D57:FA55`), y enciéndelo.
2. Abre **`X11.bat`**. La primera vez instala lo necesario en `.venv` (igual
   que `Yama.bat`, solo la librería `hidapi`).
3. El programa lee la configuración del mouse al abrir, **en segundo plano**: la
   ventana nunca se congela esperando al dongle. **Mientras lee, el mouse puede
   quedarse quieto un momento** (el propio firmware se ocupa contestando al
   dongle): es normal y se le pasa en cuanto termina la lectura. Si va por dongle y el
   mouse estaba dormido, no salta ninguna ventana de error: muévelo o haz un clic
   y pulsa **Leer del mouse** (reintenta solo, esperando cada vez más). Cambia lo
   que quieras y presiona **Aplicar cambios**: cada reporte se escribe y, si el
   mouse deja confirmar la lectura, se verifica; si no alcanza a confirmar, el
   aviso queda en la barra de estado («sin verificar») y **no salta ninguna
   ventana de error**. La batería aparece en cuanto el mouse la manda, sin
   abrir nada.
4. Para una macro: elige la **ranura** (1–8), arma la secuencia con **Insertar
   tecla…** e **Insertar clic**, ajusta las esperas (**+10 ms / −10 ms / Mínimo**
   o doble clic en la columna), pulsa **Guardar macro en el mouse** y asignasela a
   un botón con «Macro del mouse…». Como en iCUE, los retardos van antes de cada
   evento y puedes quitarlos o alargarlos a gusto.

Todo queda guardado **en el mouse**, así que el programa no necesita quedar abierto.

### Cómo funciona (protocolo del mouse)

Descifrado por la comunidad (controladores libres para el X11) y verificado aquí
de forma cruzada; el detalle está en [`x11/device.py`](x11/device.py) y los tests
en [`x11/tests/test_x11.py`](x11/tests/test_x11.py).

- USB `1D57:FA55/FA60/FA65`, interfaz 2. La colección HID *usage page* `0x0B`
  lleva los comandos por **feature reports**; la `0x0A` trae los eventos
  (batería, confirmaciones).
- Reportes: `04` DPI y sensor (56 bytes, checksum suma BE en 50–51), `05` luces
  y temporizadores, `06` tasa de sondeo, `08` asignación de botones (59 bytes),
  `09` macros (3 páginas de 64 bytes al escribir, 131 al leer), `0A0` permiso
  de lectura. Antes de leer hay que pedir permiso con
  `A0 <reporte> <largo> 00 <parámetro> 00 00 00`.
- El permiso lo concede el dongle, pero los datos los prepara el mouse por
  radio: si está apagado, dormido o en Bluetooth, el dongle contesta con el
  búfer viejo y hay que reintentar esperando cada vez más.
- El largo «de fábrica» (byte 1 de cada paquete) **no** es el largo real: el
  descriptor HID limita la transferencia (52/13/9/59/131/8 bytes). Hay que
  enviar el tramo corto o el endpoint se traba.
- **Nunca leer ni escribir el reporte `10`**: graba un flag y reinicia el mouse
  en modo bootloader. Este programa no lo toca.
- Las macros se escriben como el programa oficial (checksum big-endian en la
  página 2), pero el firmware las lee con otro checksum (little-endian en el
  byte 129): es una incoherencia documentada del firmware; por eso la
  verificación compara los campos guardados, no el checksum de lectura.

### Advertencias del mouse

- **Probado a nivel de protocolo** contra los vectores por defecto que escribe el
  programa oficial (tests con «vectores dorados»), pero **sin hardware X11 a mano
  en este desarrollo**: si algo no cuadra, abre un *issue* con lo que dice el
  estado del programa.
- Si la lectura falla por dongle, usa **Guardar diagnóstico…** (pestaña Respaldo):
  el archivo `diagnostico-x11.txt` guarda los bytes crudos que contesta el dongle
  y sirve para investigarlo.
- **Solo el X11** (id de modelo `0x55`). El software oficial también configura
  X11PRO, X11SE y otros 15 modelos con este mismo protocolo, pero sus sensores y
  valores cambian: si el programa detecta otro id, avisa y funciona *bajo tu
  propio riesgo*.
- La batería la reporta el propio mouse de vez en cuando; justo tras conectar
  puede decir «100 %» una vez (comportamiento documentado del firmware).
- Proyecto independiente, sin relación con Attack Shark ni con Redragon
  (ver [licencia](LICENSE)).

## Problemas comunes

**«El programa abre y se cierra solo».** Esto pasaba con la versión que
instalaba el icono de la bandeja: la llamada de Windows que intercepta sus
clics se hacía sin la firma correcta y, en Windows de 64 bits, la mitad del
puntero de la ventana se perdía por el camino; la ventana moría en cuanto
Windows le mandaba el primer mensaje. Ya está corregido. Si algún día vuelve
a cerrarse, ahora el programa deja la causa escrita en **`error.log`** (junto
al `.bat` y en `%APPDATA%\yama-control`) y abre una ventana con el error:
comparte ese archivo y se puede arreglar.

**«El efecto se llama así pero mi teclado hace otra cosa».** Cada teclado de esta familia
(el chip EVision, USB `320F:5000`) trae su propio firmware y la tabla genérica de
efectos no siempre coincide. En la pestaña **Iluminación**, **Ajustar nombres…** te deja
ver el código crudo de cada efecto, probarlo en el teclado, leer el efecto activo y
renombrarlo (queda en este PC). Truco: cambia el efecto desde el propio teclado con sus
combinaciones de teclas y pulsa **Leer el efecto activo del teclado** para descubrir qué
código es.

**«No pude leer el reporte 0x04 (…la respuesta no correspondía a lo pedido)» en el mouse.**
El dongle está respondiendo, pero detrás no hay datos del mouse. Revisa en orden:

1. **Mueve o haz un clic con el mouse** (si estaba dormido, despierta) y pulsa
   «Leer del mouse» de nuevo: ahora reintenta solo, esperando cada vez más.
2. El interruptor de abajo del mouse debe estar en **2.4 GHz**, no en Bluetooth.
   En Bluetooth el dongle queda huérfano y contesta cualquier cosa.
3. Desconecta y reconecta el dongle, y apaga/enciende el mouse (re-empareja).
4. Prueba con el **cable** para comparar.
5. Si sigue igual, **Guardar diagnóstico…** (pestaña Respaldo) y comparte el
   archivo `diagnostico-x11.txt`: ahí se ven los bytes crudos que contesta.

**¿Y las luces al ritmo de la música?** No, y es por diseño del teclado: su chip
(EVision) no tiene modo «directo» — cada color que se le manda se graba en una
memoria permanente con ciclos de escritura limitados, así que animar teclas desde
el PC sería fundirla en horas. iCUE puede hacerlo porque los teclados de Corsair
reciben los colores en vivo sin grabarlos. En el mouse pasa lo mismo: toda su
configuración se guarda en su flash. Por eso las **secciones** animan en la vista
previa y el teclado recibe solo su foto estática (una escritura por «Aplicar»).

**La rueda de volumen no hace nada.** La rueda no depende de este programa: el teclado manda
las teclas estándar de subir y bajar volumen. Si Windows no reacciona, casi siempre hay otro
programa capturando las teclas de volumen:

- **Voicemeeter**: en *Menu → Shortcut Key (Hook)* desmarca **Hook Volume Keys**. Con esa
  opción activa, la rueda mueve el nivel de Voicemeeter en vez del volumen de Windows.
- **Discord** u otros programas con atajos globales: prueba cerrándolos.

Para confirmarlo, cierra esos programas y gira la rueda: debería aparecer el indicador de
volumen de Windows.

**«No encontré el Redragon Yama».** Revisa que el teclado esté conectado y que el programa de
Redragon esté cerrado, también desde el área de notificaciones junto al reloj.

## Advertencias

- **Probado solo con el Redragon K550RGB-1 (Yama).** Otros teclados de distintas marcas usan el
  mismo identificador USB `320F:5000`, pero pueden tener otra disposición interna. Con ellos el
  programa podría asignar mal las teclas G. Si lo pruebas con otro modelo, **guarda un respaldo antes**.
- El teclado guarda los colores en una memoria permanente que soporta una cantidad limitada de
  grabaciones, normalmente miles. Usarlo normalmente, incluso aplicando decenas de veces al día,
  no es un problema. Por la misma razón el programa no anima colores por tecla desde el PC.
- Proyecto independiente, **sin relación con Redragon**. Se usa bajo tu propio riesgo (ver [licencia](LICENSE)).

## Cómo funciona (protocolo)

Descifrado desde el ejecutable oficial (`Redragon K550RGB-1 Keyboard.exe`, 2022) y verificado en
el teclado. El detalle está en [`yama/device.py`](yama/device.py) y [`yama/macros.py`](yama/macros.py).

- USB `320F:5000`, colección HID vendor `0xFF1C/0x92`, paquetes de 64 bytes con report id `0x04`
  y checksum de 16 bits en los bytes 1–2.
- Comandos: `01` inicio, `02` fin, `03` capacidades, `05/06` leer o escribir la iluminación
  (bloques de `0x2A` por perfil), `07/08` mapa de teclas (`0x200` por perfil), `09/0A` macros,
  `10/11` colores por tecla (`0x200` por perfil, en orden **G, R, B**).
- Espacio para macros: byte 11 de las capacidades × 128. En el Yama son 3.072 bytes.
- Una tecla G con macro se guarda como `05 01 <índice>`. La de fábrica es `06 cc cc`, con `cc = 0x11 + n`.
- Los eventos de macro necesitan al menos 10 ms de espera. Con 0 ms el teclado se salta el evento.

Es la familia de chip que [OpenRGB](https://openrgb.org) llama «EVision». De su tabla sale qué
parámetros usa cada efecto.

El protocolo del mouse X11 está documentado en
[la sección del mouse](#mouse-attack-shark-x11) y en [`x11/device.py`](x11/device.py).
Agradecimientos a los proyectos libres que lo descifraron antes:
[attack-shark-x11-driver](https://github.com/HarukaYamamoto0/attack-shark-x11-driver),
[ATKsoft](https://github.com/grivia0/ATKsoft) y
[Attack-Shark-R1-Linux](https://github.com/ThachRC/Attack-Shark-R1-Linux)
(controlador libre de Linux para el X11/R1, de donde salió la confirmación de la
firma del reporte de batería `03 55 40 01 <porcentaje>` y la idea de leerlo con
reintentos apenas conecta).

## Desarrollo

```bash
.venv\Scripts\python -m pytest
```

Las pruebas viven con su aparato: **`yama/tests/`** (teclado) y **`x11/tests/`**
(mouse), y cada carpeta se puede probar sola (`python -m pytest yama`). Las del
mouse (`x11/tests/test_x11.py`) corren en cualquier sistema, sin hardware
conectado. Las de macros de texto (`yama/tests/test_editing.py`) necesitan
Windows.
