"""Acciones del software en las teclas G: abrir programas, bucles y textos.

El teclado no sabe abrir programas ni apretar botones del mouse, así que se
hace en dos partes que encajan solas:

  1. En la tecla G se guarda una MACRO DE DISPARO: una combinación de
     teclas rara (p. ej. Ctrl der. + Shift der. + | + K) con las 3 teclas
     base que quieras más una o más teclas identificadoras de la acción.
     Es tan rara que no pasa nunca de forma manual.
  2. Este programa, mientras esté abierto, vigila el teclado con un
     «gancho» de Windows: cuando ve la combinación exacta, ejecuta la
     acción (abre el programa, o arranca/detiene el bucle).

Las acciones y sus combinaciones viven en este PC (acciones.json); las
asignaciones de cada tecla G (por perfil P1–P3) también. La macro de
disparo se regenera sola al guardar las macros en el teclado.
"""
from __future__ import annotations

import json
import sys
import uuid

from . import macros as mc
from .theme import APP_DIR

FORMATO = "yama-control/acciones/1"
ARCHIVO = APP_DIR / "acciones.json"

MAX_BASE = 3                      # teclas base de la combinación
MIN_INTERVALO, MAX_INTERVALO = 20, 2000    # ms entre vueltas del bucle
MAX_TEXTO = 500                    # caracteres que escribe una acción «Texto…»

# Botones del mouse que un bucle puede apretar (el teclado no puede).
RATON = {
    "izq": "Izquierdo",
    "medio": "Central",
    "der": "Derecho",
    "x1": "X1 (atrás)",
    "x2": "X2 (adelante)",
}

VK_RSHIFT, VK_RCONTROL = 0xA1, 0xA3
# El código virtual que ve el gancho de bajo nivel según la máscara de
# modificador que la macro reproduce (izq. y der. son teclas distintas ahí).
VK_DE_MOD = {
    mc.MOD_LCTRL: 0xA2, mc.MOD_LSHIFT: 0xA0, mc.MOD_LALT: 0xA4, mc.MOD_LWIN: 0x5B,
    mc.MOD_RCTRL: 0xA3, mc.MOD_RSHIFT: 0xA1, mc.MOD_RALT: 0xA5, mc.MOD_RWIN: 0x5C,
}

# Clics del mouse DENTRO de una macro («Insertar botón…»). El teclado no
# tiene botones que apretar, así que la macro manda una combinación rarísima
# —los 3 modificadores derechos (Ctrl der. + Shift der. + AltGr) más el
# número que distingue el botón (1–5)— y el gancho, que la ve llegar, hace
# el clic de verdad con SendInput. Nadie aprieta esos tres juntos a mano,
# así que no se dispara sola. (Sin el Win: Win+número son los atajos de la
# barra de tareas de Windows.)
MARCA_MODS = (mc.MOD_RCTRL, mc.MOD_RSHIFT, mc.MOD_RALT)
MARCA_HID = {"izq": 0x1E, "medio": 0x1F, "der": 0x20, "x1": 0x21, "x2": 0x22}
MARCA_VK = {"izq": 0x31, "medio": 0x32, "der": 0x33, "x1": 0x34, "x2": 0x35}


def eventos_marca(boton: str) -> list[mc.Event]:
    """Los eventos que meten un clic de ``boton`` del mouse en una macro.

    Se presionan los 3 modificadores derechos y el número del botón, y se
    sueltan al revés: 8 eventos. El gancho de Windows ve la combinación
    completa y hace el clic de verdad (este programa abierto, como las
    acciones del software).
    """
    if boton not in MARCA_HID:
        raise ValueError(f"No conozco el botón del mouse: {boton}")
    teclas = [(True, m) for m in MARCA_MODS] + [(False, MARCA_HID[boton])]
    eventos = [mc.Event(mod, code, True, 10) for mod, code in teclas]
    eventos += [mc.Event(mod, code, False, 10) for mod, code in reversed(teclas)]
    return eventos


def combos_marca() -> list[tuple[frozenset, str]]:
    """[(combinación en códigos virtuales, botón)] de los clics, para el gancho."""
    base = frozenset(VK_DE_MOD[m] for m in MARCA_MODS)
    return [(base | {vk}, boton) for boton, vk in MARCA_VK.items()]


