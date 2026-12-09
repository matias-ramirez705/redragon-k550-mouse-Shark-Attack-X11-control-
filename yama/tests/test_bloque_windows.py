"""El bloque «solo Windows» también se prueba sin Windows.

El error que cerraba el programa al abrir en Windows (pedirle a ctypes
una función con un nombre que no existe: «CallNextHookExW» en vez de
«CallNextHookEx») no se veía aquí porque en Linux todo ese bloque se
salta. Estas pruebas compilan unas DLL falsas — con los nombres reales
de la API, los de la lista verificada de ``test_win32`` — y cargan los
módulos como si estuviéramos en Windows: si alguien escribe un nombre
inventado o una firma imposible de asignar, revienta aquí en las
pruebas, no en tu PC.
"""
import ctypes
import importlib
import shutil
import subprocess
import sys

import pytest

from .test_win32 import VERIFICADAS

MODULOS = ("yama.vigia", "yama.bandeja", "yama.macros")


@pytest.fixture(scope="session")
def dlls_falsas(tmp_path_factory):
    gcc = shutil.which("gcc")
    if gcc is None:
        pytest.skip("sin gcc no se pueden compilar las DLL falsas")
    carpeta = tmp_path_factory.mktemp("dlls")
    for dll, funciones in VERIFICADAS.items():
        fuente = carpeta / f"{dll}.c"
        cuerpo = "\n".join(f"void {f}(void) {{}}" for f in sorted(funciones))
        fuente.write_text(cuerpo + "\n", encoding="utf-8")
        salida = carpeta / f"lib{dll}.so"
        subprocess.run([gcc, "-shared", "-fPIC", "-o", str(salida), str(fuente)],
                      check=True, capture_output=True)
    return carpeta


def test_el_bloque_de_windows_carga(dlls_falsas, monkeypatch):
    """Los módulos de Windows importan con las firmas de la lista real."""

    def win_dll_falso(nombre, **kwargs):
        return ctypes.CDLL(str(dlls_falsas / f"lib{nombre}.so"), **kwargs)

    monkeypatch.setattr(ctypes, "WinDLL", win_dll_falso, raising=False)
    monkeypatch.setattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    try:
        for nombre in MODULOS:
            sys.modules.pop(nombre, None)      # versión Linux fuera del camino
            modulo = importlib.import_module(nombre)
            assert getattr(modulo, "SOPORTADO", True) is True, nombre
    finally:
        for nombre in MODULOS:                 # que nadie vea los falsos
            sys.modules.pop(nombre, None)
