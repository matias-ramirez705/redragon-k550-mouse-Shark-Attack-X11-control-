"""Comunicación USB con el mouse Attack Shark X11 (VID 1D57).

El X11 se configura por *feature reports* de HID en la colección de
comandos (interfaz 2, usage page 0x0B). Los eventos (batería y avisos)
llegan por la colección 0x0A del mismo interfaz.

Identificadores USB:
    1D57:FA55   modo cable (cargando)
    1D57:FA60   dongle 2.4 GHz
    1D57:FA65   dongle 2.4 GHz (variante; aparece en el programa oficial)

Protocolo (documentado por la comunidad a partir de capturas del
programa oficial y verificado de forma cruzada con dos controladores
libres; ver README):
    - Escribir: SET_REPORT "feature" con el report id en el byte 0.
      Cada reporte lleva su propio checksum (ver cada armador).
    - Leer: hace falta pedir permiso antes con el reporte 0xA0:
        SET_FEATURE  a0 <rid> <largo declarado> 00 <parámetro> 00 00 00
        esperar 0.25 s (por dongle conviene más; ver GRANT_STEPS)
        GET_FEATURE  a0   -> byte 1 == 0x01 significa permiso concedido
        GET_FEATURE  <rid>   -> el reporte pedido
      El permiso vale para UNA lectura, y el búfer del dongle solo se
      rellena cuando el mouse (al otro lado del 2.4 GHz) lo confirma.
      El byte 1 de la respuesta repite "largo declarado + 2"; cualquier
      otra cosa es una respuesta vieja o arbitraria: señal de que el
      permiso no llegó al mouse (apagado, dormido, en Bluetooth o
      desemparejado).
    - Después de escribir, el mouse ecoa lo escrito en el mismo reporte:
      se verifica leyendo de vuelta y comparando (el byte 1 no coincide
      a propósito).

Ojo: el byte 1 de cada paquete es un largo "de fábrica" (p. ej. 0x38
para el DPI) que NO es el largo real de la transferencia: el descriptor
HID del mouse la limita (52 bytes para 0x04, 13 para 0x05, 9 para 0x06,
8 para 0xA0). Enviar el búfer completo hace que el endpoint de control
se trabe, así que aquí se trunca al enviar y se rellena con ceros al
recibir.

NUNCA leer ni escribir el reporte 0x10: graba un flag de bootloader y
reinicia el mouse en modo recuperación (Beken). Este módulo no lo usa.

Además del DPI (04), luces (05) y sondeo (06), este módulo implementa los
reportes 08 (asignación de botones) y 09 (macros): el X11 guarda macros
con demoras por evento en su propia memoria y las reproduce sin la
computadora.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

# hidapi se importa al abrir el mouse, así los codecs se pueden usar y
# probar sin tener el teclado ni la librería instalados.

VID = 0x1D57
PIDS = {
    0xFA55: "cable (cargando)",
    0xFA60: "dongle 2.4 GHz",
    0xFA65: "dongle 2.4 GHz (variante)",
}

DEVICE_ID_X11 = 0x55          # id de modelo que reporta en los eventos
USAGE_PAGE_CMD = 0x0B         # colección de comandos
USAGE_PAGE_EVENTS = 0x0A      # colección de eventos

# --- report ids ------------------------------------------------------------
RID_DPI = 0x04
RID_LIGHT = 0x05
RID_POLL = 0x06
RID_BUTTONS = 0x08            # asignación de los botones
RID_MACRO = 0x09              # macros con demoras por evento
RID_READ = 0xA0               # permiso de lectura

# Largo "de fábrica" (byte 1 del paquete y tamaño del búfer al armar).
DPI_LENGTH = 0x38             # 56
LIGHT_LENGTH = 0x0F           # 15
POLL_LENGTH = 0x09            # 9
BUTTONS_LENGTH = 0x3B         # 59
MACRO_PAGE_LENGTH = 0x40      # 64: cada una de las 3 páginas de escritura
MACRO_LENGTH = 0x83           # 131: la respuesta de lectura de una macro
GRANT_LENGTH = 0x08           # 8

# Largo real de la transferencia según el descriptor HID del dongle.
TRANSFER = {RID_DPI: 52, RID_LIGHT: 13, RID_POLL: 9, RID_BUTTONS: 59,
            RID_MACRO: 131, RID_READ: 8}

# Largo que hay que "declarar" en el permiso 0xA0 para poder leer.
READ_GRANT_LENGTH = {RID_DPI: DPI_LENGTH, RID_LIGHT: LIGHT_LENGTH,
                     RID_POLL: POLL_LENGTH, RID_BUTTONS: BUTTONS_LENGTH,
                     RID_MACRO: MACRO_LENGTH}

# El permiso se concede en el dongle, pero los datos los prepara el mouse
# por radio: por dongle conviene reintentar esperando cada vez más.
GRANT_STEPS = (0.25, 0.4, 0.6, 0.9)
GRANT_GRANTED = 0x01
ATTEMPTS = 3
WRITE_GAP = 0.05              # s entre páginas seguidas (no ahogar al radio)

# --- DPI --------------------------------------------------------------------
# Tabla de sensibilidades del sensor PixArt PAW3311 del X11. Una etapa se
# guarda como byte X + byte Y:
#   Y = 0   -> X es índice en esta tabla, DPI = índice*50 + 50 (pasos de 50)
#   Y = 1   -> X es índice en esta tabla, DPI = índice*100 + 100 (pasos de 100)
#   Y >= 2  -> índice combinado X | (Y << 8) para el rango 10100+
# y un flag "doble" por etapa multiplica el resultado por 2: así se llega
# a los DPI por encima de 10000. La cola de la tabla se repite (0xEB pasa
# a 0x76...): es genuina del sensor, no un error de copia.
DPI_3311 = (
    0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0E, 0x0F, 0x10, 0x11, 0x12,
    0x13, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0x20, 0x22, 0x23, 0x24, 0x25,
    0x26, 0x27, 0x29, 0x2A, 0x2B, 0x2C, 0x2D, 0x2F, 0x30, 0x31, 0x32, 0x33, 0x34, 0x36, 0x37, 0x38,
    0x39, 0x3A, 0x3B, 0x3D, 0x3E, 0x3F, 0x40, 0x41, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x4A, 0x4B,
    0x4C, 0x4D, 0x4E, 0x4F, 0x51, 0x52, 0x53, 0x54, 0x55, 0x57, 0x58, 0x59, 0x5A, 0x5B, 0x5C, 0x5E,
    0x5F, 0x60, 0x61, 0x62, 0x63, 0x65, 0x66, 0x67, 0x68, 0x69, 0x6B, 0x6C, 0x6D, 0x6E, 0x6F, 0x70,
    0x72, 0x73, 0x74, 0x75, 0x76, 0x77, 0x79, 0x7A, 0x7B, 0x7C, 0x7D, 0x7F, 0x80, 0x81, 0x82, 0x83,
    0x84, 0x86, 0x87, 0x88, 0x89, 0x8A, 0x8B, 0x8D, 0x8E, 0x8F, 0x90, 0x91, 0x93, 0x94, 0x95, 0x96,
    0x97, 0x98, 0x9A, 0x9B, 0x9C, 0x9D, 0x9E, 0x9F, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA7, 0xA8, 0xA9,
    0xAA, 0xAB, 0xAC, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3, 0xB5, 0xB6, 0xB7, 0xB8, 0xB9, 0xBB, 0xBC,
    0xBD, 0xBE, 0xBF, 0xC0, 0xC2, 0xC3, 0xC4, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCC, 0xCD, 0xCF,
    0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD6, 0xD7, 0xD8, 0xD9, 0xDA, 0xDB, 0xDD, 0xDE, 0xDF, 0xE0, 0xE1,
    0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xEA, 0xEB, 0x76, 0x77, 0x79, 0x7A, 0x7B, 0x7C, 0x7D, 0x7F,
    0x80, 0x81, 0x82, 0x83, 0x84, 0x86, 0x87, 0x88, 0x89, 0x8A, 0x8B, 0x8D,
)

DPI_MIN, DPI_MAX = 50, 26000
DPI_MAGIC = 20100            # valor que el firmware trata como constante mágica

DPI_STAGES = 8
DPI_X_OFFSET = 8
DPI_Y_OFFSET = 16
DPI_DOUBLE_MASK_OFFSET = 6
DPI_TRIPLE_MASK_OFFSET = 7
DPI_STAGE_INDEX_OFFSET = 24
DPI_COLOR_OFFSET = 25
DPI_INDICATOR_OFFSET = 49
DPI_CHECKSUM_OFFSET = 50

# Indicador al cambiar de etapa (byte 49): la animación de confirmación
# con el color de la etapa nueva. El programa oficial guarda 2.
IND_NONE, IND_BLINK, IND_FLASH = 0, 1, 2

# --- tasa de sondeo -----------------------------------------------------------
# byte 3 del reporte 0x06; el byte 4 es su complemento a uno.
POLL_BY_BYTE = {0x08: 125, 0x04: 250, 0x02: 500, 0x01: 1000}
BYTE_BY_POLL = {hz: b for b, hz in POLL_BY_BYTE.items()}

# --- luces y energía ----------------------------------------------------------
LIGHT_MODES = [
    (0x00, "Apagado"),
    (0x01, "Fijo"),
    (0x02, "Respiración"),
    (0x03, "Neón (ciclo de colores)"),
    (0x04, "Respiración multicolor"),
    (0x05, "Fijo con el color de la etapa DPI"),
    (0x06, "Respiración con el color de la etapa DPI"),
]
MODE_BY_VALUE = {v: n for v, n in LIGHT_MODES}

SLEEP_CHOICES = [i / 2 for i in range(1, 61)]        # 0.5 .. 30 min
DEBOUNCE_CHOICES = tuple(range(4, 52, 2))            # 4 .. 50 ms
LIGHT_MODE_OFFSET = 3
LIGHT_DEEP_LED_OFFSET = 4
LIGHT_DEEP_BRIGHT_OFFSET = 5
LIGHT_RGB_OFFSET = 6
LIGHT_SLEEP_OFFSET = 9
LIGHT_DEBOUNCE_OFFSET = 10
LIGHT_CHECKSUM_OFFSET = 11


def checksum16(buf, start, end):
    """Suma de 16 bits de buf[start:end], como la firma el firmware."""
    return sum(buf[start:end]) & 0xFFFF


def _be16(buf, offset, value):
    buf[offset] = (value >> 8) & 0xFF
    buf[offset + 1] = value & 0xFF


def dpi_to_bytes(dpi):
    """Codifica un DPI para el PAW3311 como (X, Y, es_doble).

    0 es el centinela de "etapa sin usar" y codifica a (0, 0, False).
    """
    value = int(dpi)
    if value <= 0:
        return 0x00, 0x00, False
    value = max(DPI_MIN, min(value, DPI_MAX))
    if value == DPI_MAGIC:
        return 0xEB, 0x01, True
    is_double = False
    target = value
    if value > 10000:
        target = (value + 1) // 2       # el firmware redondea valor/2
        is_double = True
    if target > 22000:                  # rango extendido de la tabla
        combined = 199 + (target - 10100) // 100
        return combined & 0xFF, (combined >> 8) & 0xFF, is_double
    if target > 5000 and target % 100 == 0:
        return DPI_3311[target // 100 - 1], 0x01, is_double
    return DPI_3311[(target - 50) // 50], 0x00, is_double


def bytes_to_dpi(x, y, is_double):
    """Decodifica (X, Y, es_doble) de vuelta a DPI."""
    if x == 0 and y == 0:
        return 0
    if y == 0:
        index = DPI_3311.index(x) if x in DPI_3311 else -1
        value = index * 50 + 50 if index >= 0 else DPI_MIN
    elif y == 1:
        index = DPI_3311.index(x) if x in DPI_3311 else -1
        value = index * 100 + 100 if index >= 0 else 100
    else:
        value = 10100 + (((y << 8) | x) - 199) * 100
    if is_double:
        if x == 0xEB:
            return DPI_MAGIC
        value *= 2
    return min(value, DPI_MAX)


def sleep_minutes(byte):
    """Byte 9 del reporte de luces -> minutos (índice 1-based de la tabla)."""
    return byte / 2 if 1 <= byte <= 60 else 0.5


# --- configuraciones ----------------------------------------------------------


@dataclass
class DpiConfig:
    """Reporte 0x04: etapas DPI, colores, sensores."""
    dpi: list = field(default_factory=lambda: [800, 1600, 2400, 3200, 5000, 22000, 0, 0])
    colors: list = field(default_factory=lambda: [
        (0xFF, 0x00, 0x00), (0x00, 0xFF, 0x00), (0x00, 0x00, 0xFF), (0xFF, 0xFF, 0x00),
        (0x00, 0xFF, 0xFF), (0xFF, 0x00, 0xFF), (0xFF, 0x40, 0x00), (0xFF, 0xFF, 0xFF),
    ])
    active_mask: int = 0x3F
    current_stage: int = 2
    indicator: int = IND_FLASH
    angle_snap: bool = False
    ripple_control: bool = True
    motion_sync: bool = False          # el X11 no lo admite; se manda por compatibilidad
    lift_off: int = 0                  # el X11 tampoco admite LOD configurable
    triple_mask: int = 0x20            # se conserva tal cual lo trae el mouse

    def stage_enabled(self, stage):
        return bool(self.active_mask & (1 << (stage - 1)))

    def set_stage_enabled(self, stage, enabled):
        bit = 1 << (stage - 1)
        self.active_mask = (self.active_mask | bit) if enabled else (self.active_mask & ~bit)

    def build(self):
        buf = bytearray(DPI_LENGTH)
        buf[0] = RID_DPI
        buf[1] = DPI_LENGTH
        buf[2] = 1                                   # perfil (el X11 tiene uno)
        buf[3] = ((self.lift_off & 0x0F) << 4) | (0x01 if self.angle_snap else 0x00)
        buf[4] = (0x10 if self.motion_sync else 0x00) | (0x01 if self.ripple_control else 0x00)
        buf[5] = self.active_mask & 0xFF
        double_mask = 0
        for i in range(DPI_STAGES):
            x, y, is_double = dpi_to_bytes(self.dpi[i])
            buf[DPI_X_OFFSET + i] = x
            buf[DPI_Y_OFFSET + i] = y
            if is_double:
                double_mask |= 1 << i
        buf[DPI_DOUBLE_MASK_OFFSET] = double_mask
        buf[DPI_TRIPLE_MASK_OFFSET] = self.triple_mask & 0xFF
        buf[DPI_STAGE_INDEX_OFFSET] = self.current_stage
        for i, (r, g, b) in enumerate(self.colors):
            base = DPI_COLOR_OFFSET + 3 * i
            buf[base:base + 3] = bytes((r & 0xFF, g & 0xFF, b & 0xFF))
        buf[DPI_INDICATOR_OFFSET] = self.indicator
        _be16(buf, DPI_CHECKSUM_OFFSET, checksum16(buf, 3, DPI_CHECKSUM_OFFSET))
        return buf

    @classmethod
    def parse(cls, buf, verify=True):
        raw = bytes(buf)
        if len(raw) < DPI_LENGTH:
            raw = raw + b"\x00" * (DPI_LENGTH - len(raw))
        if verify:
            expected = (raw[DPI_CHECKSUM_OFFSET] << 8) | raw[DPI_CHECKSUM_OFFSET + 1]
            actual = checksum16(raw, 3, DPI_CHECKSUM_OFFSET)
            if expected != actual:
                raise ProtocolError(
                    f"Checksum DPI inválido: {expected:#06x} != {actual:#06x}. "
                    "Vuelve a leer el mouse.")
        dpi, colors = [], []
        for i in range(DPI_STAGES):
            x = raw[DPI_X_OFFSET + i]
            y = raw[DPI_Y_OFFSET + i]
            is_double = bool(raw[DPI_DOUBLE_MASK_OFFSET] >> i & 1)
            dpi.append(bytes_to_dpi(x, y, is_double))
            base = DPI_COLOR_OFFSET + 3 * i
            colors.append((raw[base], raw[base + 1], raw[base + 2]))
        return cls(
            dpi=dpi,
            colors=colors,
            active_mask=raw[5],
            current_stage=raw[DPI_STAGE_INDEX_OFFSET],
            indicator=raw[DPI_INDICATOR_OFFSET],
            angle_snap=bool(raw[3] & 0x01),
            ripple_control=bool(raw[4] & 0x01),
            motion_sync=bool(raw[4] & 0x10),
            lift_off=raw[3] >> 4,
            triple_mask=raw[DPI_TRIPLE_MASK_OFFSET],
        )


@dataclass
class LightingConfig:
    """Reporte 0x05: LED, temporizadores y antirrebote."""
    mode: int = 0x00
    rgb: tuple = (0x00, 0xFF, 0x00)
    led_speed: int = 3            # 1 (lenta) .. 5 (rápida)
    brightness: int = 8            # 1 .. 8
    deep_sleep: int = 10          # 1 .. 60 min
    sleep: float = 0.5            # 0.5 .. 30 min
    debounce: int = 8              # 4 .. 50 ms, paso 2

    def build(self):
        buf = bytearray(LIGHT_LENGTH)
        buf[0] = RID_LIGHT
        buf[1] = LIGHT_LENGTH
        buf[2] = 1                                   # perfil
        buf[LIGHT_MODE_OFFSET] = (self.mode << 4) & 0xF0
        buf[LIGHT_DEEP_LED_OFFSET] = (self.deep_sleep & 0xF0) | (self.led_speed & 0x0F)
        buf[LIGHT_DEEP_BRIGHT_OFFSET] = ((self.deep_sleep & 0x0F) << 4) | (self.brightness & 0x0F)
        buf[LIGHT_RGB_OFFSET:LIGHT_RGB_OFFSET + 3] = bytes(self.rgb)
        buf[LIGHT_SLEEP_OFFSET] = int(round(self.sleep * 2))
        buf[LIGHT_DEBOUNCE_OFFSET] = self.debounce // 2
        _be16(buf, LIGHT_CHECKSUM_OFFSET, checksum16(buf, 3, LIGHT_CHECKSUM_OFFSET))
        return buf

    @classmethod
    def parse(cls, buf, verify=True):
        raw = bytes(buf)
        if len(raw) < LIGHT_LENGTH:
            raw = raw + b"\x00" * (LIGHT_LENGTH - len(raw))
        if verify:
            expected = (raw[LIGHT_CHECKSUM_OFFSET] << 8) | raw[LIGHT_CHECKSUM_OFFSET + 1]
            actual = checksum16(raw, 3, LIGHT_CHECKSUM_OFFSET)
            if expected != actual:
                raise ProtocolError(
                    f"Checksum de luces inválido: {expected:#06x} != {actual:#06x}. "
                    "Vuelve a leer el mouse.")
        return cls(
            mode=raw[LIGHT_MODE_OFFSET] >> 4,
            led_speed=raw[LIGHT_DEEP_LED_OFFSET] & 0x0F,
            brightness=raw[LIGHT_DEEP_BRIGHT_OFFSET] & 0x0F,
            deep_sleep=(raw[LIGHT_DEEP_LED_OFFSET] & 0xF0) | (raw[LIGHT_DEEP_BRIGHT_OFFSET] >> 4),
            rgb=(raw[LIGHT_RGB_OFFSET], raw[LIGHT_RGB_OFFSET + 1], raw[LIGHT_RGB_OFFSET + 2]),
            sleep=sleep_minutes(raw[LIGHT_SLEEP_OFFSET]),
            debounce=raw[LIGHT_DEBOUNCE_OFFSET] * 2,
        )


@dataclass
class PollingConfig:
    """Reporte 0x06: tasa de sondeo."""
    hz: int = 1000

    def build(self):
        if self.hz not in BYTE_BY_POLL:
            raise ValueError(f"Tasa de sondeo no admitida: {self.hz}")
        rate = BYTE_BY_POLL[self.hz]
        return bytes((RID_POLL, POLL_LENGTH, 1, rate, rate ^ 0xFF, 0, 0, 0, 0))

    @classmethod
    def parse(cls, buf):
        raw = bytes(buf)
        hz = POLL_BY_BYTE.get(raw[3])
        if hz is None:
            raise ProtocolError(f"Tasa de sondeo desconocida: 0x{raw[3]:02X}")
        return cls(hz=hz)


# --- botones (reporte 0x08) ----------------------------------------------------
#
# 18 ranuras de 3 bytes: <acción> <modificadores> <usage>. Los nombres de las
# ranuras dependen del firmware; estos son los del X11 documentados por la
# comunidad. La ranura 5 viene protegida en el programa oficial y no se toca.

BUTTON_SLOTS = 18
BUTTON_DATA_OFFSET = 3
BUTTON_CHECKSUM_READ = 57       # lectura: u16 big-endian
BUTTON_CHECKSUM_WRITE = 58      # escritura: un byte
PROTECTED_SLOTS = frozenset({1, 2, 3, 5})     # clics y ranura de solo lectura
EDITABLE_SLOTS = (4, 6, 7, 8, 17, 18)

SLOT_NAMES = {
    1: "Clic izquierdo", 2: "Clic derecho", 3: "Clic central (rueda)",
    4: "Botón lateral 1", 5: "Botón lateral 2 (solo lectura)",
    6: "Botón DPI", 7: "Adelante", 8: "Atrás",
    17: "Rueda arriba", 18: "Rueda abajo",
}
SLOT_NAMES.update({s: f"Ranura {s}" for s in range(9, 17)})

# Acciones de firmware. El usage lleva la tecla HID (acción «tecla») o el id
# de macro (acción «macro»); los modificadores solo aplican a teclas.
FIRMWARE_ACTIONS = [
    (0x01, "Deshabilitado"),
    (0x02, "Clic izquierdo"),
    (0x03, "Clic derecho"),
    (0x04, "Clic central"),
    (0x05, "Atrás"),
    (0x06, "Adelante"),
    (0x07, "Doble clic"),
    (0x08, "Ráfaga (fire)"),
    (0x09, "Rueda arriba"),
    (0x0A, "Rueda abajo"),
    (0x0D, "Ciclo de DPI"),
    (0x0E, "DPI siguiente"),
    (0x0F, "DPI anterior"),
    (0x10, "Easy-aim (bajar DPI al mantener)"),
    (0x11, "Tecla del teclado"),
    (0x12, "Macro del mouse"),
    (0x1A, "Silenciar"),
    (0x1B, "Subir volumen"),
    (0x1C, "Bajar volumen"),
    (0x20, "Navegador: adelante"),
    (0x21, "Navegador: atrás"),
    (0x25, "Navegador: inicio"),
]
ACTION_NAMES = dict(FIRMWARE_ACTIONS)
ACTION_BY_NAME = {n: v for v, n in FIRMWARE_ACTIONS}
ACTION_KEY = 0x11
ACTION_MACRO = 0x12

MOD_LCTRL, MOD_LSHIFT, MOD_LALT, MOD_LWIN = 0x01, 0x02, 0x04, 0x08
MOD_RCTRL, MOD_RSHIFT, MOD_RALT, MOD_RWIN = 0x10, 0x20, 0x40, 0x80
MOD_NAMES = {
    MOD_LCTRL: "Ctrl", MOD_LSHIFT: "Shift", MOD_LALT: "Alt", MOD_LWIN: "Win",
    MOD_RCTRL: "Ctrl der.", MOD_RSHIFT: "Shift der.", MOD_RALT: "AltGr", MOD_RWIN: "Win der.",
}


@dataclass
class ButtonSlot:
    """Una ranura: qué hace el botón y con qué."""
    action: int = 0x01
    modifiers: int = 0x00
    usage: int = 0x00

    def describe(self) -> str:
        if self.action == ACTION_KEY and self.usage:
            mods = [MOD_NAMES[m] for m in MOD_NAMES if m and self.modifiers & m]
            return " + ".join(mods + [KEY_NAMES.get(self.usage, f"tecla 0x{self.usage:02X}")])
        if self.action == ACTION_MACRO:
            return f"Macro #{self.usage}"
        return ACTION_NAMES.get(self.action, f"acción 0x{self.action:02X}")


@dataclass
class ButtonMap:
    """Reporte 0x08: la asignación de botones de un perfil."""
    profile: int = 1
    slots: list = field(default_factory=list)

    def __post_init__(self):
        if not self.slots:
            self.slots = [ButtonSlot() for _ in range(BUTTON_SLOTS)]
        self.slots = [s if isinstance(s, ButtonSlot) else ButtonSlot(*s) for s in self.slots]

    def build(self) -> bytes:
        buf = bytearray(BUTTONS_LENGTH)
        buf[0] = RID_BUTTONS
        buf[1] = BUTTONS_LENGTH
        buf[2] = self.profile
        for number, slot in enumerate(self.slots, start=1):
            off = BUTTON_DATA_OFFSET + 3 * (number - 1)
            buf[off], buf[off + 1], buf[off + 2] = slot.action, slot.modifiers, slot.usage
        buf[BUTTON_CHECKSUM_WRITE] = checksum16(buf, BUTTON_DATA_OFFSET, BUTTON_CHECKSUM_READ) & 0xFF
        return bytes(buf)

    @classmethod
    def parse(cls, buf, verify=True):
        raw = bytes(buf)
        if len(raw) < BUTTONS_LENGTH:
            raw = raw + b"\x00" * (BUTTONS_LENGTH - len(raw))
        if verify:
            actual = checksum16(raw, BUTTON_DATA_OFFSET, BUTTON_CHECKSUM_READ)
            found = (raw[BUTTON_CHECKSUM_READ] << 8) | raw[BUTTON_CHECKSUM_READ + 1]
            if found not in (actual, actual & 0xFF):
                raise ProtocolError(
                    f"Checksum de botones inválido: {found:#06x} != {actual:#06x}. "
                    "Vuelve a leer el mouse.")
        return cls(profile=raw[2], slots=[
            ButtonSlot(raw[BUTTON_DATA_OFFSET + 3 * i],
                      raw[BUTTON_DATA_OFFSET + 3 * i + 1],
                      raw[BUTTON_DATA_OFFSET + 3 * i + 2])
            for i in range(BUTTON_SLOTS)])


# --- macros (reporte 0x09) ------------------------------------------------------
#
# Una macro se escribe como 3 páginas de 64 bytes (id de macro, modo, color,
# repeticiones, nombre de 20 bytes UTF-8, 100 bytes de acciones y checksum)
# y se lee como un reporte de 131 bytes. Cada acción es un par
# <dirección|demora> <tecla o clic>, con la demora en pasos de 10 ms; si
# pasa de 1270 ms crece a 4 bytes (bloques de 200 ms + marca 0x03).
#
# Ojo: el escritor del programa oficial pone el checksum big-endian en la
# página 2 (bytes 10-11) sumando 125 bytes, y su propio lector espera uno
# little-endian en el byte 129 sumando 126: una macro escrita por nosotros
# se lee de vuelta con el checksum desplazado. Es una incoherencia del
# firmware (documentada por ambos controladores libres); por eso la
# verificación de escritura compara campos, no checksums.

MACRO_TYPES = [(0x00, "Bucle fijo (N veces)"),
               (0x01, "Hasta pulsar una tecla"),
               (0x02, "Mientras se mantiene")]
MACRO_TYPE_NAMES = dict(MACRO_TYPES)
MACRO_TYPE_BY_NAME = {n: v for v, n in MACRO_TYPES}
MACRO_TYPE_OFFSET = 3
MACRO_RGB_OFFSET = 4
MACRO_LOOP_OFFSET = 7
MACRO_NAME_OFFSET = 8
MACRO_NAME_LENGTH = 20
MACRO_COUNT_OFFSET = 28
MACRO_ACTIONS_OFFSET = 29
MACRO_ACTION_BYTES = 100
MACRO_READ_CHECKSUM = 129      # lectura: u16 little-endian sobre 3..128
MACRO_WRITE_CHECKSUM = 10      # página 2: big-endian sobre 125 bytes
MACRO_EXTENDED_FLAG = 0x03
MACRO_DELAY_MS_MAX = 50000
MACRO_DELAY_STEP = 10

# Códigos de clic dentro de las acciones de macro.
MOUSE_CODES = {
    0xF1: "Clic izquierdo", 0xF2: "Clic derecho", 0xF3: "Clic central",
    0xF4: "Clic atrás", 0xF5: "Clic adelante",
}
CODE_BY_CLICK = {name: code for code, name in MOUSE_CODES.items()}

# Teclas de uso frecuente (usage IDs HID). Las demoras van por evento.
KEY_NAMES = {
    0x04: "A", 0x05: "B", 0x06: "C", 0x07: "D", 0x08: "E", 0x09: "F", 0x0A: "G",
    0x0B: "H", 0x0C: "I", 0x0D: "J", 0x0E: "K", 0x0F: "L", 0x10: "M", 0x11: "N",
    0x12: "O", 0x13: "P", 0x14: "Q", 0x15: "R", 0x16: "S", 0x17: "T", 0x18: "U",
    0x19: "V", 0x1A: "W", 0x1B: "X", 0x1C: "Y", 0x1D: "Z",
    0x1E: "1", 0x1F: "2", 0x20: "3", 0x21: "4", 0x22: "5", 0x23: "6", 0x24: "7",
    0x25: "8", 0x26: "9", 0x27: "0",
    0x28: "Enter", 0x29: "Esc", 0x2A: "Retroceso", 0x2B: "Tab", 0x2C: "Espacio",
    0x2D: "' ?", 0x2E: "¿ ¡", 0x2F: "´ ¨", 0x30: "+ *", 0x31: "} ]", 0x32: "} ]",
    0x33: "Ñ", 0x34: "{ [", 0x35: "| °", 0x36: ", ;", 0x37: ". :", 0x38: "- _",
    0x39: "BloqMayús",
    0x3A: "F1", 0x3B: "F2", 0x3C: "F3", 0x3D: "F4", 0x3E: "F5", 0x3F: "F6",
    0x40: "F7", 0x41: "F8", 0x42: "F9", 0x43: "F10", 0x44: "F11", 0x45: "F12",
    0x46: "ImpPnt", 0x49: "Insert", 0x4A: "Inicio", 0x4B: "RePág", 0x4C: "Supr",
    0x4D: "Fin", 0x4E: "AvPág", 0x4F: "→", 0x50: "←", 0x51: "↓", 0x52: "↑",
    0x53: "BloqNum", 0x54: "Num /", 0x55: "Num *", 0x56: "Num -", 0x57: "Num +",
    0x58: "Num Intro", 0x59: "Num 1", 0x5A: "Num 2", 0x5B: "Num 3", 0x5C: "Num 4",
    0x5D: "Num 5", 0x5E: "Num 6", 0x5F: "Num 7", 0x60: "Num 8", 0x61: "Num 9",
    0x62: "Num 0", 0x63: "Num .", 0x64: "< >", 0x65: "Menú",
    0xE0: "Ctrl izq.", 0xE1: "Shift izq.", 0xE2: "Alt izq.", 0xE3: "Win izq.",
    0xE4: "Ctrl der.", 0xE5: "Shift der.", 0xE6: "AltGr", 0xE7: "Win der.",
}


@dataclass
class MacroAction:
    """Una pulsación o un suelto dentro de una macro.

    ``code`` es un usage ID de teclado o uno de los códigos de clic del
    mouse (0xF1-0xF5). ``delay_ms`` es la espera ANTES de este evento,
    en pasos de 10 ms.
    """
    code: int = 0x04
    down: bool = True
    delay_ms: int = 20

    def __post_init__(self):
        if not (0 <= self.delay_ms <= MACRO_DELAY_MS_MAX):
            raise ValueError(f"La demora debe estar entre 0 y {MACRO_DELAY_MS_MAX} ms.")
        if self.delay_ms % MACRO_DELAY_STEP:
            raise ValueError(f"La demora debe ser múltiplo de {MACRO_DELAY_STEP} ms.")

    def label(self) -> str:
        return KEY_NAMES.get(self.code) or MOUSE_CODES.get(self.code, f"tecla 0x{self.code:02X}")

    @property
    def wire(self) -> bytes:
        units = self.delay_ms // MACRO_DELAY_STEP
        flag = 0x00 if self.down else 0x80
        if units <= 0x7F:
            return bytes((flag | units, self.code))
        blocks, rest = divmod(self.delay_ms, 200)
        rest_units = rest // MACRO_DELAY_STEP
        return bytes((flag | rest_units, self.code, blocks, MACRO_EXTENDED_FLAG))

    @property
    def wire_length(self) -> int:
        return 4 if self.delay_ms // MACRO_DELAY_STEP > 0x7F else 2


def parse_macro_actions(pool) -> list:
    """Decodifica los 100 bytes de acciones de una macro."""
    raw = bytes(pool)
    actions, i = [], 0
    while i + 1 < len(raw):
        flag, code = raw[i], raw[i + 1]
        if not flag and not code:
            break
        delay = (flag & 0x7F) * MACRO_DELAY_STEP
        i += 2
        if i + 1 < len(raw) and raw[i + 1] == MACRO_EXTENDED_FLAG:
            delay += raw[i] * 200
            i += 2
        actions.append(MacroAction(code=code, down=not flag & 0x80, delay_ms=delay))
    return actions


def _fixed_utf8(text: str, length: int) -> bytes:
    encoded = str(text).encode("utf-8")[:length]
    while encoded:
        try:
            encoded.decode("utf-8")
            break
        except UnicodeDecodeError:
            encoded = encoded[:-1]
    return encoded.ljust(length, b"\x00")


@dataclass
class Macro:
    """Reporte 0x09: una macro guardada en el mouse."""
    id: int = 1
    macro_type: int = 0x00
    gun_rgb: tuple = (0x00, 0x40, 0x00)
    loop_times: int = 1
    name: str = ""
    actions: list = field(default_factory=list)

    def __post_init__(self):
        self.actions = [a if isinstance(a, MacroAction) else MacroAction(*a) for a in self.actions]

    @property
    def type_name(self) -> str:
        return MACRO_TYPE_NAMES.get(self.macro_type, f"modo {self.macro_type}")

    @property
    def action_count(self) -> int:
        """El campo «cantidad» del firmware: las extendidas valen 2."""
        return sum(a.wire_length // 2 for a in self.actions)

    def action_pool(self) -> bytes:
        pool = b"".join(a.wire for a in self.actions)
        if len(pool) > MACRO_ACTION_BYTES:
            raise ValueError(
                f"Las acciones ocupan {len(pool)} de {MACRO_ACTION_BYTES} bytes; "
                "acorta la macro o baja alguna demora a 1270 ms o menos.")
        return pool

    def total_ms(self) -> int:
        return sum(a.delay_ms for a in self.actions)

    def build_pages(self) -> list:
        """Las 3 páginas de 64 bytes que escriben la macro (como el oficial)."""
        pool = self.action_pool()
        pages = []
        for index in range(3):
            page = bytearray(MACRO_PAGE_LENGTH)
            page[0] = RID_MACRO
            page[1] = MACRO_PAGE_LENGTH
            page[2] = self.id
            page[3] = index
            pages.append(page)
        first = pages[0]
        first[MACRO_TYPE_OFFSET] = self.macro_type
        first[MACRO_RGB_OFFSET:MACRO_RGB_OFFSET + 3] = bytes(int(v) & 0xFF for v in self.gun_rgb)
        first[MACRO_LOOP_OFFSET] = max(1, min(self.loop_times, 255))
        first[MACRO_NAME_OFFSET:MACRO_NAME_OFFSET + MACRO_NAME_LENGTH] = _fixed_utf8(self.name, MACRO_NAME_LENGTH)
        first[MACRO_COUNT_OFFSET] = self.action_count
        first[30:64] = pool[:34].ljust(34, b"\x00")
        pages[1][4:64] = pool[34:94].ljust(60, b"\x00")
        pages[2][4:10] = pool[94:100].ljust(6, b"\x00")
        total = (sum(first[4:]) + sum(pages[1][4:]) + sum(pages[2][4:9])) & 0xFFFF
        pages[2][MACRO_WRITE_CHECKSUM] = (total >> 8) & 0xFF
        pages[2][MACRO_WRITE_CHECKSUM + 1] = total & 0xFF
        return [bytes(p) for p in pages]

    @classmethod
    def parse(cls, buf, verify=True):
        raw = bytes(buf)
        if len(raw) < MACRO_LENGTH:
            raw = raw + b"\x00" * (MACRO_LENGTH - len(raw))
        if verify:
            actual = checksum16(raw, 3, MACRO_READ_CHECKSUM)
            found = (raw[MACRO_READ_CHECKSUM] | (raw[MACRO_READ_CHECKSUM + 1] << 8),
                     (raw[MACRO_READ_CHECKSUM] << 8) | raw[MACRO_READ_CHECKSUM + 1])
            if actual not in found:
                raise ProtocolError(
                    f"Checksum de macro inválido: {found[0]:#06x}/{found[1]:#06x} "
                    f"!= {actual:#06x}. Vuelve a leer el mouse.")
        name = raw[MACRO_NAME_OFFSET:MACRO_NAME_OFFSET + MACRO_NAME_LENGTH].split(b"\x00", 1)[0]
        return cls(id=raw[2], macro_type=raw[MACRO_TYPE_OFFSET],
                   gun_rgb=(raw[MACRO_RGB_OFFSET], raw[MACRO_RGB_OFFSET + 1],
                            raw[MACRO_RGB_OFFSET + 2]),
                   loop_times=raw[MACRO_LOOP_OFFSET],
                   name=name.decode("utf-8", "replace"),
                   actions=parse_macro_actions(
                       raw[MACRO_ACTIONS_OFFSET:MACRO_ACTIONS_OFFSET + MACRO_ACTION_BYTES]))

    def matches(self, other: "Macro") -> bool:
        """Comparación tolerante para verificar lo que guardó el mouse."""
        if not isinstance(other, Macro):
            return False
        return (self.macro_type == other.macro_type
                and tuple(self.gun_rgb) == tuple(other.gun_rgb)
                and self.loop_times == other.loop_times
                and self.name[:MACRO_NAME_LENGTH] == other.name[:MACRO_NAME_LENGTH]
                and len(self.actions) == len(other.actions)
                and all(a.code == b.code and a.down == b.down and a.delay_ms == b.delay_ms
                        for a, b in zip(self.actions, other.actions)))


# --- eventos -------------------------------------------------------------------

BATTERY_NORMAL, BATTERY_FULL, BATTERY_CHARGING = 0x01, 0x02, 0x03
BATTERY_NAMES = {BATTERY_NORMAL: "normal", BATTERY_FULL: "cargada",
                 BATTERY_CHARGING: "cargando"}


@dataclass
class Event:
    kind: str            # "bateria" | "ack" | "desconocido"
    device_id: int       # byte 1: id de modelo (0x55 = X11)
    payload: tuple


def parse_event(data):
    """Un reporte de la colección de eventos (5 bytes) a algo legible."""
    data = bytes(data)
    if len(data) < 5 or data[0] != 0x03:
        return None
    code = data[2]
    if code in (0x40, 0x41):
        return Event("bateria", data[1], (data[3], data[4]))
    if code == 0x50:
        return Event("ack", data[1], (data[3], data[4]))
    return Event("desconocido", data[1], tuple(data[2:5]))


class MouseNotFound(Exception):
    pass


class ProtocolError(Exception):
    pass


class X11Mouse:
    """Conexión abierta con un Attack Shark X11 (o compatible).

    Abre dos colecciones del interfaz 2 del mismo USB: la de comandos
    (usage page 0x0B) para leer y escribir la configuración, y la de
    eventos (0x0A) para la batería. Úsalo como contexto:

        with X11Mouse() as mouse:
            print(mouse.read_battery())
    """

    def __init__(self):
        import hid
        self._cmd = None
        self._ev = None
        self.device_id = None
        self.pid = None
        self.last_battery = None     # (estado, porcentaje) del último evento conocido
        self.trace = []               # último intercambio crudo, para diagnóstico
        cmd_path, ev_path, pid = self._find()
        self.pid = pid
        self._cmd = hid.device()
        self._cmd.open_path(cmd_path)
        if ev_path:
            try:
                self._ev = hid.device()
                self._ev.open_path(ev_path)
                self._ev.set_nonblocking(True)
            except OSError:
                self._ev = None

    @staticmethod
    def _find():
        import hid
        cmd_path = ev_path = None
        pid = None
        for dev_pid in PIDS:
            for info in hid.enumerate(VID, dev_pid):
                usage_page = info.get("usage_page") or 0
                interface = info.get("interface_number", -1)
                if usage_page == USAGE_PAGE_CMD or (usage_page == 0 and interface == 2
                                                    and not cmd_path):
                    cmd_path, pid = info["path"], dev_pid
                elif usage_page == USAGE_PAGE_EVENTS:
                    ev_path, pid = info["path"], dev_pid
        if cmd_path is None:
            raise MouseNotFound(
                "No encontré el Attack Shark X11 (USB 1D57:FA55/FA60/FA65). "
                "¿Está encendido y conectado (dongle o cable)? Cierra el "
                "programa oficial de Attack Shark si está abierto."
            )
        return cmd_path, ev_path, pid

    def close(self):
        for dev in (self._cmd, self._ev):
            if dev is not None:
                try:
                    dev.close()
                except OSError:
                    pass
        self._cmd = self._ev = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # --- transporte ---------------------------------------------------------

    def _trace(self, kind, rid, data):
        """Guarda el último intercambio crudo, para el diagnóstico."""
        trace = getattr(self, "trace", None)
        if trace is not None:
            trace.append((kind, rid, bytes(data)))
            del trace[:-16]

    def _send(self, buf):
        """Envía un reporte con el largo real de la transferencia.

        Si el mouse está en modo cable y su descriptor admite otro largo,
        se reintenta con el largo completo del búfer.
        """
        raw = bytes(buf)
        rid = raw[0]
        for size in dict.fromkeys((TRANSFER.get(rid, len(raw)), len(raw))):
            frame = (raw[:size] + b"\x00" * size)[:size]
            try:
                self._trace("SET", rid, frame)
                self._cmd.send_feature_report(frame)
                return frame
            except (OSError, ValueError):
                continue
        raise ProtocolError(
            f"El mouse rechazó la escritura del reporte 0x{rid:02X}. "
            "¿Sigue encendido y cerca del dongle?")

    def _get(self, rid, size):
        """Lee un reporte; devuelve los bytes (con ceros si vino corto)."""
        for n in dict.fromkeys((size, size + 1, 64)):
            try:
                data = bytes(self._cmd.get_feature_report(rid, n))
                if data:
                    self._trace("GET", rid, data)
                    return data + b"\x00" * max(0, size - len(data))
            except (OSError, ValueError):
                continue
        raise ProtocolError(f"El mouse no entregó el reporte 0x{rid:02X}.")

    def read_report(self, rid, parameter=1, rounds=None):
        """Pide permiso de lectura (0xA0) y lee el reporte pedido.

        El permiso se concede en el dongle pero los datos los prepara el
        mouse por radio: si el mouse está apagado, dormido, en Bluetooth o
        desemparejado, el dongle contesta con el búfer viejo y el byte 1
        nunca es «largo declarado + 2». Por eso se reintenta esperando
        cada vez más (GRANT_STEPS) antes de darse por vencido. Con
        ``rounds`` se usa solo esa cantidad de reintentos (la verificación
        de una escritura usa menos, para no hacerla esperar tanto).
        """
        declared = READ_GRANT_LENGTH[rid]
        grant = bytes((RID_READ, rid, declared, 0x00, parameter, 0x00, 0x00, 0x00))
        codec = {RID_DPI: DPI_LENGTH, RID_LIGHT: LIGHT_LENGTH, RID_POLL: POLL_LENGTH,
                 RID_BUTTONS: BUTTONS_LENGTH, RID_MACRO: MACRO_LENGTH}[rid]
        steps = GRANT_STEPS if rounds is None else GRANT_STEPS[:max(1, int(rounds))]
        last = "sin respuesta"
        frame = None
        for attempt in range(len(steps)):
            delay = steps[attempt]
            try:
                self._send(grant)
                time.sleep(delay)
                self.read_events()                    # drena batería/acks viejos
                status = self._get(RID_READ, GRANT_LENGTH)
                if not status or status[1] != GRANT_GRANTED:
                    last = f"el mouse no autorizó la lectura (contestó {status[1]:#04x})" if status else "sin estado"
                else:
                    frame = self._get(rid, TRANSFER[rid])
                    for _ in range(ATTEMPTS):
                        if frame and frame[1] == declared + 2:
                            if len(frame) < codec:
                                frame = frame + b"\x00" * (codec - len(frame))
                            return bytes(frame[:codec])
                        last = f"la respuesta no correspondía a lo pedido (llegó 0x{frame[1]:02X}, esperaba 0x{declared + 2:02X})" if frame else "sin respuesta"
                        time.sleep(delay)
                        frame = self._get(rid, TRANSFER[rid])
            except ProtocolError as e:
                last = str(e)
            if attempt + 1 < len(steps):
                time.sleep(0.2 * (attempt + 1))
        dump = " ".join(f"{b:02x}" for b in (frame[-24:] if frame else b""))
        raise ProtocolError(
            f"No pude leer el reporte 0x{rid:02X} ({last}).\n\n"
            "El dongle responde, pero no hay datos del mouse detrás. Revisa en orden:\n"
            "  1. Mueve o haz un clic con el mouse (si estaba dormido, despierta)\n"
            "     y pulsa «Leer del mouse» de nuevo.\n"
            "  2. El interruptor inferior del mouse debe estar en 2.4 GHz,\n"
            "     no en Bluetooth.\n"
            "  3. Desconecta y reconecta el dongle, y apaga/enciende el mouse.\n"
            "  4. Si nada funciona, prueba con el cable y compáralo.\n\n"
            f"Último búfer recibido: {dump}")

    def write_report(self, buf):
        """Escribe un reporte y verifica el eco si el mouse lo permite.

        Devuelve el eco verificado, o None si el mouse no dejó confirmar la
        lectura (típico por dongle recién escrita la configuración): el
        reporte se envió igual. Solo levanta error si el propio envío
        falla — que la verificación no alcance nunca más abre una ventana
        de error.
        """
        raw = bytes(buf)
        rid = raw[0]
        frame = self._send(raw)
        time.sleep(0.05)
        # El byte 1 del eco trae "largo + 2" a propósito; lo demás debe coincidir.
        for rounds in (2, None):            # corto primero y, si no alcanza, completo
            try:
                echo = self.read_report(rid, rounds=rounds)
            except (ProtocolError, OSError):
                continue
            if echo[:1] == frame[:1] and echo[2:len(frame)] == frame[2:]:
                return echo
            time.sleep(0.3)
        return None

    # --- configuración ------------------------------------------------------

    def read_dpi(self):
        return DpiConfig.parse(self.read_report(RID_DPI, parameter=1))

    def write_dpi(self, cfg: DpiConfig):
        self.write_report(cfg.build())

    def read_lighting(self):
        return LightingConfig.parse(self.read_report(RID_LIGHT))

    def write_lighting(self, cfg: LightingConfig):
        self.write_report(cfg.build())

    def read_polling(self):
        return PollingConfig.parse(self.read_report(RID_POLL))

    def write_polling(self, cfg: PollingConfig):
        self.write_report(cfg.build())

    def read_buttons(self):
        """La asignación de botones del perfil 1."""
        return ButtonMap.parse(self.read_report(RID_BUTTONS, parameter=1))

    def write_buttons(self, buttons: ButtonMap):
        """Escribe la asignación y verifica leyéndola de vuelta.

        El eco trae el checksum en otro lugar (u16 en 57 en vez de un byte
        en 58), así que se comparan las ranuras, no los bytes crudos.
        Devuelve el eco verificado o None si el mouse no dejó confirmar.
        """
        frame = buttons.build()
        self._send(frame)
        time.sleep(WRITE_GAP)
        try:
            echo = ButtonMap.parse(self.read_report(RID_BUTTONS, parameter=1), verify=False)
        except (ProtocolError, OSError):
            return None
        if echo.profile != buttons.profile or any(
                (a.action, a.modifiers, a.usage) != (b.action, b.modifiers, b.usage)
                for a, b in zip(echo.slots, buttons.slots)):
            return None
        return echo

    def read_macro(self, macro_id=1):
        """Lee la macro con ese id (verify=False: la escritura del oficial
        deja el checksum de lectura desplazado)."""
        return Macro.parse(self.read_report(RID_MACRO, parameter=macro_id), verify=False)

    def write_macro(self, macro: Macro):
        """Escribe la macro en 3 páginas y verifica lo que guardó el mouse.

        Devuelve la macro guardada, o None si el mouse no dejó leerla para
        confirmar (las páginas se enviaron igual).
        """
        if not 1 <= macro.id <= 255:
            raise ValueError("El id de macro debe estar entre 1 y 255.")
        pages = macro.build_pages()
        for page in pages:
            self._send_exact(page)
            time.sleep(WRITE_GAP)
        time.sleep(max(GRANT_STEPS))
        try:
            stored = self.read_macro(macro.id)
        except (ProtocolError, OSError):
            return None
        if not macro.matches(stored):
            return None
        return stored

    def _send_exact(self, frame):
        """Envía un reporte tal cual, sin truncar (páginas de macro)."""
        raw = bytes(frame)
        try:
            self._trace("SET", raw[0], raw)
            self._cmd.send_feature_report(raw)
            return raw
        except (OSError, ValueError):
            raise ProtocolError(
                f"El mouse rechazó la escritura del reporte 0x{raw[0]:02X}. "
                "¿Sigue encendido y cerca del dongle?")

    # --- eventos ------------------------------------------------------------

    def read_events(self):
        """Eventos pendientes de la colección 0x0A (batería, acks...).

        La última batería que se vea queda recordada en ``last_battery``:
        el mouse la manda cada tanto y así no se pierde la que llega en
        medio de otra operación.
        """
        if self._ev is None:
            return []
        events = []
        for _ in range(32):                    # tope por si llegara un diluvio
            data = self._ev.read(16)
            if not data:
                break
            ev = parse_event(data)
            if ev is not None:
                self.device_id = self.device_id or ev.device_id
                if ev.kind == "bateria":
                    status, pct = ev.payload
                    self.last_battery = (BATTERY_NAMES.get(status, f"estado {status}"), pct)
                events.append(ev)
        return events

    def wait_battery(self, timeout=1.5, step=0.15):
        """Espera ACTIVA la primera batería, drenando eventos todo el rato.

        El mouse manda su reporte en cuanto se establece la comunicación
        (así lo hacen los controladores libres del R1/X11, leyendo el punto
        final de eventos con reintentos), y después cada tanto. Así la
        batería aparece en segundos en vez de esperar al próximo reporte
        espontáneo. Devuelve la batería vista o None.
        """
        fin = time.monotonic() + max(0.0, timeout)
        while True:
            bateria = self.read_battery()
            if bateria:
                return bateria
            if time.monotonic() >= fin:
                return None
            time.sleep(step)

    def read_battery(self):
        """(estado, porcentaje) de la última batería conocida, o None."""
        self.read_events()
        return getattr(self, "last_battery", None)
