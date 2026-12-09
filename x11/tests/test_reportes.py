"""Pruebas del registro de errores del mouse (reportes).

Es la copia que viaja con el control del X11 (ver ``x11/reportes.py``):
igual que la del teclado, pero escribe en la carpeta de datos del mouse
(``x11-control``).
"""
import sys

import pytest

from x11 import reportes


@pytest.fixture
def destinos(tmp_path, monkeypatch):
    """error.log va a carpetas de prueba, no a las de verdad."""
    carpetas = [tmp_path / "datos", tmp_path / "repo"]
    monkeypatch.setattr(reportes, "_destinos", lambda: carpetas)
    return carpetas


@pytest.fixture
def sin_ventanas(monkeypatch):
    """Que no intente mostrar la ventana del error (bloquearía la prueba)."""
    monkeypatch.setattr(reportes, "mostrar", lambda *a, **k: None)


def test_la_carpeta_de_datos_es_la_del_mouse():
    # la del mouse (x11-control), no la del teclado (yama-control)
    assert reportes.APP_DIR.name == "x11-control"


def test_envolver_sin_error(destinos):
    # todo fue bien: no se escribe nada
    assert reportes.envolver(lambda: None, "T") == 0
    assert not (destinos[0] / "error.log").exists()


def test_envolver_con_error(destinos, sin_ventanas):
    def revienta():
        raise FileNotFoundError("no está el mouse")

    assert reportes.envolver(revienta, "T") == 1
    texto = (destinos[0] / "error.log").read_text(encoding="utf-8")
    assert "FileNotFoundError" in texto
    assert "no está el mouse" in texto
    # se escribió también junto al .bat (el segundo destino)
    assert (destinos[1] / "error.log").exists()


def test_registrar_salta_carpeta_mala(tmp_path, monkeypatch):
    # un destino imposible (un archivo en medio del camino) no impide los demás
    bloqueo = tmp_path / "bloqueo"
    bloqueo.write_text("soy un archivo", encoding="utf-8")
    bueno = tmp_path / "bueno"
    monkeypatch.setattr(reportes, "_destinos", lambda: [bloqueo / "sub", bueno])
    escritos = reportes.registrar("kaboom")
    assert escritos == [bueno / "error.log"]
    assert "kaboom" in (bueno / "error.log").read_text(encoding="utf-8")


def test_resumen():
    assert reportes._resumen("Traceback:\n  línea\nValueError: algo") == "ValueError: algo"
    assert reportes._resumen("") == "error desconocido"


def test_en_tk(destinos, sin_ventanas):
    class Raiz:
        def title(self):
            return "Prueba"

    raiz = Raiz()
    reportes.en_tk(raiz)
    try:
        raise ValueError("interfaz rota")
    except ValueError:
        raiz.report_callback_exception(*sys.exc_info())
    texto = (destinos[0] / "error.log").read_text(encoding="utf-8")
    assert "interfaz rota" in texto
