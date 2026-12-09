"""Distribución Español Latinoamérica (ISO) del Yama y su mapa de LEDs.

Índices de LED verificados en el teclado: Esc=0, F7=7, Inicio=36,
la tecla } (junto al Enter)=75 y la tecla < > (junto al Shift)=85.
Las teclas G1–G12 no tienen LED RGB propio.

Cada tecla: (etiqueta, x, y, ancho, alto, [leds]) en unidades de tecla.
"""
import json

from .theme import APP_DIR

KEYS = [
    # fila de funciones
    ("Esc", 0, 0, 1, 1, [0]),
    ("F1", 2, 0, 1, 1, [1]), ("F2", 3, 0, 1, 1, [2]), ("F3", 4, 0, 1, 1, [3]), ("F4", 5, 0, 1, 1, [4]),
    ("F5", 6.5, 0, 1, 1, [5]), ("F6", 7.5, 0, 1, 1, [6]), ("F7", 8.5, 0, 1, 1, [7]), ("F8", 9.5, 0, 1, 1, [8]),
    ("F9", 11, 0, 1, 1, [9]), ("F10", 12, 0, 1, 1, [10]), ("F11", 13, 0, 1, 1, [11]), ("F12", 14, 0, 1, 1, [12]),
    ("Impr\nPant", 15.25, 0, 1, 1, [14]), ("Bloq\nDes", 16.25, 0, 1, 1, [15]), ("Pausa", 17.25, 0, 1, 1, [16]),
    # números
    ("|\n°", 0, 1.25, 1, 1, [21]),
    ("1\n!", 1, 1.25, 1, 1, [22]), ("2\n\"", 2, 1.25, 1, 1, [23]), ("3\n#", 3, 1.25, 1, 1, [24]),
    ("4\n$", 4, 1.25, 1, 1, [25]), ("5\n%", 5, 1.25, 1, 1, [26]), ("6\n&", 6, 1.25, 1, 1, [27]),
    ("7\n/", 7, 1.25, 1, 1, [28]), ("8\n(", 8, 1.25, 1, 1, [29]), ("9\n)", 9, 1.25, 1, 1, [30]),
    ("0\n=", 10, 1.25, 1, 1, [31]), ("'\n?", 11, 1.25, 1, 1, [32]), ("¿\n¡", 12, 1.25, 1, 1, [33]),
    ("Retroceso", 13, 1.25, 2, 1, [34]),
    ("Insert", 15.25, 1.25, 1, 1, [35]), ("Inicio", 16.25, 1.25, 1, 1, [36]), ("RePág", 17.25, 1.25, 1, 1, [37]),
    ("Bloq\nNum", 18.5, 1.25, 1, 1, [38]), ("/", 19.5, 1.25, 1, 1, [39]), ("*", 20.5, 1.25, 1, 1, [40]),
    ("-", 21.5, 1.25, 1, 1, [41]),
    # QWERTY
    ("Tab", 0, 2.25, 1.5, 1, [42]),
    ("Q", 1.5, 2.25, 1, 1, [43]), ("W", 2.5, 2.25, 1, 1, [44]), ("E", 3.5, 2.25, 1, 1, [45]),
    ("R", 4.5, 2.25, 1, 1, [46]), ("T", 5.5, 2.25, 1, 1, [47]), ("Y", 6.5, 2.25, 1, 1, [48]),
    ("U", 7.5, 2.25, 1, 1, [49]), ("I", 8.5, 2.25, 1, 1, [50]), ("O", 9.5, 2.25, 1, 1, [51]),
    ("P", 10.5, 2.25, 1, 1, [52]), ("´\n¨", 11.5, 2.25, 1, 1, [53]), ("+\n*", 12.5, 2.25, 1, 1, [54]),
    ("Enter", 13.75, 2.25, 1.25, 2, [55, 76]),
    ("Supr", 15.25, 2.25, 1, 1, [56]), ("Fin", 16.25, 2.25, 1, 1, [57]), ("AvPág", 17.25, 2.25, 1, 1, [58]),
    ("7", 18.5, 2.25, 1, 1, [59]), ("8", 19.5, 2.25, 1, 1, [60]), ("9", 20.5, 2.25, 1, 1, [61]),
    ("+", 21.5, 2.25, 1, 2, [62]),
    # ASDF
    ("BloqMayús", 0, 3.25, 1.75, 1, [63]),
    ("A", 1.75, 3.25, 1, 1, [64]), ("S", 2.75, 3.25, 1, 1, [65]), ("D", 3.75, 3.25, 1, 1, [66]),
    ("F", 4.75, 3.25, 1, 1, [67]), ("G", 5.75, 3.25, 1, 1, [68]), ("H", 6.75, 3.25, 1, 1, [69]),
    ("J", 7.75, 3.25, 1, 1, [70]), ("K", 8.75, 3.25, 1, 1, [71]), ("L", 9.75, 3.25, 1, 1, [72]),
    ("Ñ", 10.75, 3.25, 1, 1, [73]), ("{\n[", 11.75, 3.25, 1, 1, [74]), ("}\n]", 12.75, 3.25, 1, 1, [75]),
    ("4", 18.5, 3.25, 1, 1, [80]), ("5", 19.5, 3.25, 1, 1, [81]), ("6", 20.5, 3.25, 1, 1, [82]),
    # ZXCV
    ("Shift", 0, 4.25, 1.25, 1, [84]), ("<\n>", 1.25, 4.25, 1, 1, [85]),
    ("Z", 2.25, 4.25, 1, 1, [86]), ("X", 3.25, 4.25, 1, 1, [87]), ("C", 4.25, 4.25, 1, 1, [88]),
    ("V", 5.25, 4.25, 1, 1, [89]), ("B", 6.25, 4.25, 1, 1, [90]), ("N", 7.25, 4.25, 1, 1, [91]),
    ("M", 8.25, 4.25, 1, 1, [92]), (",\n;", 9.25, 4.25, 1, 1, [93]), (".\n:", 10.25, 4.25, 1, 1, [94]),
    ("-\n_", 11.25, 4.25, 1, 1, [95]), ("Shift", 12.25, 4.25, 2.75, 1, [97]),
    ("↑", 16.25, 4.25, 1, 1, [99]),
    ("1", 18.5, 4.25, 1, 1, [101]), ("2", 19.5, 4.25, 1, 1, [102]), ("3", 20.5, 4.25, 1, 1, [103]),
    ("Intro", 21.5, 4.25, 1, 2, [104]),
    # fila inferior
    ("Ctrl", 0, 5.25, 1.25, 1, [105]), ("Win", 1.25, 5.25, 1.25, 1, [106]), ("Alt", 2.5, 5.25, 1.25, 1, [107]),
    ("", 3.75, 5.25, 6.25, 1, [108]),
    ("AltGr", 10, 5.25, 1.25, 1, [109]), ("Fn", 11.25, 5.25, 1.25, 1, [110]),
    ("Menú", 12.5, 5.25, 1.25, 1, [111]), ("Ctrl", 13.75, 5.25, 1.25, 1, [113]),
    ("←", 15.25, 5.25, 1, 1, [119]), ("↓", 16.25, 5.25, 1, 1, [120]), ("→", 17.25, 5.25, 1, 1, [121]),
    ("0", 18.5, 5.25, 2, 1, [123]), (".", 20.5, 5.25, 1, 1, [124]),
]