def marcas_en_eventos(events: list) -> list[tuple[int, int, str]]:
    """[(posición, largo, botón)] de los clics insertados en una macro.

    Empareja solo (modificador, código, presionada): las esperas pueden
    haber cambiado con ±10 ms y el clic sigue siendo el mismo.
    """
    halladas = []
    for boton in MARCA_HID:
        patron = [(e.is_modifier, e.code, e.down) for e in eventos_marca(boton)]
        n = len(patron)
        i = 0
        while i + n <= len(events):
            trozo = [(e.is_modifier, e.code, e.down) for e in events[i:i + n]]
            # que no se pise con otro ya hallado (por si acaso)
            pisa = any(p < i + n and i < p + l for p, l, _ in halladas)
            if trozo == patron and not pisa:
                halladas.append((i, n, boton))
                i += n
                continue
            i += 1
    halladas.sort()
    return halladas


def clic_detectado(marcas, pulsadas: frozenset, nueva: int) -> str | None:
    """El botón del mouse cuyo marcador quedó completo al pulsar ``nueva``.

    ``marcas`` es [(conjunto de códigos virtuales, botón)]. Las acciones del
    software ganan: si una quedó completa con la misma tecla, no hay clic.
    """
    for vks, boton in marcas:
        if nueva in vks and vks <= pulsadas:
            return boton
    return None


def _hid_a_scan(hid: int):
    """El código de escaneo (set 1) de un HID, según el mapa del Yama."""
    for scan, code in mc.SCAN_TO_HID.items():
        if code == hid:
            return scan
    return None


def _vk_de_hid(hid: int):
    """El código de tecla virtual de Windows para un HID (si se puede saber)."""
    scan = _hid_a_scan(hid)
    if scan is None:
        return 0
    try:
        import ctypes
        return int(ctypes.windll.user32.MapVirtualKeyW(scan & 0xFFFF, 1))  # VSC → VK
    except (AttributeError, OSError):
        return 0


def tecla_por_defecto(mod: bool, hid: int, vk: int, nombre: str) -> dict:
    return {"mod": bool(mod), "hid": int(hid), "vk": int(vk), "nombre": nombre}


def base_por_defecto() -> list[dict]:
    """Las 3 teclas base de fábrica: Ctrl der. + Shift der. + | °.

    El | ° es la tecla que está a la izquierda del 1 en el teclado
    latinoamericano; su código virtual se calcula con el Windows activo.
    """
    return [
        tecla_por_defecto(True, mc.MOD_RCTRL, VK_RCONTROL, "Ctrl der."),
        tecla_por_defecto(True, mc.MOD_RSHIFT, VK_RSHIFT, "Shift der."),
        tecla_por_defecto(False, 0x35, _vk_de_hid(0x35), "| °"),
    ]


def tecla_de_tk(keysym: str, keycode: int) -> dict | None:
    """Una tecla capturada en la ventana (Tk) lista para guardar.

    Guarda el código del teclado (HID o máscara de modificador) y el código
    virtual de Windows con el que se VE esa tecla en el gancho de bajo
    nivel (que distingue Ctrl izq./der., Shift izq./der. …): tiene que ser
    el que la macro va a reproducir de verdad.
    """
    mapeada = mc.tk_key_to_event(keysym, keycode)
    if mapeada is None:
        return None
    es_mod, codigo = mapeada
    if es_mod:
        vk = VK_DE_MOD.get(codigo, 0)
    else:
        vk = keycode or _vk_de_hid(codigo)
    nombre = mc.MOD_NAMES.get(codigo) if es_mod else mc.HID_NAMES.get(codigo, f"Tecla 0x{codigo:02X}")
    return tecla_por_defecto(es_mod, codigo, int(vk or 0), nombre)


def _limpiar_tecla(t) -> dict | None:
    if not isinstance(t, dict):
        return None
    try:
        hid = int(t.get("hid", -1))
    except (TypeError, ValueError):
        return None
    if not 0 <= hid <= 0xFF:
        return None
    nombre = str(t.get("nombre") or "").strip()
    return tecla_por_defecto(bool(t.get("mod")), hid, int(t.get("vk") or 0),
                             nombre or f"Tecla 0x{hid:02X}")


