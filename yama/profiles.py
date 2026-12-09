"""Perfiles con nombre y el editor compartido (como los perfiles de iCUE).

Un perfil guarda lo mismo que una regla «por programa»: el efecto de
iluminación con sus parámetros, los colores «Personalizado» de cada tecla
y qué macro va en cada tecla G. Además puede llamar a un DISEÑO por su
nombre (``diseno``): su iluminación es la del diseño, así que si lo retocas
después, el perfil usa la versión nueva. Y puede traer un PROGRAMA
asignado (``programa``): ese .exe recibe este perfil en la pestaña «Por
programa». Los perfiles viven en este PC (perfiles.json) y desde la
pestaña «Perfiles» se crean, se ven, se editan, se aplican al teclado
(P1, P2 o P3, el que esté elegido) o se le asigna un programa.

El editor (ProfileEditor) es el mismo para las reglas «por programa» y
para los perfiles con nombre: efecto, brillo, velocidad, dirección,
color, pintura por tecla (en su propia ventana con el teclado dibujado),
secciones, diseños y las 12 teclas G con sus macros.
"""
from __future__ import annotations

import json
import time
import tkinter as tk
from tkinter import colorchooser, ttk

from . import device, disenos, layout
from . import secciones as secs
from .effects import BY_CODE, CUSTOM, DIRECTIONS, EFFECTS, Preview
from .lighting import KeyboardView
from .theme import FIELD, MUTED, PANEL, hex_color

FACTORY = "De fábrica"
PRESETS = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255), (255, 200, 0),
           (0, 255, 255), (255, 0, 255), (255, 80, 0)]
MINI_UNIT = 22            # tamaño del teclado de vista previa
FRAME_MS = 90


class Perfiles:
    """Los perfiles con nombre, guardados en perfiles.json (en este PC)."""

    FORMAT = "yama-control/perfiles/2"

    def __init__(self):
        self.items: dict[str, dict] = {}
        self.load()

    @staticmethod
    def sanitize(data: dict) -> dict:
        """Deja un perfil en forma de guardar (y de comparar)."""
        from .appprofiles import sanitizar_perfil   # mismo formato que las reglas
        return sanitizar_perfil(data)

    def load(self):
        from .theme import APP_DIR
        self.items = {}
        try:
            data = json.loads((APP_DIR / "perfiles.json").read_text(encoding="utf-8"))
            if data.get("format") not in (self.FORMAT, "yama-control/perfiles/1"):
                return
            for nombre, perfil in data.get("perfiles", {}).items():
                try:
                    self.items[str(nombre)] = self.sanitize(perfil)
                except (AttributeError, TypeError, ValueError):
                    continue
        except (OSError, ValueError):
            pass

    def save(self):
        from .theme import APP_DIR
        APP_DIR.mkdir(parents=True, exist_ok=True)
        (APP_DIR / "perfiles.json").write_text(
            json.dumps({"format": self.FORMAT,
                        "perfiles": self.items}, indent=1, ensure_ascii=False),
            encoding="utf-8")

    def nombres(self) -> list[str]:
        return list(self.items)

    def get(self, nombre: str) -> dict | None:
        return self.items.get(nombre)

    def upsert(self, nombre: str, data: dict) -> str:
        """Crea un perfil nuevo; si el nombre está tomado, busca uno libre
        (Perfil, Perfil 2…). Devuelve el nombre con el que quedó."""
        nombre = str(nombre).strip() or "Perfil"
        base, n = nombre, 2
        while nombre in self.items:
            nombre = f"{base} {n}"
            n += 1
        self.items[nombre] = self.sanitize(data)
        return nombre

    def update(self, nombre: str, data: dict):
        """Reemplaza el contenido de un perfil existente."""
        self.items[str(nombre)] = self.sanitize(data)

    def remove(self, nombre: str) -> bool:
        if nombre in self.items:
            del self.items[nombre]
            return True
        return False


