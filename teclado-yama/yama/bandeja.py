"""El icono en la barra de tareas: cerrar a la bandeja y arrancar con Windows.

- Con el ajuste «bandeja» activado, cerrar la ventana la esconde (el
  programa sigue corriendo: las acciones de las teclas G siguen
  funcionando). Su icono queda en el área de notificación: clic lo abre y
  clic derecho ofrece «Abrir ventana» y «Cerrar programa».
- El icono sale del archivo ``icono.ico`` en la raíz del repositorio:
  cámbialo por el que quieras con ese nombre y listo. Si no existe, se usa
  el de la aplicación.
- «Iniciar con Windows» escribe una entrada en el registro (HKCU…\\Run)
  que arranca este mismo programa escondido (opción --min).

Solo Windows; en otros sistemas ``preparar`` no hace nada de esto y cerrar
cierra de verdad.
"""
from __future__ import annotations

import sys
from pathlib import Path

from .theme import ICONO, cargar_ajustes

SOPORTADO = sys.platform == "win32"
NOMBRE_ARRANQUE = "YamaControl"

if SOPORTADO:
    import ctypes
    import ctypes.wintypes as wintypes

    ULONG_PTR = ctypes.c_size_t

    WM_APP_TRAY = 0x8000 + 1          # mensaje que avisa desde el icono
    NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
    NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x01, 0x02, 0x04
    WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP = 0x0202, 0x0203, 0x0205
    GWLP_WNDPROC = -4
    IMAGE_ICON, LR_LOADFROMFILE = 1, 0x0010

    class _NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND),
                    ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
                    ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HANDLE),
                    ("szTip", ctypes.c_wchar * 128), ("dwState", wintypes.DWORD),
                    ("dwStateMask", wintypes.DWORD),
                    ("szInfo", ctypes.c_wchar * 256), ("uVersion", wintypes.UINT),
                    ("guidItem", ctypes.c_byte * 16)]

    _HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                   wintypes.WPARAM, wintypes.LPARAM)

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    # Firmas correctas de las funciones que tocan punteros. Sin esto, ctypes
    # recorta los punteros de 64 bits a 32 bits: la ventana moría al primer
    # mensaje (el programa se abría y se cerraba solo).
    if hasattr(_user32, "SetWindowLongPtrW"):      # Python de 64 bits
        _cambiar_wndproc = _user32.SetWindowLongPtrW
    else:                                          # Python de 32 bits
        _cambiar_wndproc = _user32.SetWindowLongW
    _cambiar_wndproc.restype = ctypes.c_void_p     # el proc. anterior, entero
    _cambiar_wndproc.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LPVOID]
    _user32.GetParent.restype = wintypes.HWND
    _user32.LoadImageW.restype = wintypes.HANDLE
    _user32.CallWindowProcW.restype = ctypes.c_ssize_t            # LRESULT
    _user32.CallWindowProcW.argtypes = [wintypes.LPVOID, wintypes.HWND,
                                        wintypes.UINT, wintypes.WPARAM,
                                        wintypes.LPARAM]


def _icono():
    """El handle del icono: icono.ico del repo, o el de la aplicación."""
    try:
        if ICONO.exists():
            h = _user32.LoadImageW(None, str(ICONO), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
            if h:
                return h
    except (OSError, ValueError, ctypes.ArgumentError):
        pass
    return _user32.LoadIconW(None, 32512)      # IDI_APPLICATION


class Bandeja:
    """El icono del área de notificación de una ventana Tk."""

    def __init__(self, root, al_abrir, al_salir, consejo="Redragon Yama — control"):
        self.root = root
        self.al_abrir = al_abrir
        self.al_salir = al_salir
        self._nid = None
        self._hwnd = None
        self._proc_original = None
        self._nuestro_proc = None
        self.ok = False
        try:
            self._instalar(consejo)
            self.ok = True
        except (OSError, ValueError, AttributeError, ctypes.ArgumentError):
            self.ok = False          # sin bandeja se puede seguir usando todo

    def _instalar(self, consejo):
        # El HWND de la ventana real de Tk (el padre del lienzo interior).
        self._hwnd = _user32.GetParent(self.root.winfo_id())
        self._nid = _NOTIFYICONDATAW()
        self._nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        self._nid.hWnd = self._hwnd
        self._nid.uID = 1
        self._nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        self._nid.uCallbackMessage = WM_APP_TRAY
        self._nid.hIcon = _icono()
        self._nid.szTip = consejo[:127]
        if not _shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid)):
            raise OSError("no pude poner el icono en la bandeja")
        # interceptar los mensajes del icono sin tocar los de Tk
        self._nuestro_proc = _HOOKPROC(self._wndproc)
        self._proc_original = _cambiar_wndproc(
            self._hwnd, GWLP_WNDPROC,
            ctypes.cast(self._nuestro_proc, ctypes.c_void_p))
        if not self._proc_original:
            _shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
            raise OSError("no pude preparar la ventana para el icono")

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_APP_TRAY:
            if lparam in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self.root.after(0, self.al_abrir)
            elif lparam == WM_RBUTTONUP:
                self.root.after(0, self._menu)
            return 0
        return _user32.CallWindowProcW(self._proc_original, hwnd, msg, wparam, lparam)

    def _menu(self):
        """El menú del clic derecho: abrir la ventana o cerrar del todo."""
        try:
            self.root.withdraw()                  # que el menú no se cierre solo
            _user32.SetForegroundWindow(self._hwnd)
        except (OSError, ctypes.ArgumentError):
            pass
        from tkinter import Menu
        menu = Menu(self.root, tearoff=0)
        menu.add_command(label="Abrir ventana", command=self.al_abrir)
        menu.add_separator()
        menu.add_command(label="Cerrar programa", command=self.al_salir)
        try:
            x = wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(x))
            menu.tk_popup(x.x, x.y)
        finally:
            menu.grab_release()

    def quitar(self):
        """Saca el icono y devuelve la ventana a su proc original."""
        try:
            if self._nid is not None:
                _shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
            if self._proc_original:
                _cambiar_wndproc(self._hwnd, GWLP_WNDPROC, self._proc_original)
        except (OSError, ValueError, AttributeError, ctypes.ArgumentError):
            pass
        self.ok = False


