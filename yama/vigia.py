"""Los vigilantes de Windows de las acciones en las teclas G.

Tres piezas:

  - ``GanchoTeclado``: un gancho de teclado de bajo nivel que, con este
    programa abierto, ve TODAS las teclas (también las que reproduce la
    macro de disparo del teclado) y avisa cuando una combinación de una
    acción queda completa.
  - ``pulsar_tecla`` / ``pulsar_mouse``: envían una pulsación real al
    sistema (para los bucles de las acciones).
  - ``escribir_texto``: escribe un texto de golpe con SendInput (para la
    acción «Texto…» de las teclas G).
  - ``VigilaProcesos``: mira cada rato qué programas están corriendo y
    avisa cuando arranca o termina uno de los vigilados (para cargar los
    perfiles por programa).

Solo Windows; en otros sistemas los hilos no reportan nada (las pruebas
corren igual). Las teclas del gancho no se bloquean: la combinación llega
también a Windows, por eso las teclas base se pueden cambiar.
"""
from __future__ import annotations

import sys
import threading

SOPORTADO = sys.platform == "win32"

# --- pulsaciones (SendInput) -------------------------------------------------

MOUSEEVENTF = {
    # (bandera de «abajo», bandera de «arriba»)
    "izq": (0x0002, 0x0004),
    "der": (0x0008, 0x0010),
    "medio": (0x0020, 0x0040),
    "x1": (0x0080, 0x0100),      # mouseData = 1
    "x2": (0x0080, 0x0100),      # mouseData = 2
}
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004   # cada evento lleva un carácter tal cual
KEYEVENTF_SCANCODE = 0x0008

if SOPORTADO:
    import ctypes
    from ctypes import wintypes

    ULONG_PTR = ctypes.c_size_t

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR)]

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT),
                    ("padding", ctypes.c_byte * 24)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("ii", _INPUTUNION)]

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    # Firmas correctas: los handles de los ganchos son punteros de 64 bits
    # que sin restype quedan recortados a 32 (y al quitar el gancho, rompe).
    _user32.SetWindowsHookExW.restype = wintypes.HHOOK
    _user32.SetWindowsHookExW.argtypes = [ctypes.c_int, wintypes.LPVOID,
                                          wintypes.LPVOID, wintypes.DWORD]
    _user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
    _user32.CallNextHookEx.restype = ctypes.c_ssize_t      # LRESULT
    _user32.CallNextHookEx.argtypes = [wintypes.LPVOID, ctypes.c_int,
                                       wintypes.WPARAM, wintypes.LPARAM]

    def pulsar_tecla(vk: int, abajo: bool):
        """Envía una pulsación de tecla (código virtual de Windows)."""
        inp = _INPUT(type=1)
        inp.ii.ki = _KEYBDINPUT(wVk=vk, wScan=0,
                                dwFlags=0 if abajo else KEYEVENTF_KEYUP, time=0,
                                dwExtraInfo=0)
        _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))

    def pulsar_mouse(boton: str, abajo: bool):
        """Envía una pulsación de un botón del mouse (izq, der, medio, x1, x2)."""
        if boton not in MOUSEEVENTF:
            return
        bandera = MOUSEEVENTF[boton][0 if abajo else 1]
        extra = 1 if boton == "x1" else (2 if boton == "x2" else 0)
        inp = _INPUT(type=0)
        inp.ii.mi = _MOUSEINPUT(dx=0, dy=0, mouseData=extra, dwFlags=bandera,
                                 time=0, dwExtraInfo=0)
        _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))

    def _codigo_de_char(ch: str) -> list[int]:
        """El carácter tal cual (o su par sustituto si no cabe en 16 bits)."""
        cp = ord(ch)
        if cp > 0xFFFF:
            cp -= 0x10000
            return [(cp >> 10) + 0xD800, (cp & 0x3FF) + 0xDC00]
        return [cp]

    # Teclas que van con su código virtual y no como carácter Unicode.
    _VK_ESPECIAL = {"\n": 0x0D, "\t": 0x09}

    def escribir_texto(texto: str):
        """Escribe el texto de golpe con SendInput (caracteres Unicode).

        Cada letra viaja como tal (KEYEVENTF_UNICODE): no importa la
        distribución del teclado —ñ, tildes, la @— y no hay esperas entre
        letras, así que no se demora como una macro grabada en el teclado.
        Tampoco pasa por el portapapeles: no deja el texto guardado ahí.
        """
        eventos = []
        for ch in texto.replace("\r\n", "\n"):
            if ch in _VK_ESPECIAL:
                vk = _VK_ESPECIAL[ch]
                eventos.append((vk, 0, 0))
                eventos.append((vk, 0, KEYEVENTF_KEYUP))
                continue
            for unidad in _codigo_de_char(ch):
                eventos.append((0, unidad, KEYEVENTF_UNICODE))
                eventos.append((0, unidad, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
        if not eventos:
            return
        n = len(eventos)
        bloque = (_INPUT * n)()
        for i, (vk, scan, bandera) in enumerate(eventos):
            bloque[i].type = 1
            bloque[i].ii.ki = _KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=bandera,
                                           time=0, dwExtraInfo=0)
        _user32.SendInput(n, bloque, ctypes.sizeof(_INPUT))
else:                                  # pragma: no cover - pruebas sin Windows
    def pulsar_tecla(vk, abajo):      # noqa: D401
        return None

    def pulsar_mouse(boton, abajo):
        return None

    def escribir_texto(texto):
        return None


# --- gancho de teclado ---------------------------------------------------------

if SOPORTADO:
    WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
    WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0104, 0x0105
    WH_KEYBOARD_LL = 13
    LLKHF_INJECTED = 0x10             # lo que enviamos nosotros no cuenta

    from .acciones import clic_detectado, emparejar

    class _KBDLLHOOKSTRUCT(ctypes.Structure):
        _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR)]

    _HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                   wintypes.WPARAM, wintypes.LPARAM)

    class GanchoTeclado(threading.Thread):
        """Vigila todas las teclas y avisa (``("combo", id)`` en la cola)
        cuando una combinación de acción queda completa.

        No bloquea nada: las teclas siguen llegando a Windows.
        """

        def __init__(self, cola):
            super().__init__(daemon=True, name="gancho-teclado")
            self.cola = cola
            self._combos: list[tuple[frozenset, str]] = []
            self._marcas: list[tuple[frozenset, str]] = []
            self._pulsadas: set[int] = set()
            self._parar = threading.Event()
            self._proc = None

        def set_combos(self, combos):
            """[(conjunto de códigos virtuales, id de acción)]."""
            self._combos = list(combos)

        def set_marcas(self, marcas):
            """[(conjunto de códigos virtuales, botón)] de los clics que van
            dentro de las macros («Insertar botón…»)."""
            self._marcas = list(marcas)

        def _callback(self, nCode, wParam, lParam):
            if nCode == 0:
                datos = _KBDLLHOOKSTRUCT.from_address(lParam)
                if not (datos.flags & LLKHF_INJECTED):
                    vk = datos.vkCode
                    if wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                        self._pulsadas.add(vk)
                        iden = emparejar(self._combos, frozenset(self._pulsadas), vk)
                        if iden is not None:
                            self.cola.put(("combo", iden))
                        else:      # ¿un clic de una macro («Insertar botón…»)?
                            boton = clic_detectado(self._marcas,
                                                   frozenset(self._pulsadas), vk)
                            if boton is not None:
                                self.cola.put(("clic", boton))
                    elif wParam in (WM_KEYUP, WM_SYSKEYUP):
                        self._pulsadas.discard(vk)
            return _user32.CallNextHookEx(None, nCode, wParam, lParam)

        def run(self):
            self._proc = _HOOKPROC(self._callback)
            hook = _user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc,
                                             None, 0)
            if not hook:
                return
            msg = wintypes.MSG()
            while not self._parar.is_set():
                # GetMessageW se queda dormido hasta que llegue algo: sin gasto
                if _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) <= 0:
                    break
            _user32.UnhookWindowsHookEx(hook)

        def parar(self):
            self._parar.set()
            if self.is_alive() and SOPORTADO:
                _user32.PostThreadMessageW(self.ident, 0x0012, 0, 0)  # WM_QUIT