def _limpiar_teclas(lista, tope) -> list[dict]:
    limpias = []
    for t in lista or []:
        t = _limpiar_tecla(t)
        if t is not None and t not in limpias:
            limpias.append(t)
        if len(limpias) >= tope:
            break
    return limpias


def describe_teclas(teclas: list[dict]) -> str:
    return " + ".join(t["nombre"] for t in teclas) or "—"


def nombre_macro(accion: dict) -> str:
    prefijos = {"programa": "Abrir: ", "bucle": "Bucle: ", "texto": "Texto: "}
    return prefijos[accion["tipo"]] + accion["nombre"]


def corre_programa(accion: dict, corriendo) -> bool:
    """¿El programa de una acción «Texto…» está en los .exe que corren?

    ``corriendo`` son los nombres en minúsculas que reporta
    ``vigia.procesos_corriendo()``; la acción solo escribe si este da True.
    """
    return str(accion.get("programa") or "").lower() in corriendo


_ESCAPES = {"n": "\n", "t": "\t", "r": "\r"}


def convertir_escapes(texto: str) -> str:
    """Los escapes escritos a mano: «\\n» → Enter, «\\t» → Tab, «\\r» → retorno.

    El campo del diálogo es de una línea, así que los saltos de línea se
    escriben literalmente con dos caracteres («\\» y «n») y aquí se
    convierten al carácter de verdad. Cualquier otra barra va tal cual.
    """
    out = []
    i = 0
    while i < len(texto):
        ch = texto[i]
        if ch == "\\" and i + 1 < len(texto) and texto[i + 1] in _ESCAPES:
            out.append(_ESCAPES[texto[i + 1]])
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def mostrar_escapes(texto: str) -> str:
    """Al revés que ``convertir_escapes``: para mostrar el texto en el campo."""
    return (texto.replace("\r", "\\r").replace("\n", "\\n")
                 .replace("\t", "\\t"))


