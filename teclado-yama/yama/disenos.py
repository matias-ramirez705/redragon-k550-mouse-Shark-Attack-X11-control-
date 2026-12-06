"""Diseños de iluminación compartidos por todas las pestañas.

Un diseño es «cómo se ve un perfil»: el efecto con sus parámetros, los
colores «Personalizado» de cada tecla y sus secciones. Viven en
disenos.json (en este PC) y se guardan tal cual desde siempre: la pestaña
de iluminación los crea, y este módulo los pone también en los editores
de «Por programa» y «Perfiles», para que un programa o un perfil con
nombre puedan usarlos como su estilo de iluminación.

Además, un perfil o una regla puede llamar a un diseño POR SU NOMBRE
(clave ``diseno``): al aplicarlo se lee el diseño de nuevo, de modo que
si lo retocas después, el programa y los perfiles usan la versión nueva
sin pasar por el editor otra vez.
"""
from __future__ import annotations

import json

from . import device
from . import secciones as secs


def _file():
    from .theme import APP_DIR
    return APP_DIR / "disenos.json"


# --- leer y guardar -----------------------------------------------------------

def todos() -> dict:
    """{nombre: diseño} con todo lo guardado (o vacío si no hay nada)."""
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def nombres() -> list[str]:
    return sorted(todos())


def leer(nombre: str) -> dict | None:
    """Un diseño por su nombre (None si no existe)."""
    if not isinstance(nombre, str) or not nombre.strip():
        return None
    return todos().get(nombre)


def guardar(nombre: str, effect: dict, colors, secciones_):
    """Crea o reemplaza un diseño (mismo formato que siempre)."""
    dis = to_design({"luces": effect or {}, "colores": [tuple(c) for c in (colors or [])],
                     "secciones": secciones_})
    data = todos()
    data[str(nombre).strip() or "Diseño"] = dis
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def borrar(nombre: str) -> bool:
    data = todos()
    if nombre in data:
        del data[nombre]
        _file().write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        return True
    return False


# --- conversiones -------------------------------------------------------------

def _color(valor, por_defecto=(255, 0, 0)):
    try:
        valores = list(valor)[:3]
        if len(valores) < 3:
            raise ValueError
        return tuple(int(max(0, min(255, v))) for v in valores)
    except (TypeError, ValueError):
        return por_defecto


def to_design(data: dict) -> dict:
    """De los datos de un editor ({luces, colores, secciones}) al formato de
    disenos.json ({effect, colors, secciones})."""
    luces = dict((data.get("luces") or {}))
    for key in ("mode", "brightness", "speed", "direction", "random"):
        luces[key] = int(luces.get(key, 0))
    luces["color"] = list(_color(luces.get("color")))
    colores = data.get("colores")
    colores = ([list(_color(c, (0, 0, 0))) for c in colores[:device.LED_COUNT]]
               if colores else [])
    while len(colores) < device.LED_COUNT:
        colores.append([0, 0, 0])
    limpias = secs.sanitize(data.get("secciones"))
    return {"effect": luces, "colors": colores,
            "secciones": [dict(s) for s in limpias] if limpias else []}


def to_editor(dis: dict) -> dict:
    """De disenos.json a lo que entienden los editores ({luces, colores,
    secciones}; sin las teclas G: esas son cosa del perfil)."""
    luces = dict(dis.get("effect") or {})
    for key in ("mode", "brightness", "speed", "direction", "random"):
        luces[key] = int(luces.get(key, 0))
    luces["color"] = list(_color(luces.get("color")))
    colores = dis.get("colors")
    colores = ([tuple(_color(c, (0, 0, 0))) for c in colores[:device.LED_COUNT]]
               if colores else None)
    if luces["mode"] != 0x14:           # Personalizado es el único con colores
        colores = None
    return {"luces": luces, "colores": colores, "secciones": secs.sanitize(dis.get("secciones"))}


def resolver(data: dict) -> dict:
    """Si el perfil/regla llama a un diseño por su nombre, usa su contenido
    ACTUAL (así los retoques al diseño llegan solos a los programas).

    Si el diseño ya no existe, se queda con la copia que se guardó junto al
    perfil cuando se creó. Las teclas G nunca cambian: son del perfil.
    """
    if not isinstance(data, dict) or not data.get("diseno"):
        return data
    dis = leer(data["diseno"])
    if not dis:
        return data
    nuevo = dict(data)
    nuevo.update(to_editor(dis))
    return nuevo