else:                                  # pragma: no cover
    class GanchoTeclado(threading.Thread):     # inofensivo sin Windows
        def __init__(self, cola):
            super().__init__(daemon=True, name="gancho-teclado")
            self.cola = cola

        def set_combos(self, combos):
            return None

        def set_marcas(self, marcas):
            return None

        def run(self):
            return None

        def parar(self):
            return None


# --- procesos ----------------------------------------------------------------

if SOPORTADO:
    def procesos_corriendo() -> set:
        """Los nombres (en minúsculas) de los .exe que están corriendo."""
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD)]
        pids = (wintypes.DWORD * 2048)()
        necesarios = wintypes.DWORD()
        nombres = set()
        if not psapi.EnumProcesses(pids, ctypes.sizeof(pids),
                                   ctypes.byref(necesarios)):
            return nombres
        for pid in pids[:necesarios.value // ctypes.sizeof(wintypes.DWORD)]:
            if not pid:
                continue
            handle = kernel32.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED
            if not handle:
                continue
            try:
                buf = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(1024)
                if kernel32.QueryFullProcessImageNameW(handle, 0, buf,
                                                       ctypes.byref(size)):
                    nombre = buf.value.rsplit("\\", 1)[-1].lower()
                    if nombre.endswith(".exe"):
                        nombres.add(nombre)
            finally:
                kernel32.CloseHandle(handle)
        return nombres
else:
    def procesos_corriendo() -> set:   # pragma: no cover
        return set()


class VigilaProcesos(threading.Thread):
    """Avisa (``("inicio"|"fin", exe)`` en la cola) cuando arranca o termina
    uno de los programas vigilados.

    No mira qué ventana está al frente: da igual minimizar o cambiar de
    programa; solo importa que el proceso esté corriendo.
    """

    def __init__(self, cola, intervalo=2.0):
        super().__init__(daemon=True, name="vigila-procesos")
        self.cola = cola
        self.intervalo = intervalo
        self._vigilados: set[str] = set()
        self._vistos: set[str] = set()
        self._parar = threading.Event()

    def vigilar(self, exes):
        """Qué .exe vigilar (los que tienen un perfil asignado)."""
        self._vigilados = {str(e).lower() for e in (exes or set())}
        self._vistos &= self._vigilados

    def run(self):
        if not SOPORTADO:
            return
        while not self._parar.wait(self.intervalo):
            try:
                corriendo = procesos_corriendo()
            except OSError:
                continue
            for exe in self._vigilados & corriendo - self._vistos:
                self._vistos.add(exe)
                self.cola.put(("inicio", exe))
            for exe in self._vistos - corriendo:
                self._vistos.discard(exe)
                self.cola.put(("fin", exe))

    def parar(self):
        self._parar.set()
