"""Secciones de teclas con su color cada una (como iCUE, versión simple).

Se eligen unas teclas, se definen como sección y a cada sección se le pone
su luz: un color fijo, un degradado entre dos colores a lo ancho de la
sección, o apagada. La sección «Resto del teclado» cubre lo que no esté en
ninguna otra.

Por qué tan simple: el chip del Yama solo acepta un color POR TECLA (modo
«Personalizado»), así que los efectos animados por sección eran solo teatro
de la vista previa y nunca llegaban al teclado. Ahora lo que se ve en el
editor es exactamente lo que queda escrito. (Las secciones viejas con
efectos se leen igual y se convierten a fijo o degradado.)
"""
from __future__ import annotations

from . import layout

BRILLO_MIN, BRILLO_MAX = 0, 4
# 144 ranuras de LED tiene el teclado (device.LED_COUNT); el mapa dibujado
# solo ilumina las que conoce la distribución latina.
LED_COUNT = 144


class EffectSec:
    """Un tipo de luz de sección: qué controles usa en el editor."""

    def __init__(self, id, nombre, color=False, color2=False, pista=""):
        self.id = id
        self.nombre = nombre
        self.color = color
        self.color2 = color2
        self.pista = pista


EFECTOS = [
    EffectSec("apagado", "Apagado", pista="Sin luz en esta sección."),
    EffectSec("fijo", "Fijo", color=True, pista="Un color constante."),
    EffectSec("degradado", "Degradado", color=True, color2=True,
              pista="Pasa del primer color al segundo a lo ancho de la sección."),
]
POR_ID = {e.id: e for e in EFECTOS}
POR_NOMBRE = {e.nombre: e for e in EFECTOS}

COLOR_DEFECTO = (255, 0, 0)
COLOR2_DEFECTO = (0, 80, 255)

# Cómo quedan las secciones guardadas con los efectos animados de antes.
_MIGRAR = {
    "fijo": "fijo", "degradado": "degradado", "apagado": "apagado",
    "respiracion": "fijo", "cambio": "fijo", "onda": "fijo",
    "destellos": "fijo", "visor": "fijo",
    "arcoiris": "degradado", "pulsoarco": "degradado",
}


# --- modelo ------------------------------------------------------------------

def _color(valor, por_defecto):
    try:
        valores = list(valor)[:3]
        if len(valores) < 3:
            raise ValueError
        return tuple(int(max(0, min(255, v))) for v in valores)
    except (TypeError, ValueError):
        return por_defecto


def _limpiar_seccion(sec: dict) -> dict:
    """Una sección en forma de guardar, sin mirar a las demás."""
    efecto = POR_ID.get(_MIGRAR.get(sec.get("efecto"), "fijo"), POR_ID["fijo"])
    teclas = set()
    for t in (sec.get("teclas") or []):
        try:
            led = int(t)
        except (TypeError, ValueError):
            continue
        if 0 <= led < LED_COUNT:
            teclas.add(led)
    return {
        "nombre": str(sec.get("nombre") or "").strip() or "Sección",
        "efecto": efecto.id,
        "color": _color(sec.get("color"), COLOR_DEFECTO),
        "color2": _color(sec.get("color2"), COLOR2_DEFECTO),
        "teclas": [] if sec.get("resto") else sorted(teclas),
        "resto": bool(sec.get("resto")),
    }


def sanitize(secciones) -> list[dict] | None:
    """Deja una lista de secciones en forma de guardar. None si no hay.

    Las teclas solapadas se quedan con la PRIMERA sección que las reclama;
    una sección sin teclas se descarta. La sección «Resto» (``resto``) va
    siempre al final y sin teclas propias: se calcula sola al renderizar.
    """
    if not secciones or not isinstance(secciones, (list, tuple)):
        return None
    limpio, resto, usadas = [], None, set()
    for sec in secciones:
        if not isinstance(sec, dict):
            continue
        nueva = _limpiar_seccion(sec)
        if nueva["resto"]:
            if resto is None:
                resto = nueva
            continue
        nueva["teclas"] = [t for t in nueva["teclas"] if t not in usadas]
        usadas.update(nueva["teclas"])
        if nueva["teclas"]:
            limpio.append(nueva)
    if resto is not None:
        limpio.append(resto)
    return limpio or None


