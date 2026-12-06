"""Perfiles por programa: al arrancar un programa, cargar su perfil.

Como hace iCUE, pero según lo pedido: no importa qué ventana está al
frente (minimizar el juego no cambia nada); el cambio ocurre cuando el
PROGRAMA ARRANCA y se deshace cuando el programa SE CIERRA.

``MotorProgramas`` decide qué hacer (puro, sin hardware, para poder
probarlo); la ventana principal lo ejecuta hablando con el teclado:

  1. Al arrancar el primero: se carga su perfil (solo lo que falte: luces,
     colores y macros) en el P1/P2/P3 de destino y el teclado pasa a ese
     perfil. Los demás programas con perfil se quedan EN COLA.
  2. Al cerrar el dueño: manda el siguiente de la cola; si no hay, se
     vuelve al perfil que había antes de abrir el primero.
  3. Si ese perfil anterior era el mismo P donde se cargó el del programa,
     se restaura también su contenido de antes (una «foto» que se saca
     justo antes de sobrescribirlo).

Los .exe vigilados salen de los perfiles guardados (perfiles.json): cada
perfil puede traer un ``programa`` y el P1/P2/P3 ``destino`` donde se
carga.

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
    return {"luces": luces, "colores": colores, "secciones": sec_limp, "g": g,
            "diseno": diseno, "programa": programa, "destino": destino,
            "activo": bool(activo)}


class MotorProgramas:
    """Decide los cambios de perfil al arrancar y cerrar programas.

    No habla con el teclado: devuelve instrucciones y la ventana principal
    las ejecuta. Así se puede probar todo sin hardware.
    """

    def __init__(self):
        self.cola: list[str] = []          # exes esperando su turno
        self.dueno: str | None = None       # el exe que manda ahora
        self.previo: int | None = None      # perfil activo antes del primero
        self._mapa: dict[str, dict] = {}    # exe → {perfil, destino}
        self._foto: tuple[int, dict] | None = None   # (perfil, contenido de antes)

    # --- configuración ------------------------------------------------------

    def mapa(self, perfiles_con_programa: dict[str, dict]):
        """{exe: {"perfil": nombre, "destino": 0..2}}: los programas a vigilar.

        Devuelve una instrucción «restaurar» si el programa que estaba al
        mando deja de vigilarse (su perfil se desactivó o se le quitó el
        programa): hay que devolver el teclado a lo que había antes.
        """
        self._mapa = {str(exe).lower(): {"perfil": datos.get("perfil"),
                                         "destino": int(datos.get("destino", 0))}
                      for exe, datos in (perfiles_con_programa or {}).items()}
        # los que ya no se vigilan salen de la cola
        self.cola = [exe for exe in self.cola if exe in self._mapa]
        if self.dueno is not None and self.dueno not in self._mapa:
            # como si el programa se hubiera cerrado: restaurar y seguir limpio
            dueno, previo, foto = self.dueno, self.previo, self._foto
            self.dueno, self.previo, self._foto = None, None, None
            self.cola = []
            if previo is not None:
                return {"hacer": "restaurar", "perfil": previo, "foto": foto,
                        "exe": dueno}
        return None

    def vigilar(self) -> set[str]:
        return set(self._mapa)

    def reset(self):
        """Todo de vuelta al principio (error de teclado, cambio de mapa…)."""
        self.cola, self.dueno, self.previo, self._foto = [], None, None, None

    # --- eventos ------------------------------------------------------------

    def inicio(self, exe: str, activo: int) -> dict | None:
        """Arrancó ``exe`` (``activo`` = perfil P1–P3 activo ahora).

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
            self.previo = int(activo)
            return {"hacer": "aplicar", "exe": exe, "perfil": datos["perfil"],
                    "destino": datos["destino"], "previo": int(activo),
                    # si el perfil de destino era el activo, hay que sacar
                    # una foto de lo que tenía antes de sobrescribirlo
                    "fotografiar": datos["destino"] if datos["destino"] == int(activo)
                    else None}
        if exe != self.dueno and exe not in self.cola:
            self.cola.append(exe)
        return None

    def guardar_foto(self, perfil: int, contenido: dict):
        """Guarda lo que había en el perfil antes de cargar el del programa."""
        self._foto = (int(perfil), contenido)

    def fin(self, exe: str) -> dict | None:
        """Se cerró ``exe``. Instrucción para la interfaz, o None."""
        exe = str(exe).lower()
        if exe not in self._mapa:
            return None
        if exe == self.dueno:
            while self.cola:
                siguiente = self.cola.pop(0)
                datos = self._mapa[siguiente]
                self.dueno = siguiente
                # si el siguiente se carga en el perfil de la foto, esa foto
                # ya no sirve (se va a sobrescribir de nuevo)
                if self._foto and self._foto[0] == datos["destino"]:
                    self._foto = None
                return {"hacer": "siguiente", "exe": siguiente,
                        "perfil": datos["perfil"], "destino": datos["destino"]}
            foto, previo = self._foto, self.previo
            self.dueno, self.previo, self._foto = None, None, None
            if previo is None:
                return None
            return {"hacer": "restaurar", "perfil": previo, "foto": foto}
        if exe in self.cola:
            self.cola.remove(exe)
        return None