class PainterController:
    """Lo que KeyboardView necesita para pintar: la lista de colores de un
    perfil, con su pincel y su deshacer. No toca la pestaña principal."""

    def __init__(self, colors, on_change=None):
        self.tool = tk.StringVar(value="brush")
        self.colors = list(colors)
        self.brush = (255, 0, 0)
        self._undo = []
        self._redo = []
        self.on_change = on_change

    def _avisa(self):
        if self.on_change is not None:
            self.on_change()

    def begin_edit(self):
        self._undo.append(list(self.colors))
        del self._undo[:-40]
        self._redo.clear()

    def paint(self, leds, record=True, color=None):
        if record:
            self.begin_edit()
        for led in leds:
            self.colors[led] = color or self.brush
        self._avisa()

    def set_brush(self, rgb, remember=True):
        self.brush = tuple(rgb)

    def current_colors(self):
        return self.colors

    def undo(self):
        if self._undo:
            self._redo.append(list(self.colors))
            self.colors = self._undo.pop()
            self._avisa()

    def redo(self):
        if self._redo:
            self._undo.append(list(self.colors))
            self.colors = self._redo.pop()
            self._avisa()


class PainterWindow(tk.Toplevel):
    """Ventana para pintar los colores «Personalizado» de un perfil.

    El mismo teclado dibujado de la pestaña de iluminación, editando la
    lista de colores del perfil (no la del teclado). Al pulsar «Listo» se
    devuelve lo pintado con on_save.
    """

    def __init__(self, parent, title, colors, on_save):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=PANEL)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.on_save = on_save
        self.controller = PainterController(colors, on_change=self._avisa_cambio)

        head = ttk.Frame(self, padding=(10, 8))
        head.pack(fill="x")
        ttk.Label(head, text="Pincel").pack(side="left")
        self.brush_swatch = tk.Button(head, width=4, relief="flat",
                                      command=self._pick_brush)
        self.brush_swatch.pack(side="left", padx=(6, 4))
        for rgb in PRESETS:
            tk.Button(head, width=2, relief="flat", bg=hex_color(rgb),
                      command=lambda c=rgb: self.set_brush(c)).pack(side="left", padx=1)
        ttk.Radiobutton(head, text="Pincel", value="brush",
                        variable=self.controller.tool).pack(side="left", padx=(12, 0))
        ttk.Radiobutton(head, text="Rectángulo", value="rect",
                        variable=self.controller.tool).pack(side="left", padx=4)
        for name, leds in layout.GROUPS.items():
            ttk.Button(head, text=name,
                       command=lambda l=leds: self.controller.paint(l)).pack(side="left", padx=1)
        ttk.Button(head, text="Todo",
                   command=lambda: self.controller.paint(layout.ALL_LEDS)).pack(side="left", padx=1)
        ttk.Button(head, text="Apagar todo", command=self._clear).pack(side="left", padx=1)
        ttk.Button(head, text="Deshacer", command=self.controller.undo).pack(side="right", padx=2)
        ttk.Button(head, text="Rehacer", command=self.controller.redo).pack(side="right", padx=2)

        self.kb = KeyboardView(self, self.controller)
        self.kb.pack(padx=10, pady=6)
        ttk.Label(self, foreground=MUTED, text=(
            "Clic o arrastrar pinta; con Rectángulo pintas una zona; clic derecho en una "
            "tecla toma su color.")).pack(pady=(0, 4))

        bar = ttk.Frame(self, padding=(10, 6))
        bar.pack(fill="x")
        ttk.Button(bar, text="Listo", style="Accent.TButton",
                   command=self._done).pack(side="right")
        ttk.Button(bar, text="Cancelar", command=self.destroy).pack(side="right", padx=6)
        self.bind("<Escape>", lambda e: self.destroy())
        self.set_brush(self.controller.brush)
        self.kb.show_keys(self.controller.current_colors())

    def set_brush(self, rgb):
        self.controller.set_brush(rgb)
        self.brush_swatch.configure(bg=hex_color(self.controller.brush))

    def _pick_brush(self):
        rgb, _ = colorchooser.askcolor(hex_color(self.controller.brush), parent=self)
        if rgb:
            self.set_brush(tuple(int(v) for v in rgb))

    def _clear(self):
        self.controller.begin_edit()
        self.controller.colors = [(0, 0, 0)] * device.LED_COUNT
        self._avisa_cambio()

    def _avisa_cambio(self):
        self.kb.show_keys(self.controller.current_colors())

    def _done(self):
        if self.on_save is not None:
            self.on_save(list(self.controller.current_colors()))
        self.destroy()


