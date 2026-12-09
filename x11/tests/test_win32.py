"""Que nadie escriba nombres de funciones de Windows que no existen (mouse).

Igual que la del teclado, pero revisando la carpeta del mouse (``x11/``,
que ahora incluye las copias de ``captura.py`` y ``macros.py``): en
Windows, pedirle a ctypes una función que no existe en la DLL revienta con
AttributeError cuando el programa arranca. Estas pruebas no pueden llamar
a las DLL de Windows (aquí no hay), pero sí comprobar que el código solo
use funciones de la lista verificada de verdad.
"""
import re
from pathlib import Path

import pytest

CARPETA = Path(__file__).resolve().parent.parent

# Las funciones de Windows que usa este programa, verificadas en la
# documentación de la API de Windows (ninguna inventada).
VERIFICADAS = {
    "user32": {
        "AppendMenuW", "CallNextHookEx", "CallWindowProcW", "CreatePopupMenu",
        "CreateWindowExW", "DefWindowProcW", "DestroyMenu", "DestroyWindow",
        "GetCursorPos", "GetKeyboardLayout", "GetMessageW", "GetParent",
        "LoadIconW", "LoadImageW", "MapVirtualKeyW", "PostMessageW",
        "PostThreadMessageW", "RegisterClassExW", "SendInput",
        "SetForegroundWindow", "SetWindowLongPtrW", "SetWindowLongW",
        "SetWindowsHookExW", "TrackPopupMenu", "ToUnicodeEx",
        "UnhookWindowsHookEx", "VkKeyScanW",
    },
    "shell32": {
        "Shell_NotifyIconW", "SetCurrentProcessExplicitAppUserModelID",
    },
    "kernel32": {"CloseHandle", "GetModuleHandleW", "OpenProcess",
                 "QueryFullProcessImageNameW"},
    "psapi": {"EnumProcesses"},
}

# _user32.X  y  kernel32.X (variables de los módulos)
PATRON_HANDLE = re.compile(r"\b_?(user32|shell32|kernel32|psapi)\.([A-Za-z]\w*)")
# ctypes.windll.user32.X
PATRON_WINLL = re.compile(r"\bwindll\.(user32|shell32|kernel32|psapi)\.([A-Za-z]\w*)")


def _nombres():
    """[(módulo, dll, función)] de todas las llamadas a DLL en el código."""
    for py in sorted(CARPETA.glob("*.py")):
        texto = py.read_text(encoding="utf-8")
        for patron in (PATRON_HANDLE, PATRON_WINLL):
            for dll, nombre in patron.findall(texto):
                yield py.name, dll, nombre


@pytest.mark.parametrize("modulo,dll,nombre", list(_nombres()))
def test_la_funcion_existe_de_verdad(modulo, dll, nombre):
    assert nombre in VERIFICADAS.get(dll, set()), (
        f"{modulo} llama a {dll}.{nombre}, que no está en la lista de "
        f"funciones verificadas de Windows. Si es una función nueva de "
        f"verdad, agrégala a VERIFICADAS después de comprobarla.")


def test_se_revisa_alguna_cosa():
    # que el escaneo no haya quedado vacío por un cambio de nombres
    assert len(list(_nombres())) > 5