def preparar(root, modulo: str):
    """Prepara la ventana principal: icono, tamaño, bandeja y cierre.

    ``modulo`` es "yama" o "control": con qué programa arranca Windows.
    """
    root.resizable(True, True)
    root.minsize(820, 660)
    try:
        if ICONO.exists():
            root.iconbitmap(str(ICONO))
    except Exception:                        # pragma: no cover - cosmético
        pass
    if SOPORTADO:
        try:                                 # agrupa el icono de la barra de tareas
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("yama.control")
        except (OSError, AttributeError):    # pragma: no cover
            pass

    if "--min" in sys.argv:                  # arrancó Windows: empezar escondido
        root.withdraw()

    if not SOPORTADO:
        return None

    bandeja = {"obj": None}

    def abrir():
        root.deiconify()
        root.lift()

    def salir():
        obj = bandeja["obj"]
        if obj is not None:
            obj.quitar()
        root.destroy()

    def cerrar():
        ajustes = cargar_ajustes()
        obj = bandeja["obj"]
        if ajustes.get("bandeja", True) and obj is not None and obj.ok:
            root.withdraw()
        else:
            salir()

    root.protocol("WM_DELETE_WINDOW", cerrar)
    obj = Bandeja(root, abrir, salir)
    bandeja["obj"] = obj
    if not obj.ok:
        # sin icono en la bandeja no hay forma de volver: cerrar cierra
        root.protocol("WM_DELETE_WINDOW", salir)
    return obj


# --- arranque con Windows -----------------------------------------------------

CLAVE_ARRANQUE = r"Software\Microsoft\Windows\CurrentVersion\Run"


def modulo_actual() -> str:
    """El módulo con el que arrancó este programa ("control" o "yama")."""
    return "control" if any(m == "control" or m.startswith("control.")
                            for m in sys.modules) else "yama"


def comando_arranque(modulo: str, carpeta: Path | None = None) -> str:
    """El comando del registro para arrancar con Windows (el .bat con --min).

    Apunta al ``.bat`` y no directo al ``pythonw`` del ``.venv``: el registro
    arranca los programas con otra carpeta de trabajo (System32), así que un
    ``pythonw -m yama`` a ciegas no encontraría el paquete. ``Yama.bat``
    vive junto al paquete yama; ``Control.bat``, en la entrega separada, un
    nivel más arriba: se busca subiendo hasta tres carpetas.
    """
    nombre = "Control.bat" if modulo == "control" else "Yama.bat"
    carpeta = (Path(carpeta) if carpeta is not None
               else Path(__file__).resolve().parent.parent)
    for _ in range(3):
        candidato = carpeta / nombre
        if candidato.exists():
            return f'"{candidato}" --min'
        carpeta = carpeta.parent
    raise OSError(f"No encontré {nombre}: debe vivir junto al programa "
                  "(en la carpeta del paquete yama o hasta dos niveles arriba).")


def activar_arranque(modulo: str):
    """Arrancar con Windows: una entrada en el registro del usuario."""
    if not SOPORTADO:
        return
    import winreg
    comando = comando_arranque(modulo)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_ARRANQUE, 0,
                        winreg.KEY_SET_VALUE) as clave:
        winreg.SetValueEx(clave, NOMBRE_ARRANQUE, 0, winreg.REG_SZ, comando)


def quitar_arranque():
    if not SOPORTADO:
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_ARRANQUE, 0,
                        winreg.KEY_SET_VALUE) as clave:
        try:
            winreg.DeleteValue(clave, NOMBRE_ARRANQUE)
        except FileNotFoundError:
            pass


def arranque_activado() -> bool:
    if not SOPORTADO:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_ARRANQUE) as clave:
            return winreg.QueryValueEx(clave, NOMBRE_ARRANQUE)[0] is not None
    except (FileNotFoundError, OSError):
        return False
