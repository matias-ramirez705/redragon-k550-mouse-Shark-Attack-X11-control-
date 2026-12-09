"""Perfiles por programa: al arrancar un programa, cargar su perfil.

Como hace iCUE, pero según lo pedido: no importa qué ventana está al
frente (minimizar el juego no cambia nada); el cambio ocurre cuando el
PROGRAMA ARRANCA y al CERRARSE se aplica el perfil que se haya elegido
(«al cerrarse»), o nada si no se eligió ninguno.

``MotorProgramas`` decide qué hacer (puro, sin hardware, para poder
probarlo); la ventana principal lo ejecuta hablando con el teclado:

  1. Al arrancar el primero: se carga su perfil (solo lo que falte: luces,
     colores y macros) en el P1/P2/P3 de destino y el teclado pasa a ese
     perfil. Los demás programas con perfil se quedan EN COLA.
  2. Al cerrar el dueño: manda el siguiente de la cola; si no hay, aplica
     el perfil «al cerrarse» del que cerró (si se eligió) y si no, no
     hace nada.

Los .exe vigilados salen de los perfiles guardados (perfiles.json): cada
perfil puede traer un ``programa``, el P1/P2/P3 ``destino`` donde se carga
y el perfil ``al_cerrar`` que se aplica al cerrarse ese programa
(``None`` = no hacer nada).

Solo Windows (user32/psapi por ctypes, sin dependencias nuevas); en otro
sistema el vigilante no reporta nada.
"""
from __future__ import annotations

import csv
import io
import json
import subprocess
import sys
from pathlib import Path

from . import secciones as secs
from .theme import APP_DIR


