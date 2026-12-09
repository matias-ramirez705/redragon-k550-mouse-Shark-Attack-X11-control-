"""Pestaña de iluminación: efectos, pintura por tecla, diseños y vista previa.

Reparto de la ventana (según el diseño pedido): arriba, dos filas de
controles (efecto, brillo, velocidad, dirección, colores, diseños…); abajo
a la izquierda la paleta, las herramientas y las secciones; a la derecha el
teclado dibujado, que se agranda o encoge con la ventana.

El clic izquierdo pinta (pincel, rectángulo) o toma un color (gotero). El
clic derecho SELECCIONA teclas (arrastra o Ctrl+clic derecho suma), y la
barra «Brillo tecla» atenúa las seleccionadas desde el negro hasta su color
definido: así se «apaga» una tecla.
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import colorchooser, messagebox, simpledialog, ttk

from . import device, disenos, layout, paleta, secciones
from .effects import BY_CODE, BY_NAME, CUSTOM, DIRECTIONS, EFFECTS, Preview
from .theme import BG, FIELD, MUTED, hex_color, parse_hex, text_color

UNIT = 30                      # tamaño inicial; luego se acomoda a la ventana
UNIT_MIN, UNIT_MAX = 13, 46
PAD = 8
UNDO_LIMIT = 60
FRAME_MS = 40
GRAD_MAX = 8                   # casillas del degradado del pincel (mínimo 2)
GRAD_DEFECTO = [(255, 0, 0), (0, 0, 255)]
PRESETS = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255), (255, 200, 0),
           (0, 255, 255), (255, 0, 255), (255, 80, 0)]
SIN_SECCIONES = "(sin secciones)"


class KeyboardView(tk.Canvas):
    """Teclado latinoamericano dibujado. Pincel, rectángulo y gotero (clic
    izquierdo); selección de teclas con el clic derecho.

    Con ``readonly=True`` no se puede pintar: sirve de vista previa (a un
    tamaño menor con ``unit``), como el teclado de los editores de perfil.
    ``tab`` es quien manda los colores: necesita ``tool``, ``paint``,
    ``begin_edit``, ``set_brush`` y ``current_colors`` (LightingTab y el
    pintor de perfiles los tienen). Si además define ``seleccionar``, el
    clic derecho selecciona teclas en lugar de tomar su color.
    """

    def __init__(self, master, tab: "LightingTab", unit=UNIT, readonly=False):
        self.tab = tab
        self.readonly = readonly
        self.unit = unit
        self.selection: set[int] = set()
        self.items = []  # (rect, text, leds, bbox)
        self._drag_start = None
        self._band = None
        self._sel_modo = None            # 'nuevo' | 'suma' durante el arrastre
        super().__init__(master, width=10, height=10, bg=BG, highlightthickness=0)
        self._crear_teclas(unit)
        if readonly:
            self.configure(cursor="arrow")
            return
        self.configure(cursor="crosshair")
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<ButtonPress-3>", self._press_derecho)
        self.bind("<B3-Motion>", self._motion_derecho)
        self.bind("<ButtonRelease-3>", self._release_derecho)

    # --- dibujo ------------------------------------------------------------

    def _crear_teclas(self, unit):
        """Dibuja todas las teclas a ese tamaño de casilla (unit)."""
        self.unit = unit
        self.delete("all")
        self.items = []
        font_size = max(5, round(unit * 8 / UNIT))
        for label, x, y, w, h, leds in layout.KEYS:
            x0, y0 = PAD + x * unit, PAD + y * unit
            bbox = (x0 + 2, y0 + 2, x0 + w * unit - 2, y0 + h * unit - 2)
            rect = self.create_rectangle(*bbox, fill="#000000", outline="#555", width=1)
            text = self.create_text(x0 + w * unit / 2, y0 + h * unit / 2, text=label,
                                    font=("Segoe UI", font_size), justify="center")
            self.items.append((rect, text, leds, bbox))
        width = layout.WIDTH_UNITS * unit + 2 * PAD
        height = layout.HEIGHT_UNITS * unit + 2 * PAD
        self.configure(width=width, height=height)

    def escala(self, unit) -> bool:
        """Redibuja el teclado a otro tamaño (la ventana cambió)."""
        unit = max(UNIT_MIN, min(UNIT_MAX, unit))
        if abs(unit - self.unit) < 0.9:
            return False
        self._crear_teclas(unit)
        return True

    def _key_at(self, x, y):
        for _, _, leds, (x0, y0, x1, y1) in self.items:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return leds
        return None

    # --- clic izquierdo: pintar / gotero ------------------------------------

    def _press(self, e):
        self.tab.begin_edit()
        if self.tab.tool.get() == "rect":
            self._drag_start = (e.x, e.y)
            self._band = self.create_rectangle(e.x, e.y, e.x, e.y, outline="#ffffff", dash=(4, 3))
        elif self.tab.tool.get() == "gotero":
            leds = self._key_at(e.x, e.y)
            if leds:
                self.tab.set_brush(self.tab.current_colors()[leds[0]])
        else:
            leds = self._key_at(e.x, e.y)
            if leds:
                self.tab.paint(leds, record=False)

    def _motion(self, e):
        if self._band is not None:
            self.coords(self._band, *self._drag_start, e.x, e.y)
        elif self.tab.tool.get() == "brush":
            leds = self._key_at(e.x, e.y)
            if leds:
                self.tab.paint(leds, record=False)
        elif self.tab.tool.get() == "gotero":
            leds = self._key_at(e.x, e.y)
            if leds:
                self.tab.set_brush(self.tab.current_colors()[leds[0]], remember=False)

    def _release(self, e):
        if self._band is None:
            return
        ax, ay = self._drag_start
        x0, x1, y0, y1 = min(ax, e.x), max(ax, e.x), min(ay, e.y), max(ay, e.y)
        self.delete(self._band)
        self._band = None
        leds = [led for _, _, ls, (kx0, ky0, kx1, ky1) in self.items
                if kx0 < x1 and kx1 > x0 and ky0 < y1 and ky1 > y0 for led in ls]
        if leds:
            self.tab.paint(leds, record=False)

    # --- clic derecho: seleccionar teclas -------------------------------------

    def _press_derecho(self, e):
        leds = self._key_at(e.x, e.y)
        if not leds:
            return
        if hasattr(self.tab, "seleccionar"):
            self.tab.seleccionar(leds, ctrl=bool(e.state & 0x0004))
            self._sel_modo = True
        else:                                   # vista previa de perfiles
            self.tab.set_brush(self.tab.current_colors()[leds[0]])

    def _motion_derecho(self, e):
        if self._sel_modo is None:
            return
        leds = self._key_at(e.x, e.y)
        if leds and hasattr(self.tab, "seleccionar_arrastre"):
            self.tab.seleccionar_arrastre(leds)

    def _release_derecho(self, e):
        self._sel_modo = None

    # --- mostrar -------------------------------------------------------------

    def show_keys(self, key_colors):
        sel = bool(self.selection) and not self.readonly
        for (rect, text, leds, _), rgb in zip(self.items, key_colors):
            self.itemconfigure(rect, fill=hex_color(rgb))
            self.itemconfigure(text, fill=text_color(rgb))
            if sel:
                if any(led in self.selection for led in leds):
                    self.itemconfigure(rect, outline="#ffd54f", dash=(4, 2), width=2)
                else:
                    self.itemconfigure(rect, outline="#555", dash=(), width=1)


class LightingTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.brush = (255, 0, 0)
        # colores del degradado del pincel (el color del pincel NO entra aquí)
        self.degradado: list[tuple[int, int, int]] = list(GRAD_DEFECTO)
        self.effect_color = (255, 0, 0)
        self.recent: list[tuple[int, int, int]] = []
        self.paleta = paleta.cargar()          # 8 casillas personalizadas
        self.sel_keys: set[int] = set()        # teclas elegidas con clic derecho
        self.sel_base: dict[int, tuple] = {}   # su color al momento de elegirlas
        self._key_drag = False
        self._refit_id = None
        self.undo_stack = [[] for _ in range(device.PROFILES)]
        self.redo_stack = [[] for _ in range(device.PROFILES)]
        self.preview = Preview()
        self.t0 = time.monotonic()

        self._build_top()
        self._build_body()
        self.after(FRAME_MS, self._tick)

        top = self.winfo_toplevel()
        top.bind("<Control-z>", lambda e: self._shortcut(self.undo), add="+")
        top.bind("<Control-y>", lambda e: self._shortcut(self.redo), add="+")

    # --- construcción -----------------------------------------------------

    def _build_top(self):
        """Las dos filas de controles de arriba."""
        grid = ttk.Frame(self)
        grid.pack(fill="x")

        ttk.Label(grid, text="Brillo").grid(row=0, column=0, sticky="w")
        self.bright = tk.IntVar(value=4)
        ttk.Scale(grid, from_=0, to=4, variable=self.bright, length=110,
                  command=lambda v: self.bright.set(round(float(v)))).grid(
            row=1, column=0, sticky="w", padx=(0, 16))

        self.speed_label = ttk.Label(grid, text="Velocidad")
        self.speed_label.grid(row=0, column=1, sticky="w")
        self.speed = tk.IntVar(value=3)
        self.speed_scale = ttk.Scale(grid, from_=0, to=5, variable=self.speed, length=110,
                                     command=lambda v: self.speed.set(round(float(v))))
        self.speed_scale.grid(row=1, column=1, sticky="w", padx=(0, 16))

        self.color_label = ttk.Label(grid, text="Color del efecto")
        self.color_label.grid(row=0, column=2, sticky="w")
        cell = ttk.Frame(grid)
        cell.grid(row=1, column=2, sticky="w", padx=(0, 16))
        self.effect_swatch = tk.Button(cell, width=4, relief="flat",
                                       command=self._pick_effect_color)
        self.effect_swatch.pack(side="left")
        self.random_var = tk.BooleanVar()
        self.random_check = ttk.Checkbutton(cell, text="Multicolor", variable=self.random_var)
        self.random_check.pack(side="left", padx=6)

        ttk.Label(grid, text="Efecto").grid(row=0, column=3, sticky="w")
        celda = ttk.Frame(grid)
        celda.grid(row=1, column=3, sticky="w", padx=(0, 16))
        self.mode_box = ttk.Combobox(celda, state="readonly", width=30,
                                     values=[e.name for e in EFFECTS])
        self.mode_box.pack(side="left")
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self._update_controls())
        ttk.Button(celda, text="Ajustar nombres…",
                   command=self._open_namer).pack(side="left", padx=(6, 0))

        # --- fila de abajo: brillo tecla, dirección, degradado, diseños -----
        ttk.Label(grid, text="Brillo tecla").grid(row=2, column=0, sticky="w")
        self.key_bright = tk.IntVar(value=100)
        self.key_bright_scale = ttk.Scale(grid, from_=0, to=100, variable=self.key_bright,
                                          length=110, command=self._brillo_tecla_moved)
        self.key_bright_scale.grid(row=3, column=0, sticky="w", padx=(0, 16))
        self.key_bright_scale.bind("<ButtonRelease-1>", lambda e: self._brillo_tecla_soltado())
        self.key_bright_scale.state(["disabled"])

        self.dir_label = ttk.Label(grid, text="Dirección")
        self.dir_label.grid(row=2, column=1, sticky="w")
        self.dir_box = ttk.Combobox(grid, state="readonly", width=20)
        self.dir_box.grid(row=3, column=1, sticky="w", padx=(0, 16))

        ttk.Label(grid, text="Degradado del pincel a").grid(row=2, column=2, sticky="w")
        fila = ttk.Frame(grid)
        fila.grid(row=3, column=2, sticky="w", padx=(0, 16))
        ttk.Button(fila, text="↔ Horizontal", command=lambda: self._gradient(0)).pack(
            side="left", padx=1)
        ttk.Button(fila, text="↕ Vertical", command=lambda: self._gradient(1)).pack(side="left")
        # debajo de los botones, los cuadros de colores del degradado:
        # uno por color, en orden, y el «+» añade otro (hasta 8)
        cuadros = ttk.Frame(grid)
        cuadros.grid(row=4, column=2, sticky="w", padx=(0, 16), pady=(2, 0))
        self.grad_buttons = []
        for i in range(GRAD_MAX):
            b = tk.Button(cuadros, width=2, relief="flat", bg=FIELD,
                          command=lambda i=i: self._pick_grad(i))
            b.bind("<Button-3>", lambda e, i=i: self._quitar_grad(i))
            self.grad_buttons.append(b)
        self.grad_add = tk.Button(cuadros, text="+", width=2, relief="flat",
                                  command=self._mas_grad)
        self._refresca_grad()

        ttk.Label(grid, text="Diseños").grid(row=2, column=3, sticky="w")
        fila = ttk.Frame(grid)
        fila.grid(row=3, column=3, sticky="w", padx=(0, 16))
        self.design_box = ttk.Combobox(fila, state="readonly", width=20)
        self.design_box.pack(side="left")
        ttk.Button(fila, text="Cargar", command=self._load_design).pack(side="left", padx=2)
        ttk.Button(fila, text="Guardar como…", command=self._save_design).pack(side="left", padx=2)
        ttk.Button(fila, text="Borrar", command=self._delete_design).pack(side="left")

        # --- copiar perfil, a la derecha ---------------------------------
        ttk.Label(grid, text="Copiar a").grid(row=0, column=4, sticky="e")
        fila = ttk.Frame(grid)
        fila.grid(row=1, column=4, rowspan=2, sticky="e", pady=(2, 0))
        self.copy_box = ttk.Combobox(fila, state="readonly", width=4)
        self.copy_box.pack(side="left")
        ttk.Button(fila, text="Copiar perfil", command=self._copy_profile).pack(
            side="left", padx=4)

        self.hint = ttk.Label(self, text="", foreground=MUTED)
        self.hint.pack(anchor="w", pady=(4, 2))
        self._refresh_designs()

    def _build_body(self):
        """Columna izquierda de controles y teclado a la derecha."""
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="y", padx=(0, 12))
        self._build_palette(left)
        self._build_sections(left)
        self._build_groups(left)

        self.kb_marco = ttk.Frame(body)
        self.kb_marco.pack(side="left", fill="both", expand=True)
        fila = ttk.Frame(self.kb_marco)
        fila.pack(fill="x")
        self.animate = tk.BooleanVar(value=True)
        ttk.Checkbutton(fila, text="Vista previa animada", variable=self.animate,
                        command=self._redraw).pack(side="left", padx=(0, 12))
        ttk.Button(fila, text="Aplicar al teclado", style="Accent.TButton",
                   command=self.apply).pack(side="right")
        self.kb_view = KeyboardView(self.kb_marco, self)
        self.kb_view.pack(expand=True)
        self.kb_marco.bind("<Configure>", lambda e: self._refit_programado())

    def _build_palette(self, parent):
        """El color del pincel, los colores guardados y los recientes."""
        fila = ttk.Frame(parent)
        fila.pack(fill="x", pady=(2, 2))
        ttk.Label(fila, text="Color").pack(side="left")
        self.brush_swatch = tk.Button(fila, width=4, relief="flat", command=self._pick_brush)
        self.brush_swatch.pack(side="left", padx=(6, 4))
        self.hex_var = tk.StringVar()
        hex_entry = ttk.Entry(fila, textvariable=self.hex_var, width=9)
        hex_entry.pack(side="left")
        hex_entry.bind("<Return>", lambda e: self._hex_entered())
        hex_entry.bind("<FocusOut>", lambda e: self._hex_entered())

        fila = ttk.Frame(parent)
        fila.pack(fill="x", pady=2)
        ttk.Label(fila, text="Paleta").pack(side="left", padx=(0, 4))
        for rgb in PRESETS:
            tk.Button(fila, width=2, relief="flat", bg=hex_color(rgb),
                      command=lambda c=rgb: self.set_brush(c)).pack(side="left", padx=1)

        fila = ttk.Frame(parent)
        fila.pack(fill="x", pady=2)
        ttk.Label(fila, text="Guardados").pack(side="left", padx=(0, 4))
        self.paleta_buttons = []
        for i in range(paleta.CASILLAS):
            b = tk.Button(fila, width=2, relief="flat", bg=FIELD,
                          command=lambda i=i: self._usar_paleta(i))
            b.bind("<Button-3>", lambda e, i=i: self._borrar_paleta(i))
            b.pack(side="left", padx=1)
            self.paleta_buttons.append(b)

        fila = ttk.Frame(parent)
        fila.pack(fill="x", pady=2)
        ttk.Label(fila, text="Recientes").pack(side="left", padx=(0, 4))
        self.recent_buttons = []
        for i in range(8):
            b = tk.Button(fila, width=2, relief="flat", bg=FIELD, command=lambda i=i: self._use_recent(i))
            b.pack(side="left", padx=1)
            self.recent_buttons.append(b)

        ttk.Label(parent, foreground=MUTED, wraplength=430, justify="left", text=(
            "Paleta «Guardados»: clic en una casilla vacía guarda el color del pincel; "
            "clic en una llena lo usa; clic derecho la vacía.")).pack(anchor="w")

        fila = ttk.Frame(parent)
        fila.pack(fill="x", pady=(4, 2))
        self.tool = tk.StringVar(value="brush")
        ttk.Radiobutton(fila, text="Pincel", value="brush", variable=self.tool).pack(side="left")
        ttk.Radiobutton(fila, text="Rectángulo", value="rect", variable=self.tool).pack(
            side="left", padx=(4, 0))
        ttk.Radiobutton(fila, text="Gotero", value="gotero", variable=self.tool).pack(
            side="left", padx=(4, 0))
        ttk.Button(fila, text="Rehacer", command=self.redo).pack(side="right")
        ttk.Button(fila, text="Deshacer", command=self.undo).pack(side="right", padx=4)

        ttk.Label(parent, foreground=MUTED, wraplength=430, justify="left", text=(
            "Clic izquierdo pinta (gotero: toma el color de una tecla). Clic derecho "
            "selecciona teclas: arrastra o Ctrl+clic derecho para sumar, y «Brillo "
            "tecla» atenúa las seleccionadas (0 % = apagadas).")).pack(anchor="w")

        self.set_brush(self.brush, remember=False)
        self._refresca_paleta()

    def _build_groups(self, parent):
        """Los botones de grupo (WASD, flechas…) en dos columnas."""
        marco = ttk.Frame(parent)
        marco.pack(fill="x", pady=(6, 0))
        grupos = list(layout.GROUPS.items()) + [("Todo", layout.ALL_LEDS),
                                                ("Apagar todo", None)]
        for i, (nombre, leds) in enumerate(grupos):
            r, c = divmod(i, 2)
            comando = self._clear if leds is None else (lambda l=leds: self.paint(l))
            ttk.Button(marco, text=nombre, command=comando).grid(
                row=r, column=c, sticky="ew", padx=1, pady=1)
        for c in (0, 1):
            marco.columnconfigure(c, weight=1)

    def _build_sections(self, parent):
        """Las secciones: desplegable + crear/editar + cargar + borrar."""
        marco = ttk.LabelFrame(parent, text="Secciones", padding=(6, 4))
        marco.pack(fill="x", pady=(8, 0))
        fila = ttk.Frame(marco)
        fila.pack(fill="x")
        self.section_box = ttk.Combobox(fila, state="readonly", width=16)
        self.section_box.pack(side="left", padx=(0, 4))
        self.section_box.bind("<<ComboboxSelected>>", lambda e: self._seccion_elegida())
        ttk.Button(fila, text="Crear/Editar", command=self._open_sections).pack(
            side="left", padx=2)
        fila2 = ttk.Frame(marco)
        fila2.pack(fill="x", pady=(4, 0))
        ttk.Button(fila2, text="Cargar", command=self._cargar_seccion).pack(
            side="left", padx=2)
        ttk.Button(fila2, text="Borrar", command=self._borrar_seccion).pack(side="left")
        self.section_lbl = ttk.Label(marco, text="ninguna", foreground=MUTED)
        self.section_lbl.pack(anchor="w", pady=(3, 0))
        ttk.Label(marco, foreground=MUTED, wraplength=430, justify="left", text=(
            "Una sección es un grupo de teclas con su color (o degradado). Al "
            "elegirla en el desplegable sus teclas quedan demarcadas en el dibujo; "
            "«Cargar» la pinta AQUÍ (solo la vista) y «Aplicar al teclado» escribe "
            "la iluminación en el teclado de verdad.")).pack(
            anchor="w", pady=(2, 0))

    # --- ventana que cambia de tamaño ---------------------------------------

    def _refit_programado(self):
        if self._refit_id is None:
            self._refit_id = self.after(150, self._refit)

    def _refit(self):
        self._refit_id = None
        if not self.winfo_ismapped():
            return
        ancho = self.kb_marco.winfo_width() - 4
        alto = self.kb_marco.winfo_height() - 42      # la fila de arriba
        if ancho < 40 or alto < 40:
            return
        unit = min(ancho / layout.WIDTH_UNITS, alto / layout.HEIGHT_UNITS)
        if self.kb_view.escala(unit):
            self._redraw()

    # --- estado ----------------------------------------------------------------

    @property
    def profile(self) -> int:
        return self.app.profile.get()

    def current_colors(self):
        return self.app.colors[self.profile]

    def current_sections(self):
        """Las secciones de teclas del perfil actual (lista o None)."""
        return getattr(self.app, "secciones", [None] * device.PROFILES)[self.profile]

    def _set_sections(self, nuevas):
        """Guarda las secciones del perfil y deja los colores como su foto."""
        p = self.profile
        limpias = secciones.sanitize(nuevas)
        if limpias and not any(not s.get("resto") for s in limpias):
            limpias = None            # sin secciones propias no hay secciones
        self.app.secciones[p] = limpias
        snap = secciones.snapshot(self.app.secciones[p]) if self.app.secciones[p] else None
        if snap is not None:
            self.app.colors[p] = snap
        self._refresh_section_label()
        self._refresca_secciones_box()
        self._redraw()

    def _refresh_section_label(self):
        secs = self.current_sections()
        if not secs:
            self.section_lbl.configure(text="ninguna", foreground=MUTED)
        else:
            propias = [s for s in secs if not s.get("resto")]
            self.section_lbl.configure(
                text=f"{len(propias)} sección{'es' if len(propias) != 1 else ''}",
                foreground="#e6e6e6")

    def _refresca_secciones_box(self):
        secs = self.current_sections() or []
        nombres = [s["nombre"] for s in secs if not s.get("resto")]
        self.section_box.configure(values=nombres or [SIN_SECCIONES])
        self.section_box.set(nombres[0] if nombres else SIN_SECCIONES)

    def _borrar_seccion(self):
        """Quita la sección elegida en el desplegable."""
        nombre = self.section_box.get()
        secs = self.current_sections()
        if not secs or nombre == SIN_SECCIONES:
            return
        nuevas = [s for s in secs
                  if s.get("resto") or s["nombre"] != nombre]
        self._set_sections(nuevas)
        self.app.status.set(f"Sección «{nombre}» borrada. Falta «Aplicar al teclado».")

    def _seccion_elegida(self):
        """Al elegir una sección en el desplegable: demarcar sus teclas en el
        teclado de la interfaz, para ver qué pintaría antes de aplicar."""
        sec = self._seccion_actual()
        if sec is None or not sec.get("teclas"):
            return
        self.seleccionar(sec["teclas"])
        efecto = secciones.POR_ID.get(sec.get("efecto"), secciones.POR_ID["fijo"])
        self.app.status.set(
            f"Sección «{sec['nombre']}» ({efecto.nombre.lower()}, {len(sec['teclas'])} "
            "teclas): demarcadas en el teclado de la interfaz. «Cargar» las pinta "
            "aquí; «Aplicar al teclado» las escribe en el teclado.")

    def _seccion_actual(self):
        """La sección elegida en el desplegable (o None)."""
        nombre = self.section_box.get()
        secs = self.current_sections()
        if not secs or nombre == SIN_SECCIONES:
            return None
        return next((s for s in secs if not s.get("resto") and s["nombre"] == nombre),
                    None)

    def _cargar_seccion(self):
        """Pinta la sección elegida en el teclado de la INTERFAZ (solo la vista).

        Repinta SOLO sus teclas con su color (o su degradado) en el dibujo:
        para llevarlo al teclado de verdad está «Aplicar al teclado». Las demás
        teclas del dibujo quedan como estaban.
        """
        sec = self._seccion_actual()
        if sec is None:
            return
        self.begin_edit()               # pasa a Personalizado y apunta el deshacer
        foto = secciones.renderizar(0.0, [dict(sec)], self.bright.get())
        if foto is None:
            return
        colors = self.current_colors()
        for led in sec.get("teclas") or []:
            colors[led] = foto[led]
        self._redraw()
        self.app.status.set(f"Sección «{sec['nombre']}» pintada en el teclado de la "
                            "interfaz (solo la vista): falta «Aplicar al teclado» "
                            "para escribir el teclado de verdad.")

    def current_effect(self):
        return BY_NAME.get(self.mode_box.get(), EFFECTS[0])

    def refresh_effect_names(self, keep_code=None):
        """Actualiza la lista del combobox de efectos (tras renombrar alguno)."""
        keep_code = self.current_effect().code if keep_code is None else keep_code
        self.mode_box.configure(values=[e.name for e in EFFECTS])
        self.mode_box.set(BY_CODE.get(keep_code, EFFECTS[0]).name)
        self._update_controls()
        # el resto de la ventana (editores de perfil) también lista efectos
        notificar = getattr(self.app, "on_effect_names_changed", None)
        if notificar is not None:
            notificar(keep_code)

    def _open_namer(self):
        from .effect_namer import EffectNamer   # solo hace falta al abrirlo
        EffectNamer(self)

    # --- secciones de teclas ---------------------------------------------------

    def _open_sections(self):
        """Editor de secciones (un color o degradado por grupo de teclas)."""
        from .secciones_ui import SeccionesEditor   # solo al abrirlo
        if self.current_effect().code != CUSTOM:      # las secciones pintan
            self.mode_box.set(BY_CODE[CUSTOM].name)
            self._update_controls()
            self.app.status.set("Cambié el efecto a Personalizado: las secciones "
                                "colorean tecla por tecla.")

        def guardar(nuevas):
            self._set_sections(nuevas)

        def aplicar(nuevas):
            self._set_sections(nuevas)
            self.apply()

        SeccionesEditor(self, self.current_sections(), on_save=guardar,
                        on_apply=aplicar, brillo=self.bright.get())

    # --- selección de teclas (clic derecho) y «Brillo tecla» -------------------

    def seleccionar(self, leds, ctrl=False):
        """Clic derecho: elige teclas (Ctrl: las suma o las quita)."""
        if ctrl:
            if any(led in self.sel_keys for led in leds):
                self.sel_keys.difference_update(leds)
            else:
                self.sel_keys.update(leds)
        else:
            self.sel_keys = set(leds)
        self._seleccion_cambia()

    def seleccionar_arrastre(self, leds):
        """Arrastre con el botón derecho: va sumando teclas."""
        if not any(led in self.sel_keys for led in leds):
            self.sel_keys.update(leds)
            self._seleccion_cambia()

    def _seleccion_cambia(self):
        self.kb_view.selection = self.sel_keys
        self.sel_base = {led: self.current_colors()[led] for led in self.sel_keys}
        if self.sel_keys:
            self.key_bright.set(100)
            self.key_bright_scale.state(["!disabled"])
            self.app.status.set(f"{len(self.sel_keys)} tecla(s) elegida(s): "
                                "mueve «Brillo tecla» para atenuarlas.")
        else:
            self.key_bright_scale.state(["disabled"])
        self._redraw()

    def _brillo_tecla_moved(self, valor):
        """La barra de brillo de tecla: negro → el color que tenía cada tecla."""
        if not self.sel_keys:
            return
        if not self._key_drag:               # un solo paso de Deshacer por arrastre
            self.begin_edit()
            self._key_drag = True
        k = max(0.0, min(100.0, float(valor))) / 100.0
        colors = self.current_colors()
        for led in self.sel_keys:
            colors[led] = tuple(int(c * k) for c in self.sel_base[led])
        self._redraw()

    def _brillo_tecla_soltado(self):
        self._key_drag = False

    def current_direction(self) -> int:
        eff = self.current_effect()
        for value, name in DIRECTIONS.get(eff.direction or "lr", []):
            if name == self.dir_box.get():
                return value
        return 0

    def params(self) -> dict:
        eff = self.current_effect()
        return dict(mode=eff.code, brightness=self.bright.get(), speed=5 - self.speed.get(),
                    direction=self.current_direction(),
                    random=int(self.random_var.get() or eff.code == 0x12), color=self.effect_color)

    def show(self):
        """Carga en los controles lo leído del teclado para el perfil elegido."""
        light = self.app.lighting[self.profile]
        if light:
            eff = BY_CODE.get(light["mode"], EFFECTS[0])
            self.mode_box.set(eff.name)
            self.bright.set(min(light["brightness"], 4))
            self.speed.set(5 - min(light["speed"], 5))
            self.random_var.set(bool(light["random"]))
            self.effect_color = light["color"]
            self._update_controls(direction=light["direction"])
        else:
            self.mode_box.set(EFFECTS[0].name)
            self._update_controls()
        self.copy_box.configure(values=[f"P{p + 1}" for p in range(device.PROFILES) if p != self.profile])
        self.copy_box.set("")
        self.sel_keys.clear()
        self.kb_view.selection = set()
        self.key_bright_scale.state(["disabled"])
        self._refresh_section_label()
        self._refresca_secciones_box()
        self._redraw()

    def _update_controls(self, direction=None):
        eff = self.current_effect()
        enable = lambda widgets, on: [w.state(["!disabled"] if on else ["disabled"]) for w in widgets]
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
        unused = [n for n, used in (("velocidad", eff.speed), ("dirección", eff.direction),
                                    ("color", eff.color)) if not used]
        text = eff.hint
        if unused and eff.code != CUSTOM:
            text = (text + " " if text else "") + "No usa: " + ", ".join(unused) + "."
        self.hint.configure(text=text)
        self._redraw()

    # --- pintura -----------------------------------------------------------------

    def begin_edit(self):
        """Guarda el estado para Deshacer y pasa a Personalizado si hace falta."""
        p = self.profile
        self.undo_stack[p].append(list(self.app.colors[p]))
        del self.undo_stack[p][:-UNDO_LIMIT]
        self.redo_stack[p].clear()
        if self.current_effect().code != CUSTOM:
            self.mode_box.set(BY_CODE[CUSTOM].name)
            self._update_controls()
            self.app.status.set("Cambié el efecto a Personalizado para poder pintar tecla por tecla.")

    def paint(self, leds, record=True, color=None):
        if record:
            self.begin_edit()
        colors = self.current_colors()
        for led in leds:
            colors[led] = color or self.brush
        self._redraw()

    def _clear(self):
        self.begin_edit()
        self.app.colors[self.profile] = [(0, 0, 0)] * device.LED_COUNT
        self._redraw()

    def _gradient(self, axis: int):
        """Pinta todo el teclado con el degradado de sus cuadros (en orden).

        El color del pincel no entra: solo los cuadros del degradado, del
        primero al último a lo ancho (o a lo alto) del teclado.
        """
        self.begin_edit()
        colors = self.current_colors()
        span = layout.WIDTH_UNITS if axis == 0 else layout.HEIGHT_UNITS
        for _, x, y, w, h, leds in layout.KEYS:
            t = ((x + w / 2) if axis == 0 else (y + h / 2)) / span
            mix = self.color_del_degradado(t)
            for led in leds:
                colors[led] = mix
        self._redraw()

    def color_del_degradado(self, t: float):
        """El color del degradado en la posición ``t`` (0–1) de sus cuadros."""
        colores = self.degradado or list(GRAD_DEFECTO)
        if len(colores) == 1:
            return colores[0]
        pos = max(0.0, min(1.0, t)) * (len(colores) - 1)
        i = min(int(pos), len(colores) - 2)
        a, b = colores[i], colores[i + 1]
        return tuple(int(x + (y - x) * (pos - i)) for x, y in zip(a, b))

    def undo(self):
        p = self.profile
        if self.undo_stack[p]:
            self.redo_stack[p].append(list(self.app.colors[p]))
            self.app.colors[p] = self.undo_stack[p].pop()
            self._redraw()

    def redo(self):
        p = self.profile
        if self.redo_stack[p]:
            self.undo_stack[p].append(list(self.app.colors[p]))
            self.app.colors[p] = self.redo_stack[p].pop()
            self._redraw()

    def _shortcut(self, action):
        focus = self.focus_get()
        if self.winfo_ismapped() and not isinstance(focus, (tk.Entry, ttk.Entry)):
            action()

    # --- colores -----------------------------------------------------------------

    def set_brush(self, rgb, remember=True):
        self.brush = tuple(rgb)
        self.brush_swatch.configure(bg=hex_color(self.brush))
        self.hex_var.set(hex_color(self.brush))
        if remember:
            if self.brush in self.recent:
                self.recent.remove(self.brush)
            self.recent.insert(0, self.brush)
            del self.recent[8:]
            for i, b in enumerate(self.recent_buttons):
                b.configure(bg=hex_color(self.recent[i]) if i < len(self.recent) else FIELD)

    def _use_recent(self, i):
        if i < len(self.recent):
            self.set_brush(self.recent[i])

    def _usar_paleta(self, i):
        """Clic en una casilla guardada: vacía guarda el pincel, llena lo usa."""
        if self.paleta[i] is None:
            self.paleta[i] = tuple(self.brush)
            paleta.guardar(self.paleta)
            self._refresca_paleta()
            self.app.status.set(f"Color {hex_color(self.brush)} guardado en la paleta.")
        else:
            self.set_brush(self.paleta[i])

    def _borrar_paleta(self, i):
        if self.paleta[i] is not None:
            self.paleta[i] = None
            paleta.guardar(self.paleta)
            self._refresca_paleta()

    def _refresca_paleta(self):
        for i, b in enumerate(self.paleta_buttons):
            b.configure(bg=hex_color(self.paleta[i]) if self.paleta[i] else FIELD)

    def _hex_entered(self):
        rgb = parse_hex(self.hex_var.get())
        if rgb:
            self.set_brush(rgb)
        else:
            self.hex_var.set(hex_color(self.brush))

    def _pick_brush(self):
        rgb, _ = colorchooser.askcolor(hex_color(self.brush), parent=self)
        if rgb:
            self.set_brush(tuple(int(v) for v in rgb))

    # --- cuadros del degradado del pincel --------------------------------------

    def _mas_grad(self):
        """El «+»: añade un cuadro de color al degradado (hasta 8)."""
        if len(self.degradado) >= GRAD_MAX:
            return
        self.degradado.append((255, 255, 255))
        self._refresca_grad()
        self.app.status.set(f"Color añadido al degradado ({len(self.degradado)} de "
                            f"{GRAD_MAX}): clic en un cuadro para cambiarlo, clic "
                            "derecho para quitarlo.")

    def _pick_grad(self, i):
        """Clic en un cuadro del degradado: elegir ese color."""
        if not 0 <= i < len(self.degradado):
            return
        rgb, _ = colorchooser.askcolor(hex_color(self.degradado[i]), parent=self)
        if rgb:
            self.degradado[i] = tuple(int(v) for v in rgb)
            self._refresca_grad()

    def _quitar_grad(self, i):
        """Clic derecho en un cuadro: quitarlo (siempre quedan 2 o más)."""
        if len(self.degradado) > 2 and 0 <= i < len(self.degradado):
            del self.degradado[i]
            self._refresca_grad()

    def _refresca_grad(self):
        """Muestra un cuadro por color (en orden) y el «+» al final si caben."""
        for b in self.grad_buttons:
            b.pack_forget()
        self.grad_add.pack_forget()
        for i, rgb in enumerate(self.degradado[:GRAD_MAX]):
            self.grad_buttons[i].configure(bg=hex_color(rgb))
            self.grad_buttons[i].pack(side="left", padx=1)
        if len(self.degradado) < GRAD_MAX:
            self.grad_add.pack(side="left", padx=1)   # el «+» se va a la derecha

    def _pick_effect_color(self):
        rgb, _ = colorchooser.askcolor(hex_color(self.effect_color), parent=self)
        if rgb:
            self.effect_color = tuple(int(v) for v in rgb)
            self.effect_swatch.configure(bg=hex_color(self.effect_color))

    # --- diseños y perfiles ------------------------------------------------------

    def _designs(self) -> dict:
        return disenos.todos()

    def _refresh_designs(self, select=None):
        names = disenos.nombres()
        self.design_box.configure(values=names)
        self.design_box.set(select or (names[0] if names else ""))

    def _save_design(self):
        name = simpledialog.askstring("Guardar diseño", "Nombre del diseño:", parent=self,
                                      initialvalue=self.design_box.get())
        if not name:
            return
        designs = self._designs()
        if name in designs and not messagebox.askyesno("Guardar diseño", f"¿Reemplazar «{name}»?"):
            return
        disenos.guardar(name, self.params(), self.current_colors(),
                        self.current_sections() or [])
        self._refresh_designs(select=name)
        aviso = getattr(self.app, "on_designs_changed", None)
        if aviso is not None:
            aviso(name)
        self.app.status.set(f"Diseño «{name}» guardado en este PC (y disponible en "
                            "«Perfiles»).")

    def _load_design(self):
        dis = disenos.leer(self.design_box.get())
        if not dis:
            return
        self.begin_edit()
        data = disenos.to_editor(dis)
        self.app.secciones[self.profile] = data["secciones"]
        if data["secciones"]:
            snap = secciones.snapshot(data["secciones"])
            if snap is not None:
                self.app.colors[self.profile] = snap
        elif data["colores"] or dis.get("colors"):
            colores = data["colores"] or [tuple(c) for c in dis["colors"]]
            self.app.colors[self.profile] = colores
        eff = dict(data["luces"])
        eff["color"] = tuple(eff["color"])
        self.app.lighting[self.profile] = eff
        self.show()
        self.app.status.set(f"Diseño «{self.design_box.get()}» cargado. Falta «Aplicar al teclado».")

    def _delete_design(self):
        name = self.design_box.get()
        if name and disenos.borrar(name):
            self._refresh_designs()
            aviso = getattr(self.app, "on_designs_changed", None)
            if aviso is not None:
                aviso()

    def _copy_profile(self):
        target = self.copy_box.get()
        if not target:
            return
        q = int(target[1:]) - 1
        if not messagebox.askyesno("Copiar perfil", f"¿Copiar la iluminación de P{self.profile + 1} a {target} "
                                                    "y guardarla en el teclado?"):
            return
        params, colors = self.params(), list(self.current_colors())
        secs = [dict(s) for s in (self.current_sections() or [])] or None
        if secs is not None:
            snap = secciones.snapshot(secs)
            if snap is not None:
                colors = snap

        def write(kb):
            if params["mode"] == CUSTOM:
                kb.write_colors(q, colors)
            kb.write_lighting(q, **params)

        if self.app.with_keyboard(write, f"Iluminación de P{self.profile + 1} copiada a {target}."):
            self.app.lighting[q] = params
            self.app.colors[q] = colors
            self.app.secciones[q] = secciones.sanitize(secs)

    def apply(self):
        p, params = self.profile, self.params()
        colors = self.current_colors()
        hay_secciones = params["mode"] == CUSTOM and self.current_sections()
        if hay_secciones:
            # las secciones mandan: el teclado recibe su foto
            snap = secciones.snapshot(self.current_sections())
            if snap is not None:
                colors = snap
                self.app.colors[p] = snap

        def write(kb):
            if params["mode"] == CUSTOM:
                kb.write_colors(p, colors)
            kb.write_lighting(p, **params)

        mensaje = f"Secciones aplicadas en P{p + 1}: el teclado quedó con la luz de cada una." \
            if hay_secciones else f"Iluminación aplicada en P{p + 1}."
        if self.app.with_keyboard(write, mensaje):
            self.app.lighting[p] = params

    # --- dibujo ------------------------------------------------------------------

    def _frame_colors(self, animated: bool):
        eff = self.current_effect()
        if eff.code == CUSTOM or not animated:
            if eff.code == CUSTOM:
                leds = self.current_colors()
                if self.current_sections() and not animated:
                    snap = secciones.snapshot(self.current_sections(), self.bright.get())
                    if snap is not None:
                        leds = snap
                return [leds[k[5][0]] for k in layout.KEYS]
            base = self.effect_color if eff.color else (90, 90, 90)
            return [base] * len(layout.KEYS)
        p = self.params()
        return self.preview.frame(time.monotonic() - self.t0, eff.code, self.effect_color,
                                  bool(p["random"]), self.speed.get(), p["direction"],
                                  self.bright.get(), self.current_colors())

    def _redraw(self):
        self.kb_view.show_keys(self._frame_colors(self.animate.get()))

    def _tick(self):
        if self.winfo_ismapped() and self.animate.get() \
                and self.current_effect().code != CUSTOM:
            self._redraw()
        self.after(FRAME_MS, self._tick)