def con_resto(secciones) -> list[dict]:
    """La lista asegurando que la sección «Resto» exista y quede al final.

    Todas las secciones se dejan en forma de guardar (así el editor no se
    rompe con datos viejos o a mano). Las teclas del «Resto» se recalculan:
    todo lo que ninguna otra sección reclamó.
    """
    lista = [_limpiar_seccion(s) for s in (secciones or []) if isinstance(s, dict)]
    resto = next((s for s in lista if s["resto"]), None)
    lista = [s for s in lista if not s["resto"]]
    if resto is None:
        resto = _limpiar_seccion({"resto": True, "nombre": "Resto del teclado",
                                   "efecto": "apagado"})
    usadas = set()
    for sec in lista:
        usadas.update(sec.get("teclas") or [])
    resto["teclas"] = sorted(set(layout.ALL_LEDS) - usadas)
    return lista + [resto]


def describe(sec: dict) -> str:
    """«WASD — Fijo»: el texto de las listas del editor."""
    efecto = POR_ID.get(sec.get("efecto"), POR_ID["fijo"])
    base = "Resto del teclado" if sec.get("resto") else (sec.get("nombre") or "Sección")
    return f"{base} — {efecto.nombre}"


def degradado_entre(elegidas, color_a, color_b):
    """Las secciones elegidas repintadas con un degradado entre dos colores.

    En orden de lista: la primera queda con ``color_a``, la última con
    ``color_b`` y cada una de las de en medio con la mezcla que le toca (una
    sección, un paso del degradado). Devuelve copias; None si vienen menos
    de dos secciones (con una no hay degradado posible).
    """
    if not isinstance(elegidas, (list, tuple)) or len(elegidas) < 2:
        return None
    a = _color(color_a, COLOR_DEFECTO)
    b = _color(color_b, COLOR2_DEFECTO)
    resultado = []
    for i, sec in enumerate(elegidas):
        nueva = dict(sec)
        nueva["color"] = _mezcla(a, b, i / (len(elegidas) - 1))
        resultado.append(nueva)
    return resultado


# --- render ------------------------------------------------------------------

def _mezcla(a, b, t: float):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def _escala(rgb, k: float):
    k = max(0.0, min(1.0, k))
    return (int(rgb[0] * k), int(rgb[1] * k), int(rgb[2] * k))


_X_POR_LED = {}
for _et, _x, _y, _w, _h, _leds in layout.KEYS:
    for _led in _leds:
        _X_POR_LED[_led] = _x + _w / 2


class _Viva:
    """Una sección lista para renderizar: teclas con posición normalizada."""

    def __init__(self, sec: dict):
        self.efecto = POR_ID.get(sec.get("efecto"), POR_ID["fijo"])
        self.color = tuple(sec.get("color") or COLOR_DEFECTO)
        self.color2 = tuple(sec.get("color2") or COLOR2_DEFECTO)
        self.lotes = []                  # [(led, u)]
        teclas = sec.get("teclas") or []
        xs = [_X_POR_LED.get(led, 0.0) for led in teclas]
        min_x, max_x = (min(xs), max(xs)) if xs else (0.0, 0.0)
        for led in teclas:
            u = 0.5 if max_x == min_x else (_X_POR_LED.get(led, 0.0) - min_x) / (max_x - min_x)
            self.lotes.append((led, u))
        self.lotes.sort(key=lambda b: b[1])

    def color_de(self, u: float) -> tuple:
        ef, c, c2 = self.efecto.id, self.color, self.color2
        if ef == "apagado":
            return (0, 0, 0)
        if ef == "degradado":
            return _mezcla(c, c2, u)
        return c


def renderizar(t: float, secciones, brillo: int = BRILLO_MAX,
               animado: bool = True) -> list | None:
    """Los 144 colores de las secciones (``t`` se mantiene por compatibilidad:
    la luz es estática). Sin secciones devuelve None: el que llama decide
    qué pintar. El brillo (0–4) se aplica aquí igual que en la vista previa
    de los efectos del teclado.
    """
    if not secciones:
        return None
    colores = [(0, 0, 0)] * LED_COUNT
    for viva in (_Viva(sec) for sec in con_resto(secciones)):
        for led, u in viva.lotes:
            colores[led] = viva.color_de(u)
    if brillo < BRILLO_MAX:
        colores = [_escala(c, brillo / BRILLO_MAX) for c in colores]
    return colores


def snapshot(secciones, brillo: int = BRILLO_MAX) -> list | None:
    """La «foto» de las secciones: lo que se escribe en el teclado."""
    return renderizar(0.0, secciones, brillo)