class ProfileEditor(ttk.Frame):
    """Editor de un perfil: efecto de luces, colores por tecla y macros G.

    Se usa igual para una regla «por programa» (pestaña Por programa) y
    para un perfil con nombre (pestaña Perfiles). El contenido es
    ``{"luces": {...}, "colores": [...] | None, "g": {"1": índice|None, …}}``
    — el mismo formato que las reglas por programa.
    """

    def __init__(self, parent, app, on_change=None):
        super().__init__(parent, padding=6)
        self.app = app
        self._dirty = False
        self._on_change = on_change
        self._colores = [(0, 0, 0)] * device.LED_COUNT
        self._secciones = None
        self._diseno = None            # nombre del diseño cargado (o None)
        self._g = {n: None for n in range(1, 13)}
        self._code = EFFECTS[0].code
        self._cargando = False

        self._build_controls()
        self.kb = KeyboardView(self, self, unit=MINI_UNIT, readonly=True)
        self.kb.pack(pady=(4, 0))
        self.actions = ttk.Frame(self)          # el dueño pone aquí sus botones
        self.actions.pack(fill="x", pady=(6, 0))

        self.preview = Preview()
        self.t0 = time.monotonic()
        self.animate = tk.BooleanVar(value=True)
        ttk.Checkbutton(self, text="Vista previa animada", variable=self.animate,
                        command=self._redraw).pack(anchor="w", pady=(4, 0))
        self.after(FRAME_MS, self._tick)

    # --- construcción -----------------------------------------------------

    def _build_controls(self):
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Label(row, text="Efecto").grid(row=0, column=0, sticky="w")
        self.mode_box = ttk.Combobox(row, state="readonly", width=24,
                                     values=[e.name for e in EFFECTS])
        self.mode_box.grid(row=1, column=0, sticky="w", padx=(0, 14))
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self._effect_changed())

        # diseños guardados: un menú aparte de los efectos del teclado, igual
        # que en la pestaña de iluminación. Elegir uno carga su efecto, sus
        # colores y sus secciones AQUÍ (las teclas G no se tocan).
        drow = ttk.Frame(self)
        drow.pack(fill="x", pady=(6, 2))
        ttk.Label(drow, text="Diseño:").pack(side="left")
        self.design_box = ttk.Combobox(drow, state="readonly", width=22)
        self.design_box.pack(side="left", padx=6)
        self.design_box.bind("<<ComboboxSelected>>", lambda e: self._apply_design())
        ttk.Button(drow, text="Guardar como diseño…",
                   command=self._save_as_design).pack(side="left", padx=4)
        ttk.Label(self, foreground=MUTED, text=(
            "Los diseños guardados (pestaña Iluminación) valen aquí como estilo "
            "de luces."), wraplength=420, justify="left").pack(anchor="w")
        self.refresh_designs()

        ttk.Label(row, text="Brillo").grid(row=0, column=1, sticky="w")
        self.bright = tk.IntVar(value=4)
        ttk.Scale(row, from_=0, to=4, variable=self.bright, length=90,
                  command=lambda v: self._scaled(self.bright, v)).grid(
            row=1, column=1, padx=(0, 14))

        self.speed_label = ttk.Label(row, text="Velocidad")
        self.speed_label.grid(row=0, column=2, sticky="w")
        self.speed = tk.IntVar(value=3)
        self.speed_scale = ttk.Scale(row, from_=0, to=5, variable=self.speed, length=90,
                                      command=lambda v: self._scaled(self.speed, v))
        self.speed_scale.grid(row=1, column=2, padx=(0, 14))

        self.dir_label = ttk.Label(row, text="Dirección")
        self.dir_label.grid(row=0, column=3, sticky="w")
        self.dir_box = ttk.Combobox(row, state="readonly", width=20)
        self.dir_box.grid(row=1, column=3, padx=(0, 14))
        self.dir_box.bind("<<ComboboxSelected>>", lambda e: self._changed())

        self.color_label = ttk.Label(row, text="Color del efecto")
        self.color_label.grid(row=0, column=4, sticky="w")
        self.effect_color = (255, 0, 0)
        self.effect_swatch = tk.Button(row, width=4, relief="flat",
                                       command=self._pick_effect_color)
        self.effect_swatch.grid(row=1, column=4, sticky="w")
        self.random_var = tk.BooleanVar(value=False)
        self.random_check = ttk.Checkbutton(row, text="Multicolor", variable=self.random_var,
                                            command=self._changed)
        self.random_check.grid(row=1, column=5, sticky="w", padx=(8, 0))

        paint = ttk.Frame(self)
        paint.pack(fill="x", pady=(6, 2))
        ttk.Label(paint, text="Colores por tecla:").pack(side="left")
        ttk.Button(paint, text="Pintar teclas…",
                    command=self._open_painter).pack(side="left", padx=6)
        ttk.Button(paint, text="Secciones…",
                    command=self._open_sections).pack(side="left")
        self.paint_hint = ttk.Label(paint, text="", foreground=MUTED)
        self.paint_hint.pack(side="left")

        gframe = ttk.Frame(self)
        gframe.pack(fill="x", pady=(8, 2))
        ttk.Label(gframe, text="Teclas G (macro que ejecuta cada una):").grid(
            row=0, column=0, columnspan=6, sticky="w")
        self.g_boxes = {}
        for n in range(1, 13):
            r, c = (1, n - 1) if n <= 6 else (3, n - 7)
            ttk.Label(gframe, text=f"G{n}").grid(row=r, column=c, sticky="w", padx=3)
            box = ttk.Combobox(gframe, state="readonly", width=10)
            box.grid(row=r + 1, column=c, padx=3, pady=(0, 6))
            box.bind("<<ComboboxSelected>>", lambda e, n=n: self._g_chosen(n))
            self.g_boxes[n] = box
        self.refresh_macros()

    # --- estado ------------------------------------------------------------

    def current_effect(self):
        from .effects import BY_NAME
        return BY_NAME.get(self.mode_box.get(), EFFECTS[0])

    def current_direction(self) -> int:
        eff = self.current_effect()
        for value, name in DIRECTIONS.get(eff.direction or "lr", []):
            if name == self.dir_box.get():
                return value
        return 0

    def is_dirty(self) -> bool:
        return self._dirty

    def _changed(self, *_):
        if self._cargando:
            return
        self._dirty = True
        if self._diseno is not None:       # se retozó a mano: ya no es el diseño
            self._diseno = None
            self.design_box.set("")
        self._update_controls()
        self._redraw()
        if self._on_change is not None:
            self._on_change(True)

    def _scaled(self, var, value):
        var.set(round(float(value)))
        self._changed()

    def _effect_changed(self):
        self._code = self.current_effect().code
        self._changed()

    def _g_chosen(self, n):
        if self._cargando:
            return
        value = self.g_boxes[n].get()
        self._g[n] = None if value == FACTORY else int(value.split(".")[0]) - 1
        self._dirty = True
        if self._on_change is not None:
            self._on_change(True)

    # --- cargar y recoger ----------------------------------------------------

    def set_data(self, data: dict):
        """Carga un perfil (regla o guardado) en los controles."""
        self._cargando = True
        luces = data.get("luces") or {}
        eff = BY_CODE.get(int(luces.get("mode", 0)), EFFECTS[0])
        self._code = eff.code
        self.mode_box.set(eff.name)
        self.bright.set(min(int(luces.get("brightness", 4)), 4))
        self.speed.set(5 - min(int(luces.get("speed", 2)), 5))
        self.random_var.set(bool(luces.get("random", 0)))
        self.effect_color = tuple(int(v) for v in (luces.get("color") or (255, 0, 0)))
        colores = data.get("colores")
        self._colores = ([tuple(int(v) for v in rgb) for rgb in colores]
                         if colores and len(colores) == device.LED_COUNT
                         else [(0, 0, 0)] * device.LED_COUNT)
        self._secciones = secs.sanitize(data.get("secciones"))
        if self._secciones is not None and eff.code == CUSTOM:
            snap = secs.snapshot(self._secciones)
            if snap is not None:
                self._colores = snap
        self._diseno = (data.get("diseno") or None) if isinstance(data, dict) else None
        self._g = {n: (data.get("g") or {}).get(str(n)) for n in range(1, 13)}
        self._show_g()
        self._update_controls(direction=int(luces.get("direction", 0)))
        self._redraw()
        self.design_box.set(self._diseno or "")
        self._dirty = False
        self._cargando = False
        if self._on_change is not None:
            self._on_change(False)

    def get_data(self) -> dict:
        """El perfil tal como está en los controles."""
        eff = self.current_effect()
        luces = dict(mode=eff.code, brightness=self.bright.get(),
                     speed=5 - self.speed.get(), direction=self.current_direction(),
                     random=int(self.random_var.get() or eff.code == 0x12),
                     color=list(self.effect_color))
        secciones_val = None
        if eff.code == CUSTOM and self._secciones:
            secciones_val = [dict(s) for s in self._secciones]
        colores = None
        if eff.code == CUSTOM:
            if secciones_val is not None:
                snap = secs.snapshot(secciones_val)
                if snap is not None:
                    self._colores = snap
            colores = [list(c) for c in self._colores]
        return {"luces": luces, "colores": colores, "secciones": secciones_val,
                "diseno": self._diseno,
                "g": {str(n): self._g[n] for n in range(1, 13)}}

    def refresh_macros(self):
        """Actualiza la lista de macros de las teclas G (cambia el editor)."""
        valores = [FACTORY] + [f"{i + 1}. {m.name}" for i, m in enumerate(self.app.macros)]
        for n, box in self.g_boxes.items():
            box.configure(values=valores)
        self._show_g()

    def refresh_effect_names(self, keep_code=None):
        """Actualiza la lista de efectos (tras renombrar alguno)."""
        keep_code = self._code if keep_code is None else keep_code
        self.mode_box.configure(values=[e.name for e in EFFECTS])
        self.mode_box.set(BY_CODE.get(keep_code, EFFECTS[0]).name)
        self._update_controls()
        self._redraw()

    def refresh_designs(self, select=None):
        """Actualiza la lista de diseños (tras guardar o borrar alguno)."""
        nombres = disenos.nombres()
        self.design_box.configure(values=nombres)
        if select in nombres:
            self.design_box.set(select)
        elif self.design_box.get() not in nombres:
            self.design_box.set("")

    # --- diseños -----------------------------------------------------------

    def _apply_design(self):
        """Carga aquí el diseño elegido: efecto, colores y secciones.

        Las teclas G quedan como estaban; el perfil queda «llamando» al
        diseño por su nombre, así que los retoques posteriores al diseño
        llegan solos cuando se aplique.
        """
        nombre = self.design_box.get()
        dis = disenos.leer(nombre)
        if not dis:
            self.design_box.set("")
            return
        data = {**disenos.to_editor(dis),
                "g": {str(n): self._g[n] for n in range(1, 13)},
                "diseno": nombre}
        self.set_data(data)
        self._dirty = True
        self._redraw()
        if self._on_change is not None:
            self._on_change(True)

    def _save_as_design(self):
        """Guarda lo que hay aquí como diseño (disenos.json)."""
        from tkinter import simpledialog
        nombre = simpledialog.askstring(
            "Guardar diseño", "Nombre del diseño:", parent=self,
            initialvalue=self._diseno or self.design_box.get())
        if not nombre:
            return
        data = self.get_data()
        disenos.guardar(nombre, data["luces"], data["colores"] or [],
                        data["secciones"])
        self._diseno = nombre.strip() or "Diseño"
        self.refresh_designs(select=self._diseno)
        aviso = getattr(self.app, "on_designs_changed", None)
        if aviso is not None:
            aviso(self._diseno)
        if getattr(self.app, "status", None) is not None:
            self.app.status.set(f"Diseño «{self._diseno}» guardado: también está en "
                                "la pestaña de iluminación y en los otros editores.")

    def _show_g(self):
        valores = self.g_boxes[1].cget("values") if self.g_boxes else []
        for n, box in self.g_boxes.items():
            idx = self._g[n]
            box.set(valores[idx + 1] if idx is not None and idx + 1 < len(valores)
                    else FACTORY)

    # --- controles según el efecto ------------------------------------------

    def _update_controls(self, direction=None):
        eff = self.current_effect()
        enable = lambda widgets, on: [w.state(["!disabled"] if on else ["disabled"])
                                      for w in widgets]
        enable([self.speed_label, self.speed_scale], eff.speed)
        enable([self.dir_label, self.dir_box], eff.direction is not None)
        enable([self.color_label], eff.color)
        enable([self.random_check], eff.random)
        self.effect_swatch.configure(state="normal" if eff.color else "disabled",
                                      bg=hex_color(self.effect_color) if eff.color else FIELD)
        options = DIRECTIONS.get(eff.direction or "", [])
        self.dir_box.configure(values=[name for _, name in options])
        if options:
            current = direction if direction is not None else self.current_direction()
            self.dir_box.set(next((n for v, n in options if v == current), options[0][1]))
        else:
            self.dir_box.set("")
        self.paint_hint.configure(
            text="" if eff.code == CUSTOM
            else "(solo el efecto Personalizado usa colores por tecla)")

    # --- pintura -----------------------------------------------------------

    def _open_painter(self):
        def guardar(colores):
            self._colores = colores
            self._dirty = True
            self._desvincular_diseno()
            self._redraw()
            if self._on_change is not None:
                self._on_change(True)

        # que el efecto se vea pintable: pasa a Personalizado si no lo es
        if self.current_effect().code != CUSTOM:
            self.mode_box.set(BY_CODE[CUSTOM].name)
            self._code = CUSTOM
            self._changed()
        self._painter = PainterWindow(self, "Colores por tecla del perfil",
                                       self._colores, guardar)

    def _open_sections(self):
        """Secciones de teclas de este perfil (un efecto por sección)."""
        from .secciones_ui import SeccionesEditor   # solo al abrirlo

        def guardar(nuevas):
            self._secciones = secs.sanitize(nuevas)
            snap = secs.snapshot(self._secciones) if self._secciones else None
            if snap is not None:
                self._colores = snap
            self._dirty = True
            self._desvincular_diseno()
            self._redraw()
            if self._on_change is not None:
                self._on_change(True)

        if self.current_effect().code != CUSTOM:
            self.mode_box.set(BY_CODE[CUSTOM].name)
            self._code = CUSTOM
            self._changed()
        SeccionesEditor(self, self._secciones, on_save=guardar, on_apply=None,
                        brillo=self.bright.get(),
                        titulo="Secciones de teclas del perfil")

    def _pick_effect_color(self):
        rgb, _ = colorchooser.askcolor(hex_color(self.effect_color), parent=self)
        if rgb:
            self.effect_color = tuple(int(v) for v in rgb)
            self._update_controls()
            self._changed()

    def _desvincular_diseno(self):
        """El contenido ya no es el diseño tal cual: quita la referencia."""
        if self._diseno is not None:
            self._diseno = None
            self.design_box.set("")

    # --- dibujo -------------------------------------------------------------

    def _frame_colors(self, animado: bool):
        eff = self.current_effect()
        if eff.code == CUSTOM:
            if self._secciones:
                if animado:
                    animadas = secs.renderizar(time.monotonic() - self.t0,
                                                self._secciones, self.bright.get())
                    if animadas is not None:
                        return [animadas[k[5][0]] for k in layout.KEYS]
                snap = secs.snapshot(self._secciones, self.bright.get())
                if snap is not None:
                    return [snap[k[5][0]] for k in layout.KEYS]
            return [self._colores[k[5][0]] for k in layout.KEYS]
        if not animado:
            base = self.effect_color if eff.color else (90, 90, 90)
            return [base] * len(layout.KEYS)
        return self.preview.frame(time.monotonic() - self.t0, eff.code, self.effect_color,
                                  bool(self.random_var.get()), self.speed.get(),
                                  self.current_direction(), self.bright.get(),
                                  self._colores)

    def _redraw(self):
        if self.winfo_ismapped():
            self.kb.show_keys(self._frame_colors(self.animate.get()))

    def _tick(self):
        if self.winfo_ismapped() and self.animate.get() \
                and (self.current_effect().code != CUSTOM or self._secciones):
            self.kb.show_keys(self._frame_colors(True))
        self.after(FRAME_MS, self._tick)
