"""El comando que se anota en el registro para «Iniciar con Windows».

El registro no se puede probar fuera de Windows, pero sí el comando que
se escribiría: el ``.bat`` del programa con ``--min``. Antes apuntaba
directo al ``pythonw`` con ``-m yama``, y como el registro arranca los
programas con otra carpeta de trabajo (System32), el paquete no aparecía
y el arranque fallaba en silencio en cada sesión.
"""
from pathlib import Path

import pytest

from yama.bandeja import comando_arranque


def _tocar(ruta: Path):
    """Crea un .bat de mentira en esa ruta."""
    ruta.write_text("@echo off\r\n", encoding="ascii")


def test_apunta_al_bat_de_junto_al_paquete(tmp_path):
    _tocar(tmp_path / "Yama.bat")
    ruta = tmp_path / "Yama.bat"
    assert comando_arranque(tmp_path) == f'"{ruta}" --min'


def test_si_no_hay_bat_el_error_es_claro(tmp_path):
    with pytest.raises(OSError, match="Yama.bat"):
        comando_arranque(tmp_path)


def test_no_busca_mas_de_tres_carpetas(tmp_path):
    lejano = tmp_path / "a" / "b" / "c" / "d"
    lejano.mkdir(parents=True)
    _tocar(tmp_path / "Yama.bat")            # 4 niveles arriba: no vale
    with pytest.raises(OSError):
        comando_arranque(lejano)
