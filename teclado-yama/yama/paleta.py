"""Paleta de colores personalizados (8 casillas), guardada en este PC.

La fila de 8 casillas bajo los colores predefinidos de la pestaña de
iluminación: clic en una vacía guarda ahí el color del pincel, clic en una
llena lo usa y clic derecho la vacía.
"""
from __future__ import annotations

import json

from .theme import APP_DIR

CASILLAS = 8


def _archivo():
    return APP_DIR / "paleta.json"


def _color(valor):
    try:
        valores = [int(max(0, min(255, v))) for v in list(valor)[:3]]
        if len(valores) != 3:
            raise ValueError
        return tuple(valores)
    except (TypeError, ValueError):
        return None


def cargar() -> list:
    """Las CASILLAS casillas: cada una un color (r, g, b) o None si está vacía."""
    colores = [None] * CASILLAS
    try:
        data = json.loads(_archivo().read_text(encoding="utf-8"))
        if isinstance(data, list):
            for i, valor in enumerate(data[:CASILLAS]):
                colores[i] = _color(valor)
    except (OSError, ValueError):
        pass
    return colores


def guardar(colores):
    """Guarda la paleta (lo que no es color queda como casilla vacía)."""
    limpio = [list(c) if _color(c) else None for c in list(colores)[:CASILLAS]]
    while len(limpio) < CASILLAS:
        limpio.append(None)
    _archivo().parent.mkdir(parents=True, exist_ok=True)
    _archivo().write_text(json.dumps(limpio), encoding="utf-8")
