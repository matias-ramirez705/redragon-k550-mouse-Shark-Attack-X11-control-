"""Arranque del mouse (``X11.bat`` → ``pythonw -m x11``).

Los errores que cierran el programa se anotan en error.log y salen en una
ventana (ver ``yama.reportes``): antes, con pythonw, la ventana se cerraba
sola sin decir qué pasó.
"""
import sys

from yama.reportes import envolver


def _correr():
    from .app import main
    main()


if __name__ == "__main__":
    sys.exit(envolver(_correr, "Attack Shark X11 — control"))
