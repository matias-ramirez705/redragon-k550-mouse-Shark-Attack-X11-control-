"""Anota los errores para que nunca se pierdan (la copia propia del mouse).

El programa arranca con ``pythonw.exe`` (sin consola): si algo revienta al
abrir, la ventana se cierra sin decir nada y no hay forma de saber qué pasó.
Desde ahora los errores quedan escritos en ``error.log`` (en la carpeta de
datos del mouse y junto al ``.bat``) y sale una ventana con el motivo.

- ``envolver()`` corre el arranque del programa y, si revienta, lo anota.
- ``en_tk()`` hace que los errores dentro de la interfaz también queden
  anotados (esos no cierran el programa; solo se muestran).

Es la misma idea que ``yama/reportes.py``, pero con la carpeta de datos
del mouse (``x11-control``): este módulo viaja con el control del X11 para
que la carpeta del mouse funcione sola, sin la del teclado.
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

APP_DIR = Path.home() / "x11-control"

# Junto al .bat: la carpeta de donde corre el programa.
RAIZ = Path(__file__).resolve().parent.parent


def _destinos() -> list[Path]:
    """Dónde guardar el error.log: la carpeta de datos y junto al .bat."""
    return [APP_DIR, RAIZ]


def registrar(texto: str) -> list[Path]:
    """Escribe el texto en error.log en cada destino que pueda.

    Devuelve las rutas donde quedó escrito (puede ser ninguna).
    """
    escritos = []
    for carpeta in _destinos():
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            ruta = carpeta / "error.log"
            ruta.write_text(texto, encoding="utf-8")
            escritos.append(ruta)
        except OSError:
            continue
    return escritos


def _resumen(texto: str) -> str:
    """La última línea del error (la que dice qué fue)."""
    lineas = [l for l in texto.strip().splitlines() if l.strip()]
    return lineas[-1] if lineas else "error desconocido"


def mostrar(titulo: str, mensaje: str, ruta: Path | None = None):
    """Muestra el error en una ventana (si tkinter todavía funciona)."""
    if ruta is not None:
        mensaje += f"\n\nEl detalle quedó guardado en:\n{ruta}"
    try:
        import tkinter as tk
        from tkinter import messagebox
        raiz = tk.Tk()
        raiz.withdraw()
        messagebox.showerror(titulo, mensaje)
        raiz.destroy()
    except Exception:                 # ni siquiera se puede mostrar la ventana
        pass


def envolver(lanzar, titulo: str) -> int:
    """Corre lanzar() y, si revienta, anota el error y lo avisa.

    Devuelve 0 si todo fue bien, 1 si hubo error (para ``sys.exit``).
    """
    try:
        lanzar()
        return 0
    except Exception:
        texto = "".join(traceback.format_exception(*sys.exc_info()))
        rutas = registrar(texto)
        mostrar(titulo, "El programa se cerró por un error:\n\n" + _resumen(texto),
                rutas[0] if rutas else None)
        return 1


def en_tk(root):
    """Que los errores dentro de la interfaz también queden anotados."""
    def _excepcion(tipo, valor, tb):
        texto = "".join(traceback.format_exception(tipo, valor, tb))
        registrar(texto)
        mostrar(f"{root.title()} — error en la interfaz",
                "Hubo un error en la interfaz (el programa sigue funcionando):\n\n"
                f"{tipo.__name__}: {valor}")
    root.report_callback_exception = _excepcion
