"""Arranque del teclado (``Yama.bat`` → ``pythonw -m yama``).

Los errores que cierran el programa se anotan en error.log y salen en una
ventana (ver ``reportes``): antes, con pythonw, la ventana se cerraba sola
sin decir qué pasó.
"""
import sys

from .reportes import envolver


def _correr():
    from .app import main
    main()


if __name__ == "__main__":
    sys.exit(envolver(_correr, "Redragon Yama — control"))