class Acciones:
    """Las acciones del software y qué tecla G las dispara, por perfil.

    ``asignaciones`` es ``{"0": {"10": "<id>"}}``: perfil P1, tecla G10,
    acción con ese id. Las teclas G sin acción siguen apuntando a una macro
    normal (o a nada), como siempre.
    """

    def __init__(self):
        self.base: list[dict] = []
        self.items: list[dict] = []
        self.asignaciones: dict[str, dict[str, str]] = {}
        self.load()

    # --- persistencia ------------------------------------------------------

    def load(self):
        self.base, self.items, self.asignaciones = [], [], {}
        try:
            data = json.loads(ARCHIVO.read_text(encoding="utf-8"))
            if data.get("format") != FORMATO:
                return
        except (OSError, ValueError):
            data = {}
        self.base = _limpiar_teclas(data.get("base"), MAX_BASE) or base_por_defecto()
        for item in data.get("acciones", []):
            accion = self.sanitize(item)
            if accion is not None:
                self.items.append(accion)
        asignaciones = data.get("asignaciones")
        if isinstance(asignaciones, dict):
            for perfil, teclas in asignaciones.items():
                if isinstance(teclas, dict) and perfil.isdigit():
                    validas = {str(n): iden for n, iden in teclas.items()
                               if n.isdigit() and self.por_id(iden)}
                    if validas:
                        self.asignaciones[str(perfil)] = validas
        if not self.base:
            self.base = base_por_defecto()

    def save(self):
        APP_DIR.mkdir(parents=True, exist_ok=True)
        ARCHIVO.write_text(json.dumps(
            {"format": FORMATO, "base": self.base, "acciones": self.items,
             "asignaciones": self.asignaciones}, indent=1, ensure_ascii=False),
            encoding="utf-8")

    # --- acciones ----------------------------------------------------------

    @staticmethod
    def sanitize(item) -> dict | None:
        """Una acción en forma de guardar (None si no tiene sentido)."""
        if not isinstance(item, dict):
            return None
        tipo = item.get("tipo")
        if tipo not in ("programa", "bucle", "texto"):
            return None
        nombre = str(item.get("nombre") or "").strip()
        teclas = _limpiar_teclas(item.get("teclas"), 4)
        iden = str(item.get("id") or "").strip() or uuid.uuid4().hex[:8]
        if not nombre or not teclas:
            return None
        accion = {"id": iden, "tipo": tipo, "nombre": nombre[:40], "teclas": teclas}
        if tipo == "programa":
            ruta = str(item.get("ruta") or "").strip()
            if not ruta:
                return None
            accion["ruta"] = ruta
        elif tipo == "texto":
            programa = str(item.get("programa") or "").strip().lower()
            if not programa:
                return None
            if "." not in programa:
                programa += ".exe"       # «KeePass» → «keepass.exe»
            texto = str(item.get("texto") or "").replace("\r\n", "\n")
            if not texto.strip():
                return None
            accion["programa"] = programa
            accion["texto"] = texto[:MAX_TEXTO]
        else:
            intervalo = item.get("intervalo", 60)
            try:
                intervalo = max(MIN_INTERVALO, min(int(intervalo), MAX_INTERVALO))
            except (TypeError, ValueError):
                intervalo = 60
            accion["intervalo"] = intervalo
            tecla = _limpiar_tecla(item.get("tecla"))
            mouse = item.get("mouse")
            mouse = mouse if mouse in RATON else None
            if tecla is None and not mouse:
                return None
            accion["tecla"] = tecla
            accion["mouse"] = mouse
        return accion

    def por_id(self, iden) -> dict | None:
        return next((a for a in self.items if a["id"] == iden), None)

    # --- combinaciones y macros ----------------------------------------------

    def teclas_de(self, accion: dict) -> list[dict]:
        """Todas las teclas de la combinación: base + identificadoras."""
        return list(self.base) + list(accion["teclas"])

    def combo(self, accion: dict) -> frozenset:
        """La combinación en códigos virtuales de Windows (para detectarla)."""
        return frozenset(t["vk"] for t in self.teclas_de(accion) if t["vk"])

    def combos(self) -> list[tuple[frozenset, str]]:
        return [(self.combo(a), a["id"]) for a in self.items if len(self.combo(a)) > 1]

    def en_uso(self, teclas: list[dict], excepto: str | None = None) -> dict | None:
        """¿Otra acción usa ya esta combinación exacta? (para avisar al definir.)"""
        combo = frozenset(t["vk"] for t in (list(self.base) + list(teclas)) if t["vk"])
        for accion in self.items:
            if accion["id"] != excepto and self.combo(accion) == combo:
                return accion
        return None

    def macro_de(self, accion: dict) -> mc.Macro:
        """La macro de disparo que va en la tecla G (la combinación tal cual)."""
        teclas = self.teclas_de(accion)
        eventos = [mc.Event(t["mod"], t["hid"], True, 10) for t in teclas]
        eventos += [mc.Event(t["mod"], t["hid"], False, 10) for t in reversed(teclas)]
        return mc.Macro(nombre_macro(accion), eventos, repeat=1)

    def id_de_macro(self, macro: "mc.Macro") -> str | None:
        """La acción a la que pertenece una macro leída del teclado."""
        for accion in self.items:
            if macro.name == nombre_macro(accion):
                return accion["id"]
        return None

    def usadas(self) -> set[str]:
        """Los id de las acciones asignadas a alguna tecla G en algún perfil."""
        usadas = set()
        for teclas in self.asignaciones.values():
            usadas.update(teclas.values())
        return usadas

    # --- asignaciones por perfil ----------------------------------------------

    def asignada(self, perfil: int, n: int) -> dict | None:
        iden = self.asignaciones.get(str(perfil), {}).get(str(n))
        return self.por_id(iden) if iden else None

    def asignar(self, perfil: int, n: int, accion: dict | None):
        """Pone (o quita con None) la acción en la tecla G n del perfil."""
        teclas = self.asignaciones.setdefault(str(perfil), {})
        if accion is None:
            teclas.pop(str(n), None)
        else:
            teclas[str(n)] = accion["id"]
        if not teclas:
            self.asignaciones.pop(str(perfil), None)


def emparejar(combos, pulsadas: frozenset, nueva: int) -> str | None:
    """El id de la acción cuya combinación quedó completa al pulsar ``nueva``.

    ``combos`` es [(conjunto de vk, id)]. Gana la combinación más larga si
    varias quedan completas a la vez.
    """
    mejor = None
    for vks, iden in combos:
        if nueva in vks and vks <= pulsadas:
            if mejor is None or len(vks) > len(mejor[0]):
                mejor = (vks, iden)
    return mejor[1] if mejor else None