WIDTH_UNITS = 22.5
HEIGHT_UNITS = 6.25

# Grupos para pintar de una vez (índices de LED)
GROUPS = {
    "WASD": [44, 64, 65, 66],
    "Flechas": [99, 119, 120, 121],
    "Letras": list(range(43, 53)) + list(range(64, 74)) + list(range(86, 93)),
    "Números": list(range(22, 32)),
    "F1–F12": list(range(1, 13)),
    "Numérico": [38, 39, 40, 41, 59, 60, 61, 62, 80, 81, 82, 101, 102, 103, 104, 123, 124],
    "Navegación": [14, 15, 16, 35, 36, 37, 56, 57, 58],
    "Especiales": [0, 34, 42, 55, 63, 76, 84, 97, 105, 106, 107, 109, 110, 111, 113],
}
ALL_LEDS = sorted({led for *_, leds in KEYS for led in leds})

# --- grupos personalizados (grupos.json) ---------------------------------
# Los grupos que guarda el buscador de LEDs ocultos (p. ej. «Multimedia»)
# viven en APP_DIR/grupos.json y se suman a GROUPS al arrancar, así se
# pintan como WASD o el Numérico en todas las ventanas.
EXTRA_GROUPS_FILE = APP_DIR / "grupos.json"
LED_SLOTS = 144              # ranuras de LED del teclado (device.LED_COUNT)


def _leds_validos(leds):
    return [l for l in leds if isinstance(l, int) and 0 <= l < LED_SLOTS]


def guardar_grupo(nombre: str, leds):
    """Guarda un grupo de LEDs personalizado y lo suma a GROUPS ya mismo."""
    data = {}
    try:
        leido = json.loads(EXTRA_GROUPS_FILE.read_text(encoding="utf-8"))
        if isinstance(leido, dict):
            data = leido
    except (OSError, ValueError):
        pass
    nombre = str(nombre).strip()
    validos = sorted(set(_leds_validos(leds)))
    if not nombre or not validos:
        return
    data[nombre] = validos
    EXTRA_GROUPS_FILE.parent.mkdir(parents=True, exist_ok=True)
    EXTRA_GROUPS_FILE.write_text(json.dumps(data, indent=1, ensure_ascii=False),
                                 encoding="utf-8")
    GROUPS[nombre] = validos


def cargar_grupos_extra():
    """Suma a GROUPS los grupos guardados en grupos.json (si hay)."""
    try:
        data = json.loads(EXTRA_GROUPS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    for nombre, leds in data.items():
        if isinstance(nombre, str) and nombre.strip() and isinstance(leds, list):
            validos = _leds_validos(leds)
            if validos:
                GROUPS[nombre.strip()] = validos

# Teclas G en el mapa de teclas (no en los LEDs). Columna-mayor, 8 filas por
# columna; las G están en la fila 7 alternando G1, G7, G2, G8, ...
# Valor de fábrica: 06 cc cc con cc = 0x11 + n (reproduce la macro grabada con Rec).
G_KEY_INDEX = {}
for col in range(12):
    n = col // 2 + 1 if col % 2 == 0 else col // 2 + 7
    G_KEY_INDEX[n] = col * 8 + 7


def g_default_entry(n: int) -> bytes:
    code = 0x11 + n
    return bytes((0x06, code, code))


def g_macro_entry(macro_index: int) -> bytes:
    return bytes((0x05, 0x01, macro_index))
