"""Arranque de la ventana unificada teclado + mouse (``Control.bat``).

Los errores que cierran el programa se anotan en error.log y salen en una
ventana (ver ``yama.reportes``).
"""
import sys

from yama.reportes import envolver


def _correr():
    from .app import main
    main()


if __name__ == "__main__":
    sys.exit(envolver(_correr, "Teclado Yama + Mouse X11 — control"))