def running_exes() -> list[str]:
    """Los .exe en ejecución, ordenados (para elegir en un diálogo)."""
    if sys.platform == "win32":
        try:
            out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True,
                                 text=True, timeout=15, creationflags=0x08000000).stdout
        except (OSError, subprocess.SubprocessError):
            return []
    else:                                   # para probar el diálogo en otros sistemas
        try:
            out = subprocess.run(["ps", "-e", "-o", "comm="], capture_output=True,
                                 text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return []
    names = set()
    for row in csv.reader(io.StringIO(out)):
        if not row:
            continue
        name = row[0].strip().strip('"').lower()
        if not 4 <= len(name) <= 60:
            continue
        if not name.endswith(".exe"):
            if "." in name:              # algo raro: mejor no ofrecerlo
                continue
            name += ".exe"               # nombres sin .exe (pruebas fuera de Windows)
        names.add(name)
    return sorted(names)


def _color_lista(rgb):
    try:
        return [int(max(0, min(255, c))) for c in list(rgb)[:3]]
    except (TypeError, ValueError):
        return [0, 0, 0]


def sanitizar_perfil(rule: dict) -> dict:
    """Deja un perfil (luces + colores + secciones + G + programa) en forma
    de guardar y de comparar."""
    luces = dict(rule.get("luces") or {})
    luces["color"] = _color_lista(luces.get("color") or [0, 0, 0])
    for key in ("mode", "brightness", "speed", "direction", "random"):
        try:
            luces[key] = int(luces.get(key, 0))
        except (TypeError, ValueError):
            luces[key] = 0
    colores = rule.get("colores")
    if colores:
        colores = [_color_lista(rgb) for rgb in colores]
    else:
        colores = None
    sec_limp = secs.sanitize(rule.get("secciones"))
    g = {}
    for n in range(1, 13):
        value = (rule.get("g") or {}).get(str(n))
        try:
            g[str(n)] = None if value is None else int(value)
        except (TypeError, ValueError):
            g[str(n)] = None       # una acción no es una macro: queda libre
    # si el perfil llama a un diseño guardado (disenos.json), se respeta:
    # al aplicar se vuelve a leer, así los retoques al diseño llegan solos
    diseno = rule.get("diseno")
    diseno = diseno.strip() if isinstance(diseno, str) and diseno.strip() else None
    programa = rule.get("programa")
    programa = (programa.strip().lower()
                if isinstance(programa, str) and programa.strip() else None)
    destino = rule.get("destino")
    try:
        destino = None if destino is None else max(0, min(2, int(destino)))
    except (TypeError, ValueError):
        destino = None
    # un perfil desactivado existe igual, pero su programa ya no lo aplica
    activo = rule.get("activo", True)
    # perfil que se aplica al CERRARSE su programa (None = no hacer nada)
    al_cerrar = rule.get("al_cerrar")
    al_cerrar = (al_cerrar.strip() if isinstance(al_cerrar, str) and al_cerrar.strip()
                  else None)
    return {"luces": luces, "colores": colores, "secciones": sec_limp, "g": g,
            "diseno": diseno, "programa": programa, "destino": destino,
            "activo": bool(activo), "al_cerrar": al_cerrar}


class MotorProgramas:
    """Decide los cambios de perfil al arrancar y cerrar programas.

    No habla con el teclado: devuelve instrucciones y la ventana principal
    las ejecuta. Así se puede probar todo sin hardware.
    """

    def __init__(self):
        self.cola: list[str] = []          # exes esperando su turno
        self.dueno: str | None = None       # el exe que manda ahora
        self._mapa: dict[str, dict] = {}    # exe → {perfil, destino, al_cerrar…}

    # --- configuración ------------------------------------------------------

    def mapa(self, perfiles_con_programa: dict[str, dict]):
        """{exe: {"perfil": nombre, "destino": 0..2, "al_cerrar": nombre|None,
        "al_cerrar_destino": 0..2|None}}: los programas a vigilar.

        Devuelve una instrucción «aplicar» (el perfil elegido para el
        cierre) si el programa que estaba al mando deja de vigilarse (su
        perfil se desactivó o se le quitó el programa): como si se
        hubiera cerrado.
        """
        viejo = self._mapa.get(self.dueno, {})
        self._mapa = {str(exe).lower(): datos
                      for exe, datos in (perfiles_con_programa or {}).items()}
        # los que ya no se vigilan salen de la cola
        self.cola = [exe for exe in self.cola if exe in self._mapa]
        if self.dueno is not None and self.dueno not in self._mapa:
            dueno = self.dueno
            self.dueno = None
            self.cola = []
            if viejo.get("al_cerrar"):
                return {"hacer": "aplicar", "exe": dueno,
                        "perfil": viejo["al_cerrar"],
                        "destino": viejo.get("al_cerrar_destino"),
                        "motivo": "cierre"}
        return None

    def vigilar(self) -> set[str]:
        return set(self._mapa)

    def reset(self):
        """Todo de vuelta al principio (error de teclado, cambio de mapa…)."""
        self.cola, self.dueno = [], None

    # --- eventos ------------------------------------------------------------

    def inicio(self, exe: str, activo: int) -> dict | None:
        """Arrancó ``exe`` (``activo`` = perfil P1–P3 activo ahora; solo
        informativo: el teclado ya no se devuelve al de antes al cerrar).

        Devuelve la instrucción ``{"hacer": "aplicar", …}`` cuando este
        programa pasa a mandar (nadie más lo hacía), o None si solo se
        encola (o no es de los vigilados).
        """
        exe = str(exe).lower()
        datos = self._mapa.get(exe)
        if datos is None:
            return None
        if self.dueno is None:
            self.dueno = exe
            return {"hacer": "aplicar", "exe": exe, "perfil": datos["perfil"],
                    "destino": datos["destino"]}
        if exe != self.dueno and exe not in self.cola:
            self.cola.append(exe)
        return None

    def fin(self, exe: str) -> dict | None:
        """Se cerró ``exe``. Instrucción para la interfaz, o None.

        Si quien cierra es el que manda: manda el siguiente de la cola; si
        no hay nadie, aplica el perfil elegido «al cerrarse» de ese
        programa (si hay) y si no, NO hace nada (el teclado se queda como
        esté: el cambio de P1/P2/P3 es manual en el teclado).
        """
        exe = str(exe).lower()
        if exe not in self._mapa:
            return None
        if exe == self.dueno:
            while self.cola:
                siguiente = self.cola.pop(0)
                datos = self._mapa[siguiente]
                self.dueno = siguiente
                return {"hacer": "siguiente", "exe": siguiente,
                        "perfil": datos["perfil"], "destino": datos["destino"]}
            datos = self._mapa[exe]
            self.dueno = None
            if datos.get("al_cerrar"):
                return {"hacer": "aplicar", "exe": exe, "perfil": datos["al_cerrar"],
                        "destino": datos.get("al_cerrar_destino"), "motivo": "cierre"}
            return None
        if exe in self.cola:
            self.cola.remove(exe)
        return None
