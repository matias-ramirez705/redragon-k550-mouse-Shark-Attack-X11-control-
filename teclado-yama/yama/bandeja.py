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

El icono vive en una ventanita OCULTA propia de este programa, con su
propio procedimiento de ventana. Antes colgaba de la ventana de Tk
cambiándole su procedimiento con SetWindowLongPtr: si Tk reorganizaba su
ventana por dentro, los clics del icono se perdían y la ventana escondida
ya no volvía a abrirse (parecía que el programa se cerraba al tocar el
icono). Además, los clics no se ejecutan desde el mensaje de Windows
(reentrar en Tk así no es de fiar): se apuntan en una cola y la ventana
principal los ejecuta en su propio hilo.

Solo Windows; en otros sistemas ``preparar`` no hace nada de esto y cerrar
cierra de verdad.
"""
from __future__ import annotations

import queue
import sys
import tkinter as tk
from pathlib import Path

from .theme import ICONO, cargar_ajustes

SOPORTADO = sys.platform == "win32"
NOMBRE_ARRANQUE = "YamaControl"
POLL_MS = 150                # cada cuánto recoge la ventana principal los clics

if SOPORTADO:
    import ctypes
    import ctypes.wintypes as wintypes

    WM_NULL, WM_DESTROY = 0x0000, 0x0002
    WM_APP_TRAY = 0x8000 + 1          # mensaje que avisa desde el icono
    WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP = 0x0202, 0x0203, 0x0205
    NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
    NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x01, 0x02, 0x04
    IMAGE_ICON, LR_LOADFROMFILE = 1, 0x0010
    # menú del clic derecho y la ventana oculta del icono
    MF_STRING, MF_SEPARATOR = 0x0000, 0x0800
    TPM_RIGHTBUTTON, TPM_BOTTOMALIGN = 0x0002, 0x0020
    TPM_NONOTIFY, TPM_RETURNCMD = 0x0080, 0x0100
    WS_OVERLAPPEDWINDOW, WS_EX_TOOLWINDOW = 0x00CF0000, 0x00000080

    class _NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND),
                    ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
                    ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HANDLE),
                    ("szTip", ctypes.c_wchar * 128), ("dwState", wintypes.DWORD),
                    ("dwStateMask", wintypes.DWORD),
                    ("szInfo", ctypes.c_wchar * 256), ("uVersion", wintypes.UINT),
                    ("guidItem", ctypes.c_byte * 16)]

    _WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                  wintypes.WPARAM, wintypes.LPARAM)

    class _WNDCLASSEXW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT),
                    ("lpfnWndProc", _WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HANDLE), ("hCursor", wintypes.HANDLE),
                    ("hbrBackground", wintypes.HANDLE), ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HANDLE)]

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    # Firmas correctas de las funciones que tocan punteros. Sin esto, ctypes
    # recorta los punteros de 64 bits a 32 bits.
    _user32.LoadIconW.restype = wintypes.HICON
    _user32.LoadImageW.restype = wintypes.HANDLE
    _kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    _kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    _user32.RegisterClassExW.restype = wintypes.ATOM
    _user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
    _user32.CreateWindowExW.restype = wintypes.HWND
    _user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    _user32.DestroyWindow.restype = wintypes.BOOL
    _user32.DestroyWindow.argtypes = [wintypes.HWND]
    _user32.DefWindowProcW.restype = ctypes.c_ssize_t        # LRESULT
    _user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                       wintypes.WPARAM, wintypes.LPARAM]
    _user32.CreatePopupMenu.restype = wintypes.HMENU
    _user32.AppendMenuW.restype = wintypes.BOOL
    _user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT,
                                    ctypes.c_size_t, wintypes.LPCWSTR]
    _user32.DestroyMenu.restype = wintypes.BOOL
    _user32.DestroyMenu.argtypes = [wintypes.HMENU]
    _user32.TrackPopupMenu.restype = wintypes.BOOL
    _user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                       wintypes.LPVOID]
    _user32.PostMessageW.restype = wintypes.BOOL
    _user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                     wintypes.WPARAM, wintypes.LPARAM]
    _user32.SetForegroundWindow.restype = wintypes.BOOL
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.GetCursorPos.argtypes = [wintypes.LPPOINT]

    _CLASE = "YamaControlBandeja"     # clase de la ventana oculta del icono
    _CLASE_ATOMO = None               # se registra una vez por proceso
    _INSTANCIA = None                 # el HINSTANCE del programa
    _BANDEJAS: dict = {}              # hwnd → Bandeja (para el procedimiento)

    def _wndproc_bandeja(hwnd, msg, wparam, lparam):
        """El procedimiento de la ventanita del icono: enruta y NADA más.

        Nunca toca Tk/Tcl desde aquí (reentrar en Tk en medio de un mensaje
        de Windows no es de fiar): los clics se apuntan y los ejecuta
        ``Bandeja._poll`` en el hilo de la interfaz.
        """
        obj = _BANDEJAS.get(hwnd)
        if obj is not None:
            if msg == WM_APP_TRAY:
                if lparam in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    obj._aviso("abrir")
                elif lparam == WM_RBUTTONUP:
                    obj._menu()
                return 0
            if msg == WM_DESTROY:
                _BANDEJAS.pop(hwnd, None)
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    _WNDPROC_BANDEJA = _WNDPROC(_wndproc_bandeja)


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


def _crear_ventana():
    """La ventanita OCULTA propia del icono (y su clase, una sola vez)."""
    global _CLASE_ATOMO, _INSTANCIA
    if _CLASE_ATOMO is None:
        _INSTANCIA = _kernel32.GetModuleHandleW(None)
        clase = _WNDCLASSEXW()
        clase.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        clase.lpfnWndProc = _WNDPROC_BANDEJA
        clase.hInstance = _INSTANCIA
        clase.lpszClassName = _CLASE
        _CLASE_ATOMO = _user32.RegisterClassExW(ctypes.byref(clase))
        if not _CLASE_ATOMO:
            raise OSError("no pude registrar la ventana de la bandeja")
    hwnd = _user32.CreateWindowExW(
        WS_EX_TOOLWINDOW, _CLASE, "YamaControl — bandeja", WS_OVERLAPPEDWINDOW,
        0, 0, 0, 0, None, None, _INSTANCIA, None)
    if not hwnd:
        raise OSError("no pude crear la ventana de la bandeja")
    return hwnd


class Bandeja:
    """El icono del área de notificación, en una ventana propia y oculta."""

    def __init__(self, root, al_abrir, al_salir, consejo="Redragon Yama — control"):
        self.root = root
        self.al_abrir = al_abrir
        self.al_salir = al_salir
        self._cola: queue.Queue = queue.Queue()
        self._nid = None
        self._poll_id = None
        self.hwnd = None
        self.ok = False
        try:
            self._instalar(consejo)
            self.ok = True
            self._poll_id = root.after(POLL_MS, self._poll)
        except (OSError, ValueError, AttributeError, ctypes.ArgumentError):
            self.quitar()          # sin bandeja se puede seguir usando todo

    def _instalar(self, consejo):
        self.hwnd = _crear_ventana()
        _BANDEJAS[self.hwnd] = self
        self._nid = _NOTIFYICONDATAW()
        self._nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        self._nid.hWnd = self.hwnd
        self._nid.uID = 1
        self._nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        self._nid.uCallbackMessage = WM_APP_TRAY
        self._nid.hIcon = _icono()
        self._nid.szTip = consejo[:127]
        if not _shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid)):
            raise OSError("no pude poner el icono en la bandeja")

    # --- clics: de la ventana de Windows a la de Tk -----------------------

    def _aviso(self, que):
        """Apunta un clic del icono (llamado desde el procedimiento)."""
        self._cola.put(que)

    def _poll(self):
        """Ejecuta los clics apuntados, en el hilo de la interfaz."""
        self._poll_id = None
        try:
            while True:
                try:
                    que = self._cola.get_nowait()
                except queue.Empty:
                    break
                if que == "abrir":
                    self.al_abrir()
                elif que == "salir":
                    self.al_salir()
                    return                 # el programa se cerró del todo
        finally:
            if self.ok and self._poll_id is None:
                try:
                    self._poll_id = self.root.after(POLL_MS, self._poll)
                except tk.TclError:        # la ventana principal ya no está
                    self.ok = False

    def _menu(self):
        """El menú del clic derecho: abrir la ventana o cerrar del todo."""
        menu = _user32.CreatePopupMenu()
        if not menu:
            return
        _user32.AppendMenuW(menu, MF_STRING, 1, "Abrir ventana")
        _user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        _user32.AppendMenuW(menu, MF_STRING, 2, "Cerrar programa")
        _user32.SetForegroundWindow(self.hwnd)   # para que se cierre solo al irse
        pt = wintypes.POINT()
        _user32.GetCursorPos(ctypes.byref(pt))
        elegido = _user32.TrackPopupMenu(
            menu, TPM_RIGHTBUTTON | TPM_BOTTOMALIGN | TPM_NONOTIFY | TPM_RETURNCMD,
            pt.x, pt.y, 0, self.hwnd, None)
        _user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        _user32.DestroyMenu(menu)
        if elegido == 1:
            self._aviso("abrir")
        elif elegido == 2:
            self._aviso("salir")

    def quitar(self):
        """Saca el icono, cierra su ventana y deja de mirar los clics."""
        self.ok = False
        if self._poll_id is not None:
            try:
                self.root.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        try:
            if self._nid is not None:
                _shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
            if self.hwnd:
                _BANDEJAS.pop(self.hwnd, None)
                _user32.DestroyWindow(self.hwnd)
        except (OSError, ValueError, AttributeError, ctypes.ArgumentError):
            pass
        self._nid = None
        self.hwnd = None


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
