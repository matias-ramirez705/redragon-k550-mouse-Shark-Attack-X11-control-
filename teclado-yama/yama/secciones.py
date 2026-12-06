"""Secciones de teclas: grupos con nombre, sin color propio.

Se eligen unas teclas y se definen como sección, nada más: la sección es
solo un grupo (como los grupos «WASD» o «Flechas» que vienen de fábrica,
pero hecho a mano). El color no vive en la sección: se lo das después en
la pestaña de Iluminación, con el color del pincel y las opciones de
pintar («Cargar» pinta la sección con el color del pincel; el degradado
entre secciones también pinta). La sección «Resto del teclado» cubre lo
que no esté en ninguna otra.

Las secciones viejas que traían su propio color se leen igual: el color
simplemente se ignora y la sección queda como grupo.
"""
from __future__ import annotations

from . import layout

# 144 ranuras de LED tiene el teclado (device.LED_COUNT); el mapa dibujado
# solo ilumina las que conoce la distribución latina.
LED_COUNT = 144


def _limpiar_seccion(sec: dict) -> dict:
    """Una sección en forma de guardar (solo nombre y teclas), sin mirar
    a las demás. Los colores y efectos de las secciones viejas se
    descartan: el grupo es lo único que se guarda."""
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
        "teclas": [] if sec.get("resto") else sorted(teclas),
        "resto": bool(sec.get("resto")),
    }


def sanitize(secciones) -> list[dict] | None:
    """Deja una lista de secciones en forma de guardar. None si no hay.

    Las teclas solapadas se quedan con la PRIMERA sección que las reclama;
    una sección sin teclas se descarta. La sección «Resto» (``resto``) va
    siempre al final y sin teclas propias: se calcula sola al usarla.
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
        resto = _limpiar_seccion({"resto": True, "nombre": "Resto del teclado"})
    usadas = set()
    for sec in lista:
        usadas.update(sec.get("teclas") or [])
    resto["teclas"] = sorted(set(layout.ALL_LEDS) - usadas)
    return lista + [resto]


def degradado_entre(elegidas, color_a, color_b) -> dict[int, tuple] | None:
    """Los colores con que pintar las teclas de las secciones elegidas.

    En orden de lista: las teclas de la primera quedan con ``color_a``, las
    de la última con ``color_b`` y cada sección de en medio con la mezcla
    que le toca (una sección, un paso del degradado). Devuelve
    {led: color}; None si vienen menos de dos secciones (con una no hay
    degradado posible). Es solo una sugerencia de colores: el grupo en sí
    no cambia.
    """
    if not isinstance(elegidas, (list, tuple)) or len(elegidas) < 2:
        return None
    a = _color(color_a, (255, 0, 0))
    b = _color(color_b, (0, 80, 255))
    colores: dict[int, tuple] = {}
    for i, sec in enumerate(elegidas):
        mezcla = _mezcla(a, b, i / (len(elegidas) - 1))
        for led in (sec.get("teclas") or []):
            colores[led] = mezcla
    return colores


# --- colores de la pintura ----------------------------------------------------

def _color(valor, por_defecto):
    try:
        valores = list(valor)[:3]
        if len(valores) < 3:
            raise ValueError
        return tuple(int(max(0, min(255, v))) for v in valores)
    except (TypeError, ValueError):
        return por_defecto


def _mezcla(a, b, t: float):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))
