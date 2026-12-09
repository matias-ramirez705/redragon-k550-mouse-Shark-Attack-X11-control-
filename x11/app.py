"""Ventana del control del mouse Attack Shark X11.

DPI por etapa con su color, luces, tasa de sondeo, temporizadores,
botones y macros (con demoras por evento, guardadas en el mouse) y
respaldo, en el mismo estilo que el control del teclado.
"""
from __future__ import annotations

import json
import queue
import threading
import time
import tkinter as tk
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from . import captura, device
from .device import X11Mouse

BG, PANEL, FG, MUTED, ACCENT = "#1e1f22", "#2b2d31", "#e6e6e6", "#a0a0a0", "#c62828"
FIELD = "#3a3c42"
APP_DIR = Path.home() / "x11-control"

INDICATORS = [(device.IND_NONE, "Sin animación"),
              (device.IND_BLINK, "Tres parpadeos"),
              (device.IND_FLASH, "Fijo unos 3 segundos")]
INDICATOR_NAMES = dict(INDICATORS)
INDICATOR_BY_NAME = {name: value for value, name in INDICATORS}


def hex_color(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb)


def text_color(rgb) -> str:
    r, g, b = rgb
    return "#000000" if (r * 299 + g * 587 + b * 114) / 1000 > 140 else "#ffffff"


class Worker(threading.Thread):
    """Hilo dueño del mouse: hablar con el USB puede tardar varios segundos
    (el permiso de lectura por dongle reintenta solo), así que la interfaz
    nunca lo hace directamente y no se congela.

    Los trabajos llegan por ``jobs`` como ``(fn, done, error, silent)``:
    ``fn(mouse)`` corre aquí; su resultado (o el error) vuelve por
    ``results`` y la interfaz lo recoge con ``after``. Cuando está libre,
    el hilo drena los eventos del mouse y avisa la batería en cuanto la
    manda.
    """

    BATERIA_MS = 2.0        # cada cuánto mirar eventos cuando está libre

    def __init__(self):
        super().__init__(daemon=True)
        self.mouse: X11Mouse | None = None
        self.jobs: queue.Queue = queue.Queue()
        self.results: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._conn_lost = False
        self._id_modelo = None

    # --- ciclo del hilo -----------------------------------------------------

    def run(self):
        while not self._stop.wait(0.15):
            self._run_one_job()
            self._poll_events()

    def close(self):
        self._stop.set()
        self._close_mouse()

    def _run_one_job(self):
        try:
            fn, done, error, silent = self.jobs.get_nowait()
        except queue.Empty:
            return
        try:
            if self.mouse is None and not self._conn_lost:
                self._open()
            if self.mouse is None:
                raise device.MouseNotFound(
                    "No encontré el Attack Shark X11 (USB 1D57:FA55/FA60/FA65). "
                    "¿Está encendido y conectado (dongle o cable)?")
            resultado = fn(self.mouse)
        except device.MouseNotFound as e:
            self._close_mouse()
            self.results.put(("desconectado",))
            self.results.put(("error", e, silent, error))
        except Exception as e:      # nada de lo que pase aquí debe matar el hilo
            self.results.put(("error", e, silent, error))
        else:
            self.results.put(("ok", done, resultado))
            # la lectura recién hecha «despierta» al mouse por radio: es el
            # momento en que manda la batería. Si aún no la vimos, esperamos
            # un toque activo a que llegue (como los controladores del R1).
            self._busca_bateria(0.8)

    def _busca_bateria(self, timeout):
        """Drena los eventos esperando la primera batería (silencioso)."""
        if self.mouse is None or self.mouse.last_battery is not None:
            return
        try:
            bateria = self.mouse.wait_battery(timeout)
        except (OSError, device.ProtocolError):
            self._close_mouse()
            self.results.put(("desconectado",))
            return
        if bateria:
            self.results.put(("bateria", bateria))

    def _poll_events(self):
        """Drena la batería y demás eventos mientras el hilo está libre."""
        if self.mouse is None:
            return
        try:
            bateria = self.mouse.read_battery()
            if bateria:
                self.results.put(("bateria", bateria))
            if self.mouse.device_id not in (None, device.DEVICE_ID_X11) \
                    and self.mouse.device_id != self._id_modelo:
                self._id_modelo = self.mouse.device_id
                self.results.put(("modelo", self.mouse.device_id))
        except (OSError, device.ProtocolError):
            self._close_mouse()
            self.results.put(("desconectado",))

    def _open(self):
        try:
            self.mouse = X11Mouse()
        except (device.MouseNotFound, OSError):
            self._conn_lost = True          # no reintentar hasta que lo pidan
            raise
        pid_texto = device.PIDS.get(self.mouse.pid, "desconocido")
        self.results.put(("conectado", pid_texto, self.mouse.pid))
        # el mouse saluda con la batería justo al establecer comunicación:
        # la buscamos un momento y así aparece apenas se conecta
        self._busca_bateria(1.2)

    def _close_mouse(self):
        if self.mouse is not None:
            try:
                self.mouse.close()
            except OSError:
                pass
        self.mouse = None

    # --- pedidos de la interfaz ---------------------------------------------

    def submit(self, fn, done=None, error=None, silent=False):
        """Encola fn(mouse) para el hilo; done/error corren en la interfaz."""
        self._conn_lost = False             # si piden algo, reintenta conectar
        self.jobs.put((fn, done, error, silent))


class App(ttk.Frame):
    """Ventana del control del mouse (X11.bat): DPI, luces, sondeo,
    temporizadores, botones y macros, batería y respaldo."""

    def __init__(self, master=None):
        super().__init__(master, padding=0)
        self._style()

        self.stage_vars = []
        self.stage_hex = []
        self.stage_swatches = []
        self.colors = [list(c) for c in device.DpiConfig().colors]
        self.buttons: device.ButtonMap | None = None      # lo último leído del mouse
        self.button_changes: dict = {}                    # ranura -> nuevo ButtonSlot
        self.macro = device.Macro(id=1)
        self.gun_rgb = [0, 64, 0]
        self._busy = 0
        self._estado = "sin conectar"

        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        self.device_lbl = ttk.Label(top, text="Mouse: buscando…", foreground=MUTED)
        self.device_lbl.pack(side="left")
        self.battery_lbl = ttk.Label(top, text="", foreground=MUTED)
        self.battery_lbl.pack(side="left", padx=12)
        self.read_btn = ttk.Button(top, text="Leer del mouse", command=self._read_all)
        self.read_btn.pack(side="right")
        self.apply_btn = ttk.Button(top, text="Aplicar cambios", style="Accent.TButton",
                                    command=self._apply_all)
        self.apply_btn.pack(side="right", padx=6)

        self.worker = Worker()
        self.worker.start()

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10)
        nb.add(self._build_dpi(nb), text="  DPI y sensor  ")
        nb.add(self._build_light(nb), text="  Luces  ")
        nb.add(self._build_power(nb), text="  Sondeo y energía  ")
        nb.add(self._build_macros(nb), text="  Botones y macros  ")
        nb.add(self._build_backup(nb), text="  Respaldo  ")

        bar = ttk.Frame(self, padding=(10, 8))
        bar.pack(fill="x")
        self.status = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.status, padding=(12, 0), wraplength=560,
                  justify="left").pack(side="left")

        self.bind("<Destroy>", self._on_destroy, add="+")
        self.after(80, self._poll_results)
        self.after(250, self._startup)

    # --- estilo --------------------------------------------------------------

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background=PANEL, foreground=FG, fieldbackground=FIELD)
        style.configure("TFrame", background=PANEL)
        style.configure("TLabel", background=PANEL, foreground=FG)
        style.configure("TMuted.TLabel", background=PANEL, foreground=MUTED)
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=FIELD, foreground=FG, padding=(8, 4))
        style.map("TNotebook.Tab", background=[("selected", ACCENT)])
        style.configure("TButton", background=FIELD, foreground=FG)
        style.map("TButton", background=[("active", "#4a4d55")])
        style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff")
        style.map("Accent.TButton", background=[("active", "#e53935")])
        style.configure("TCheckbutton", background=PANEL, foreground=FG)
        style.configure("TRadiobutton", background=PANEL, foreground=FG)
        for widget in ("TLabel", "TCheckbutton", "TRadiobutton"):
            style.map(widget, foreground=[("disabled", "#6b6e75")], background=[("disabled", PANEL)])
        style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)],
                 selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", FG)])
        self.option_add("*TCombobox*Listbox.background", "#232428")
        self.option_add("*TCombobox*Listbox.foreground", FG)

    # --- pestañas ---------------------------------------------------------------

    def _build_dpi(self, parent):
        tab = ttk.Frame(parent, padding=10)
        header = ttk.Frame(tab)
        header.pack(fill="x", pady=(0, 6))
        ttk.Label(header, text="Etapa").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="DPI").grid(row=0, column=1, sticky="w", padx=8)
        ttk.Label(header, text="Color del indicador").grid(row=0, column=2, sticky="w")
        for stage in range(1, device.DPI_STAGES + 1):
            on = tk.BooleanVar(value=stage <= 6)
            default = device.DpiConfig().dpi[stage - 1]
            value = tk.StringVar(value=str(default) if default else "")
            hexvar = tk.StringVar(value=hex_color(self.colors[stage - 1]))
            self.stage_vars.append((on, value))
            self.stage_hex.append(hexvar)
            ttk.Checkbutton(header, text=f"{stage}", variable=on).grid(
                row=stage, column=0, sticky="w", pady=1)
            ttk.Entry(header, textvariable=value, width=9).grid(
                row=stage, column=1, sticky="w", padx=8, pady=1)
            swatch = tk.Label(header, textvariable=hexvar, width=9, anchor="center",
                              relief="flat", cursor="hand2")
            swatch.grid(row=stage, column=2, sticky="w", pady=1)
            swatch.bind("<Button-1>", lambda e, i=stage - 1: self._pick_color(i))
            self.stage_swatches.append(swatch)
            self._paint_swatch(stage - 1)

        extra = ttk.Frame(tab, padding=(0, 10))
        extra.pack(fill="x", pady=(10, 0))
        ttk.Label(extra, text="Etapa activa:").grid(row=0, column=0, sticky="w")
        self.stage_now = tk.IntVar(value=2)
        ttk.Combobox(extra, textvariable=self.stage_now, state="readonly", width=4,
                     values=list(range(1, device.DPI_STAGES + 1))).grid(
            row=0, column=1, sticky="w", padx=(6, 16))
        ttk.Label(extra, text="Al cambiar de etapa:").grid(row=0, column=2, sticky="w")
        self.indicator = tk.StringVar(value=INDICATOR_NAMES[device.IND_FLASH])
        ttk.Combobox(extra, textvariable=self.indicator, state="readonly", width=22,
                     values=list(INDICATOR_NAMES.values())).grid(row=0, column=3, sticky="w")
        self.angle_snap = tk.BooleanVar(value=False)
        self.ripple = tk.BooleanVar(value=True)
        ttk.Checkbutton(extra, text="Suavizar trazos (Angle Snap)", variable=self.angle_snap).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Checkbutton(extra, text="Ripple Control", variable=self.ripple).grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(extra, style="TMuted.TLabel",
                  text="El X11 no admite Motion Sync ni LOD configurables; se envían "
                       "desactivados.").grid(row=2, column=0, columnspan=4, sticky="w", pady=(8, 0))
        return tab

    def _build_light(self, parent):
        tab = ttk.Frame(parent, padding=10)
        self.light_mode = tk.StringVar(value=device.LIGHT_MODES[0][1])
        ttk.Label(tab, text="Modo:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(tab, textvariable=self.light_mode, state="readonly", width=34,
                     values=[name for _, name in device.LIGHT_MODES]).grid(
            row=0, column=1, sticky="w", padx=8, pady=4)
        self.light_hex = tk.StringVar(value=hex_color((0, 255, 0)))
        self.light_rgb = [0, 255, 0]
        swatch = tk.Label(tab, textvariable=self.light_hex, width=10, anchor="center",
                          cursor="hand2")
        swatch.grid(row=1, column=1, sticky="w", pady=4)
        swatch.bind("<Button-1>", lambda e: self._pick_light_color())
        ttk.Label(tab, text="Color:").grid(row=1, column=0, sticky="w")
        self._light_swatch = swatch
        self._paint_light()
        ttk.Label(tab, text="Brillo (1–8):").grid(row=2, column=0, sticky="w")
        self.brightness = tk.IntVar(value=8)
        ttk.Spinbox(tab, from_=1, to=8, textvariable=self.brightness, width=5).grid(
            row=2, column=1, sticky="w", padx=8, pady=4)
        ttk.Label(tab, text="Velocidad (1–5):").grid(row=3, column=0, sticky="w")
        self.led_speed = tk.IntVar(value=3)
        ttk.Spinbox(tab, from_=1, to=5, textvariable=self.led_speed, width=5).grid(
            row=3, column=1, sticky="w", padx=8, pady=4)
        ttk.Label(tab, style="TMuted.TLabel",
                  text="«Fijo/Respiración con el color de la etapa DPI» usa los colores "
                       "de la pestaña DPI.").grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(10, 0))
        return tab

    def _build_power(self, parent):
        tab = ttk.Frame(parent, padding=10)
        ttk.Label(tab, text="Tasa de sondeo:").grid(row=0, column=0, sticky="w")
        self.poll_hz = tk.IntVar(value=1000)
        for i, hz in enumerate((125, 250, 500, 1000)):
            ttk.Radiobutton(tab, text=f"{hz} Hz", value=hz, variable=self.poll_hz).grid(
                row=0, column=1 + i, sticky="w", padx=10)
        ttk.Label(tab, text="Apagar luces tras (min):").grid(row=1, column=0, sticky="w", pady=8)
        self.sleep_min = tk.StringVar(value="0.5")
        ttk.Combobox(tab, textvariable=self.sleep_min, state="readonly", width=6,
                     values=[str(s) for s in device.SLEEP_CHOICES]).grid(
            row=1, column=1, columnspan=3, sticky="w", padx=8)
        ttk.Label(tab, text="Sueño profundo (min):").grid(row=2, column=0, sticky="w", pady=4)
        self.deep_sleep = tk.IntVar(value=10)
        ttk.Spinbox(tab, from_=1, to=60, textvariable=self.deep_sleep, width=5).grid(
            row=2, column=1, sticky="w", padx=8)
        ttk.Label(tab, text="Antirrebote (ms):").grid(row=3, column=0, sticky="w", pady=4)
        self.debounce = tk.StringVar(value="8")
        ttk.Combobox(tab, textvariable=self.debounce, state="readonly", width=5,
                     values=[str(v) for v in device.DEBOUNCE_CHOICES]).grid(
            row=3, column=1, sticky="w", padx=8)
        ttk.Label(tab, style="TMuted.TLabel",
                  text="Valores altos de antirrebote evitan clics dobles a costa de "
                       "velocidad de respuesta.").grid(
            row=4, column=0, columnspan=4, sticky="w", pady=(10, 0))
        return tab

    def _build_backup(self, parent):
        tab = ttk.Frame(parent, padding=10)
        ttk.Button(tab, text="Guardar respaldo (.json)",
                   command=self._backup_save).grid(row=0, column=0, sticky="w", pady=4)
        ttk.Button(tab, text="Restaurar respaldo…",
                   command=self._backup_load).grid(row=1, column=0, sticky="w", pady=4)
        ttk.Label(tab, style="TMuted.TLabel",
                  text="El respaldo lee la configuración tal como está en el mouse.\n"
                       "Restaurar la aplica de inmediato.").grid(
            row=2, column=0, sticky="w", pady=(10, 0))
        ttk.Button(tab, text="Guardar diagnóstico…",
                   command=self._save_diag).grid(row=3, column=0, sticky="w", pady=(16, 4))
        ttk.Label(tab, style="TMuted.TLabel", wraplength=260, justify="left",
                  text="El diagnóstico intenta leer cada reporte y guarda los bytes crudos "
                       "que contesta el dongle. Si algo no funciona (por ejemplo, el mouse "
                       "enlazado por dongle o en Bluetooth), ese archivo lo delata.").grid(
            row=4, column=0, sticky="w", pady=(6, 0))
        return tab

    # --- botones del mouse -------------------------------------------------------

    def _build_macros(self, parent):
        tab = ttk.Frame(parent, padding=10)

        left = ttk.Frame(tab)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        ttk.Label(left, text="Botones del mouse").pack(anchor="w", pady=(0, 4))
        grid = ttk.Frame(left)
        grid.pack(anchor="w")
        ttk.Label(grid, text="Ranura").grid(row=0, column=0, sticky="w")
        ttk.Label(grid, text="Qué hace").grid(row=0, column=1, sticky="w", padx=8)
        self.slot_boxes: dict = {}
        for r, slot in enumerate(device.EDITABLE_SLOTS, start=1):
            ttk.Label(grid, text=f"{slot}. {device.SLOT_NAMES[slot]}").grid(
                row=r, column=0, sticky="w", pady=1)
            box = ttk.Combobox(grid, state="readonly", width=26,
                               values=[name for _, name in device.FIRMWARE_ACTIONS]
                                      + ["Tecla del teclado…", "Macro del mouse…"])
            box.grid(row=r, column=1, sticky="w", padx=8, pady=1)
            box.bind("<<ComboboxSelected>>", lambda e, s=slot: self._slot_chosen(s))
            self.slot_boxes[slot] = box
        self._refresh_slots()
        row = ttk.Frame(left)
        row.pack(anchor="w", pady=(10, 0))
        ttk.Button(row, text="Leer botones", command=self._read_buttons).pack(side="left")
        ttk.Button(row, text="Guardar botones", command=self._save_buttons).pack(
            side="left", padx=6)
        ttk.Label(left, style="TMuted.TLabel", wraplength=250, justify="left", text=(
            "Los clics izquierdo, derecho y central (ranuras 1–3) no se tocan para no "
            "dejar el mouse inutilizable. Los nombres dependen del firmware: si un cambio "
            "no responde, prueba otra ranura.")).pack(anchor="w", pady=(10, 0))

        right = ttk.Frame(tab)
        right.grid(row=0, column=1, sticky="ns")
        ttk.Label(right, text="Macros (se guardan dentro del mouse)").pack(anchor="w")
        head = ttk.Frame(right)
        head.pack(fill="x", pady=4)
        ttk.Label(head, text="Ranura").pack(side="left")
        self.macro_id = tk.IntVar(value=1)
        ttk.Spinbox(head, from_=1, to=8, width=4, textvariable=self.macro_id).pack(
            side="left", padx=4)
        ttk.Button(head, text="Leer macro", command=self._read_macro).pack(side="left")
        ttk.Label(head, text="Nombre").pack(side="left", padx=(12, 0))
        self.macro_name = tk.StringVar(value="")
        ttk.Entry(head, textvariable=self.macro_name, width=16).pack(side="left", padx=4)

        head2 = ttk.Frame(right)
        head2.pack(fill="x", pady=2)
        ttk.Label(head2, text="Modo").pack(side="left")
        self.macro_mode = tk.StringVar(value=device.MACRO_TYPE_NAMES[0])
        ttk.Combobox(head2, state="readonly", width=22, textvariable=self.macro_mode,
                     values=list(device.MACRO_TYPE_NAMES.values())).pack(side="left", padx=4)
        ttk.Label(head2, text="Repite").pack(side="left", padx=(10, 0))
        self.macro_loop = tk.IntVar(value=1)
        ttk.Spinbox(head2, from_=1, to=255, width=4, textvariable=self.macro_loop).pack(
            side="left", padx=4)
        ttk.Label(head2, text="Color del LED al reproducir:").pack(side="left", padx=(10, 0))
        self.macro_swatch = tk.Label(head2, text="      ", cursor="hand2")
        self.macro_swatch.pack(side="left")
        self.macro_swatch.bind("<Button-1>", lambda e: self._pick_gun_color())
        self._paint_gun()

        self.macro_view = ttk.Treeview(right, columns=("accion", "tecla", "espera"),
                                       show="headings", height=9)
        for col, title, width in (("accion", "Acción", 80), ("tecla", "Tecla o clic", 130),
                                  ("espera", "Espera antes (ms)", 110)):
            self.macro_view.heading(col, text=title)
            self.macro_view.column(col, width=width, anchor="w")
        self.macro_view.pack(fill="both", expand=True, pady=6)

        tools = ttk.Frame(right)
        tools.pack(fill="x")
        ttk.Button(tools, text="Insertar tecla…",
                   command=self._macro_insert_key).pack(side="left")
        ttk.Label(tools, text="Clic:").pack(side="left", padx=(8, 2))
        self.click_kind = tk.StringVar(value="Clic izquierdo")
        ttk.Combobox(tools, state="readonly", width=14, textvariable=self.click_kind,
                     values=list(device.MOUSE_CODES.values())).pack(side="left")
        ttk.Button(tools, text="Insertar clic", command=self._macro_insert_click).pack(
            side="left", padx=4)

        tools2 = ttk.Frame(right)
        tools2.pack(fill="x", pady=4)
        ttk.Button(tools2, text="Cambiar espera",
                   command=self._macro_edit_delay).pack(side="left")
        ttk.Button(tools2, text="+10 ms", command=lambda: self._macro_delay(10)).pack(
            side="left", padx=4)
        ttk.Button(tools2, text="−10 ms", command=lambda: self._macro_delay(-10)).pack(side="left")
        ttk.Button(tools2, text="Mínimo", command=lambda: self._macro_delay(0)).pack(
            side="left", padx=4)
        ttk.Button(tools2, text="Borrar evento", command=self._macro_delete).pack(side="left")
        ttk.Button(tools2, text="Vaciar", command=self._macro_clear).pack(side="left", padx=4)

        ttk.Label(right, style="TMuted.TLabel", wraplength=330, justify="left", text=(
            "La espera va ANTES de cada evento, en pasos de 10 ms. Cada macro admite 100 "
            "bytes de acciones (una demora mayor a 1270 ms gasta el doble). Para usarla, "
            "asignasela a un botón de la columna izquierda con «Macro del mouse…».")
        ).pack(anchor="w", pady=(6, 0))
        self.macro_info = ttk.Label(right, text="", style="TMuted.TLabel")
        self.macro_info.pack(anchor="w")
        ttk.Button(right, text="Guardar macro en el mouse", style="Accent.TButton",
                   command=self._save_macro).pack(anchor="e", pady=6)
        self._show_macro()
        return tab

    def _refresh_slots(self):
        """Muestra en cada ranura lo que hay en el mouse (o el cambio pendiente)."""
        for slot, box in self.slot_boxes.items():
            if slot in self.button_changes:
                box.set(self.button_changes[slot].describe())
            elif self.buttons is not None:
                box.set(self.buttons.slots[slot - 1].describe())
            else:
                box.set("")

    def _slot_chosen(self, slot):
        """Aplica la elección del combobox de una ranura."""
        value = self.slot_boxes[slot].get()
        if value in device.ACTION_BY_NAME:
            self.button_changes[slot] = device.ButtonSlot(device.ACTION_BY_NAME[value])
        elif value == "Tecla del teclado…":
            picked = self._ask_key_with_mods()
            if picked is None:
                self._refresh_slots()
                return
            usage, mods = picked
            self.button_changes[slot] = device.ButtonSlot(device.ACTION_KEY, mods, usage)
        elif value == "Macro del mouse…":
            mid = simpledialog.askinteger(
                "Macro del mouse", "Número de ranura de macro (1–8):", parent=self,
                initialvalue=self.macro_id.get(), minvalue=1, maxvalue=99)
            if mid is None:
                self._refresh_slots()
                return
            self.button_changes[slot] = device.ButtonSlot(device.ACTION_MACRO, 0, mid)
        else:                      # era la descripción de un cambio: dejarla como está
            return
        self._refresh_slots()

    def _ask_key_with_mods(self):
        """Pide una tecla y modificadores; devuelve (usage, máscara) o None.

        El AltGr ya no pasa por «Ctrl izq.»: Windows lo manda con un Ctrl de
        mentira detrás (ver captura.py).
        """
        win = tk.Toplevel(self)
        win.title("Tecla para el botón")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)
        ttk.Label(win, text="Presiona la tecla…", padding=(30, 16)).pack()
        mods_frame = ttk.Frame(win)
        mods_frame.pack(pady=(0, 10))
        mods = {}
        for bit, name in ((device.MOD_LCTRL, "Ctrl"), (device.MOD_LSHIFT, "Shift"),
                          (device.MOD_LALT, "Alt"), (device.MOD_LWIN, "Win")):
            var = tk.BooleanVar(value=False)
            ttk.Checkbutton(mods_frame, text=name, variable=var).pack(side="left", padx=4)
            mods[bit] = var
        key_lbl = ttk.Label(win, text="(ninguna)", foreground="#a0a0a0")
        key_lbl.pack(pady=(0, 10))
        result = {}

        def aceptar(keysym, keycode):
            if not win.winfo_exists():
                return
            e = SimpleNamespace(keysym=keysym, keycode=keycode)
            usage = self._tk_to_usage(e)
            if usage is not None:
                result["usage"] = usage
                key_lbl.configure(
                    text=device.KEY_NAMES.get(usage, f"tecla 0x{usage:02X}"),
                    foreground="#e6e6e6")

        caza = captura.CazaTeclas(
            aceptar, lambda ms, fn: self.after(ms, fn), self.after_cancel)

        def on_key(e):
            caza.tecla(e.keysym, e.keycode)
            return "break"

        def cancel():
            result.clear()
            caza.cerrar()
            win.destroy()

        ttk.Button(win, text="Aceptar", command=win.destroy).pack(
            side="left", padx=(30, 4), pady=(0, 14))
        ttk.Button(win, text="Cancelar", command=cancel).pack(side="left", pady=(0, 14))
        win.bind("<KeyPress>", on_key)
        win.bind("<Escape>", lambda e: cancel())
        win.protocol("WM_DELETE_WINDOW", cancel)
        win.grab_set()
        win.focus_force()
        self.wait_window(win)
        if "usage" not in result:
            return None
        mask = 0
        for bit, var in mods.items():
            if var.get():
                mask |= bit
        return result["usage"], mask

    def _tk_to_usage(self, event):
        """Tecla capturada en Tk → usage ID HID (o None si no se reconoce)."""
        try:
            from . import macros as ym
            mapped = ym.tk_key_to_event(event.keysym, event.keycode)
        except Exception:
            mapped = None
        if mapped:
            is_mod, code = mapped
            if is_mod:
                return 0xE0 + code.bit_length() - 1
            return code
        ks = (event.keysym or "").lower()
        if len(ks) == 1 and "a" <= ks <= "z":
            return 0x04 + ord(ks) - ord("a")
        if len(ks) == 1 and ks.isdigit():
            return 0x1E + int(ks)
        return None

    def _read_buttons(self):
        self._job(lambda mouse: mouse.read_buttons(), done=self._show_buttons,
                  ocupado="Leyendo los botones…")

    def _show_buttons(self, buttons):
        self.buttons = buttons
        self.button_changes.clear()
        self._refresh_slots()
        self.status.set("Botones leídos del mouse.")

    def _save_buttons(self):
        if not self.button_changes:
            self.status.set("No hay cambios de botones pendientes.")
            return
        if self.buttons is None:
            self._read_buttons()
            self.status.set("Primero lee los botones: pulsa «Leer botones» otra vez.")
            return
        new_map = device.ButtonMap(profile=self.buttons.profile,
                                   slots=list(self.buttons.slots))
        for slot, value in self.button_changes.items():
            new_map.slots[slot - 1] = value

        def escribir(mouse):
            return mouse.write_buttons(new_map)

        self._job(escribir, done=lambda eco: self._show_buttons_save(eco, new_map),
                  ocupado="Guardando los botones…")

    def _show_buttons_save(self, eco, new_map):
        self.buttons = new_map
        self.button_changes.clear()
        self._refresh_slots()
        if eco is None:
            self.status.set("Botones guardados (no se pudo verificar: mueve el "
                            "mouse y pulsa «Leer botones» para confirmar).")
        else:
            self.status.set("Botones guardados y verificados en el mouse.")

    # --- macros del mouse ----------------------------------------------------------

    def _pick_gun_color(self):
        rgb, _ = colorchooser.askcolor(tuple(self.gun_rgb), parent=self)
        if rgb:
            self.gun_rgb = [int(v) for v in rgb]
            self._paint_gun()

    def _paint_gun(self):
        rgb = tuple(int(v) for v in self.gun_rgb)
        self.macro_swatch.configure(bg="#%02x%02x%02x" % rgb,
                                    fg="#000000" if sum(rgb) / 3 > 140 else "#ffffff")

    def _read_macro(self):
        mid = int(self.macro_id.get())
        self._job(lambda mouse: mouse.read_macro(mid),
                  done=lambda m: self._show_macro_read(m, mid),
                  ocupado=f"Leyendo la macro {mid}…")

    def _show_macro_read(self, macro, mid):
        self.macro = macro
        self.gun_rgb = list(macro.gun_rgb)
        self._show_macro()
        self.status.set(f"Macro de la ranura {mid} leída del mouse.")

    def _show_macro(self):
        m = self.macro
        self.macro_name.set(m.name)
        self.macro_mode.set(device.MACRO_TYPE_NAMES.get(m.macro_type, f"modo {m.macro_type}"))
        self.macro_loop.set(max(1, m.loop_times))
        self._paint_gun()
        self.macro_view.delete(*self.macro_view.get_children())
        for i, a in enumerate(m.actions):
            self.macro_view.insert("", "end", iid=str(i),
                                   values=("Presiona" if a.down else "Suelta",
                                           a.label(), a.delay_ms))
        self._macro_info()

    def _macro_info(self):
        try:
            used = len(self.macro.action_pool())
            self.macro_info.configure(
                text=f"Acciones: {used} de {device.MACRO_ACTION_BYTES} bytes · "
                     f"dura unos {self.macro.total_ms() / 1000:.1f} s por vuelta",
                foreground="#ff8a80" if used >= device.MACRO_ACTION_BYTES else FG)
        except ValueError as e:
            self.macro_info.configure(text=str(e), foreground="#ff8a80")

    def _macro_selected_rows(self):
        return sorted(int(x) for x in self.macro_view.selection())

    def _macro_select(self, rows):
        rows = [str(r) for r in rows if 0 <= r < len(self.macro.actions)]
        if rows:
            self.macro_view.selection_set(rows)
            self.macro_view.see(rows[-1])

    def _macro_insert_key(self):
        usage = self._ask_macro_key()
        if usage is None:
            return
        rows = self._macro_selected_rows()
        at = rows[-1] + 1 if rows else len(self.macro.actions)
        self.macro.actions[at:at] = [device.MacroAction(code=usage, down=True, delay_ms=20),
                                     device.MacroAction(code=usage, down=False, delay_ms=20)]
        self._show_macro()
        self._macro_select([at, at + 1])

    def _ask_macro_key(self):
        win = tk.Toplevel(self)
        win.title("Tecla de la macro")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)
        ttk.Label(win, text="Presiona la tecla…", padding=(30, 20)).pack()
        result = []

        def aceptar(keysym, keycode):
            if result or not win.winfo_exists():
                return
            e = SimpleNamespace(keysym=keysym, keycode=keycode)
            usage = self._tk_to_usage(e)
            if usage is not None:
                result.append(usage)
                caza.cerrar()
                win.destroy()

        caza = captura.CazaTeclas(
            aceptar, lambda ms, fn: self.after(ms, fn), self.after_cancel)

        def on_key(e):
            caza.tecla(e.keysym, e.keycode)
            return "break"

        win.bind("<KeyPress>", on_key)
        ttk.Button(win, text="Cancelar", takefocus=0, command=win.destroy).pack(pady=(0, 14))
        win.grab_set()
        win.focus_force()
        self.wait_window(win)
        return result[0] if result else None

    def _macro_insert_click(self):
        code = device.CODE_BY_CLICK.get(self.click_kind.get(), 0xF1)
        rows = self._macro_selected_rows()
        at = rows[-1] + 1 if rows else len(self.macro.actions)
        self.macro.actions[at:at] = [device.MacroAction(code=code, down=True, delay_ms=20),
                                     device.MacroAction(code=code, down=False, delay_ms=20)]
        self._show_macro()
        self._macro_select([at, at + 1])

    def _macro_edit_delay(self):
        rows = self._macro_selected_rows()
        if not rows:
            return
        value = simpledialog.askinteger(
            "Espera", "Milisegundos de espera antes del evento (múltiplo de 10),\n"
                      "aplicados a todos los seleccionados:", parent=self,
            initialvalue=self.macro.actions[rows[0]].delay_ms,
            minvalue=0, maxvalue=device.MACRO_DELAY_MS_MAX)
        if value is not None:
            for r in rows:
                self.macro.actions[r].delay_ms = value // 10 * 10
            self._show_macro()
            self._macro_select(rows)

    def _macro_delay(self, delta):
        rows = self._macro_selected_rows()
        for r in rows:
            new = device.MACRO_DELAY_STEP if delta == 0 else self.macro.actions[r].delay_ms + delta
            self.macro.actions[r].delay_ms = max(
                0, min(new, device.MACRO_DELAY_MS_MAX)) // 10 * 10
        self._show_macro()
        self._macro_select(rows)

    @staticmethod
    def _macro_partner(actions, i):
        ev = actions[i]
        rng = range(i + 1, len(actions)) if ev.down else range(i - 1, -1, -1)
        for j in rng:
            other = actions[j]
            if other.code == ev.code and other.down != ev.down:
                return j
        return None

    def _macro_delete(self):
        rows = set(self._macro_selected_rows())
        if not rows:
            return
        for r in list(rows):                       # borrar también su par
            partner = self._macro_partner(self.macro.actions, r)
            if partner is not None:
                rows.add(partner)
        for r in sorted(rows, reverse=True):
            del self.macro.actions[r]
        self._show_macro()
        if self.macro.actions:
            self._macro_select([min(min(rows), len(self.macro.actions) - 1)])

    def _macro_clear(self):
        self.macro.actions.clear()
        self._show_macro()

    def _save_macro(self):
        if not self.macro.actions:
            messagebox.showerror("Macro vacía", "Agrega al menos un evento a la macro.")
            return
        self.macro.id = max(1, min(int(self.macro_id.get()), 255))
        self.macro.name = self.macro_name.get().strip() or f"Macro {self.macro.id}"
        self.macro.macro_type = device.MACRO_TYPE_BY_NAME.get(self.macro_mode.get(), 0x00)
        self.macro.loop_times = max(1, min(int(self.macro_loop.get() or 1), 255))
        self.macro.gun_rgb = tuple(int(v) for v in self.gun_rgb)
        try:
            self.macro.action_pool()               # valida los 100 bytes
        except ValueError as e:
            messagebox.showerror("Macro muy grande", str(e))
            return
        macro = self.macro

        def escribir(mouse):
            return mouse.write_macro(macro)

        self._job(escribir, done=lambda eco: self._show_macro_save(eco, macro),
                  ocupado=f"Guardando la macro {macro.id}…")

    def _show_macro_save(self, eco, macro):
        self._show_macro()
        verificado = ("guardada y verificada" if eco is not None
                      else "guardada (no se pudo verificar: pulsa «Leer macro» para "
                           "confirmar)")
        self.status.set(f"Macro «{macro.name}» {verificado} en la ranura "
                        f"{macro.id}. Asignasela a un botón con «Macro del mouse…».")

    # --- diagnóstico ---------------------------------------------------------------

    def _save_diag(self):
        def leer(mouse):
            lines = [f"Diagnóstico del Attack Shark X11 — {time.strftime('%Y-%m-%d %H:%M:%S')}",
                     f"Puerto: {mouse.pid:#06x} "
                     f"({device.PIDS.get(mouse.pid, 'desconocido')})"]
            if mouse.device_id is not None:
                lines.append(f"Id de modelo reportado: {mouse.device_id:#04x}")
            lines.append("")
            for rid, name in ((device.RID_DPI, "DPI"), (device.RID_LIGHT, "luces"),
                              (device.RID_POLL, "sondeo"), (device.RID_BUTTONS, "botones"),
                              (device.RID_MACRO, "macro ranura 1")):
                try:
                    data = mouse.read_report(rid, parameter=1)
                    lines.append(f"Reporte 0x{rid:02X} ({name}): OK, {len(data)} bytes")
                    lines.append("  " + data.hex())
                except (device.ProtocolError, OSError) as e:
                    lines.append(f"Reporte 0x{rid:02X} ({name}): FALLÓ: {e}")
            lines.append("")
            lines.append("Últimos reportes intercambiados (el más reciente al final):")
            for kind, rid, data in getattr(mouse, "trace", []):
                lines.append(f"  {kind} 0x{rid:02X}: {bytes(data).hex()}")
            return lines

        self._job(leer, done=self._show_diag, ocupado="Recolectando el diagnóstico…")

    def _show_diag(self, lines):
        APP_DIR.mkdir(parents=True, exist_ok=True)
        path = APP_DIR / "diagnostico-x11.txt"
        path.write_text("\n".join(lines), encoding="utf-8")
        messagebox.showinfo(
            "Diagnóstico",
            f"Guardado en:\n{path}\n\nSi algo no funciona, ese archivo muestra los bytes "
            "crudos que contesta el dongle: compártelo para investigarlo.")
        self.status.set(f"Diagnóstico guardado en {path}")

    # --- colores --------------------------------------------------------------

    def _pick_color(self, index):
        rgb, hexv = colorchooser.askcolor(self.colors[index], parent=self)
        if rgb:
            self.colors[index] = [int(v) for v in rgb]
            self.stage_hex[index].set(hexv.lower())
            self._paint_swatch(index)

    def _paint_swatch(self, index):
        rgb = tuple(self.colors[index])
        self.stage_swatches[index].configure(bg=hex_color(rgb), fg=text_color(rgb))

    def _pick_light_color(self):
        rgb, hexv = colorchooser.askcolor(self.light_rgb, parent=self)
        if rgb:
            self.light_rgb = [int(v) for v in rgb]
            self.light_hex.set(hexv.lower())
            self._paint_light()

    def _paint_light(self):
        rgb = tuple(self.light_rgb)
        self._light_swatch.configure(bg=hex_color(rgb), fg=text_color(rgb))

    # --- conexión y hilo de fondo ------------------------------------------

    def _on_destroy(self, event):
        if event.widget is self:
            self.worker.close()

    def _set_busy(self, delta, texto=None):
        self._busy = max(0, self._busy + delta)
        ocupado = self._busy > 0
        for btn in (self.read_btn, self.apply_btn):
            btn.state(["disabled" if ocupado else "!disabled"])
        if texto:
            self.status.set(texto)
        elif not ocupado:
            self.status.set("")

    def _poll_results(self):
        """Recoge lo que dejó el hilo del mouse (batería, resultados, errores)."""
        try:
            while True:
                self._dispatch(self.worker.results.get_nowait())
        except queue.Empty:
            pass
        self.after(80, self._poll_results)

    def _dispatch(self, msg):
        tipo = msg[0]
        if tipo == "bateria":
            estado, pct = msg[1]
            self.battery_lbl.configure(text=f"Batería: {pct} % ({estado})")
        elif tipo == "conectado":
            self.device_lbl.configure(text=f"Mouse: conectado ({msg[1]})")
            self._estado = f"conectado ({msg[1]})"
        elif tipo == "modelo":
            self.status.set(f"Ojo: detecté modelo id 0x{msg[1]:02X}; "
                            "esto está probado solo con el X11.")
        elif tipo == "desconectado":
            self.device_lbl.configure(text="Mouse: sin conectar")
            self.battery_lbl.configure(text="")
            self._estado = "sin conectar"
        elif tipo == "ok":
            _, done, resultado = msg
            self._set_busy(-1)
            if done is not None:
                done(resultado)
        elif tipo == "error":
            _, exc, silent, handler = msg
            self._set_busy(-1)
            if handler is not None:
                handler(exc)
            elif silent:
                self.status.set(str(exc))
            else:
                messagebox.showerror("Error", str(exc), parent=self)

    def _job(self, fn, done=None, error=None, silent=False, ocupado="Hablando con el mouse…"):
        """Corre fn(mouse) en el hilo de fondo; done/error corren aquí."""
        self._set_busy(1, ocupado)
        self.worker.submit(fn, done=done, error=error, silent=silent)

    def _startup(self):
        self._read_all(silent=True)

    # --- lectura y escritura ------------------------------------------------------

    def _read_all(self, silent=False):
        def leer(mouse):
            dpi = mouse.read_dpi()
            light = mouse.read_lighting()
            poll = mouse.read_polling()
            try:                                # los botones son opcionales
                buttons = mouse.read_buttons()
            except (device.ProtocolError, OSError):
                buttons = None
            return dpi, light, poll, buttons

        self._job(leer, done=self._show_read,
                  error=None if silent else self._error_read,
                  silent=silent, ocupado="Leyendo el mouse…")

    def _error_read(self, exc):
        # Típico recién conectado por dongle: el mouse estaba dormido y el
        # dongle contestó con datos viejos. Aviso corto, sin ventana.
        self.status.set(f"No pude leer el mouse ({exc}). Muévelo o haz un clic "
                        "y pulsa «Leer del mouse» otra vez.")

    def _show_read(self, resultado):
        dpi, light, poll, buttons = resultado
        for i, (on, value) in enumerate(self.stage_vars):
            on.set(dpi.stage_enabled(i + 1))
            value.set(str(dpi.dpi[i]) if dpi.dpi[i] else "")
            self.colors[i] = list(dpi.colors[i])
            self.stage_hex[i].set(hex_color(dpi.colors[i]))
            self._paint_swatch(i)
        self.stage_now.set(dpi.current_stage)
        self.indicator.set(INDICATOR_NAMES.get(dpi.indicator, INDICATOR_NAMES[device.IND_FLASH]))
        self.angle_snap.set(dpi.angle_snap)
        self.ripple.set(dpi.ripple_control)

        names = {v: n for v, n in device.LIGHT_MODES}
        self.light_mode.set(names.get(light.mode, f"modo {light.mode}"))
        self.light_rgb = list(light.rgb)
        self.light_hex.set(hex_color(light.rgb))
        self._paint_light()
        self.brightness.set(light.brightness)
        self.led_speed.set(light.led_speed)

        self.poll_hz.set(poll.hz)
        self.sleep_min.set(str(light.sleep))
        self.deep_sleep.set(light.deep_sleep)
        self.debounce.set(str(light.debounce))
        if buttons is not None:
            self.buttons = buttons
            self.button_changes.clear()
        self._refresh_slots()
        self.status.set("Configuración leída del mouse.")

    def _collect(self):
        dpi = device.DpiConfig()
        dpi.active_mask = 0
        for i, (on, value) in enumerate(self.stage_vars):
            text = value.get().strip()
            number = int(text) if text else 0
            if not 0 <= number <= device.DPI_MAX:
                raise ValueError(f"La etapa {i + 1} debe estar entre 0 y "
                                 f"{device.DPI_MAX} DPI.")
            dpi.dpi[i] = number
            dpi.colors[i] = tuple(self.colors[i])
            if on.get():
                if number < device.DPI_MIN:
                    raise ValueError(f"La etapa {i + 1} está activa: ponle al menos "
                                     f"{device.DPI_MIN} DPI.")
                dpi.active_mask |= 1 << i
        if not dpi.active_mask:
            raise ValueError("Activa al menos una etapa DPI.")
        dpi.current_stage = int(self.stage_now.get())
        dpi.indicator = INDICATOR_BY_NAME[self.indicator.get()]
        dpi.angle_snap = bool(self.angle_snap.get())
        dpi.ripple_control = bool(self.ripple.get())

        light = device.LightingConfig()
        by_name = {name: v for v, name in device.LIGHT_MODES}
        light.mode = by_name[self.light_mode.get()]
        light.rgb = tuple(self.light_rgb)
        light.brightness = int(self.brightness.get())
        light.led_speed = int(self.led_speed.get())
        light.sleep = float(self.sleep_min.get())
        light.deep_sleep = int(self.deep_sleep.get())
        light.debounce = int(self.debounce.get())

        poll = device.PollingConfig(hz=int(self.poll_hz.get()))
        return dpi, light, poll

    def _apply_all(self):
        try:
            dpi, light, poll = self._collect()
        except (ValueError, KeyError) as e:
            messagebox.showerror("Valor inválido", str(e), parent=self)
            return

        def escribir(mouse):
            # cada escritura devuelve el eco verificado o None (sin verificar)
            return (("DPI", mouse.write_dpi(dpi) is not None),
                    ("luces", mouse.write_lighting(light) is not None),
                    ("tasa de sondeo", mouse.write_polling(poll) is not None))

        self._job(escribir, done=self._show_apply, ocupado="Escribiendo en el mouse…")

    def _show_apply(self, hechos):
        partes = [nombre if bien else f"{nombre} (sin verificar)"
                  for nombre, bien in hechos]
        if all(bien for _, bien in hechos):
            self.status.set("Listo: aplicados y verificados — " + ", ".join(partes) + ".")
        else:
            self.status.set("Aplicado: " + ", ".join(partes)
                            + ". Mueve el mouse y pulsa «Leer del mouse» si "
                              "quieres confirmarlo.")

    # --- respaldo --------------------------------------------------------------------

    def _backup_save(self):
        def leer(mouse):
            return {
                "format": "x11-control/1",
                "dpi": asdict(mouse.read_dpi()),
                "luces": asdict(mouse.read_lighting()),
                "sondeo": asdict(mouse.read_polling()),
            }

        self._job(leer, done=self._show_backup_save, ocupado="Guardando el respaldo…")

    def _show_backup_save(self, data):
        path = filedialog.asksaveasfilename(
            parent=self, initialdir=APP_DIR, defaultextension=".json",
            filetypes=[("Respaldo del X11", "*.json")])
        if not path:
            return
        Path(path).write_text(json.dumps(data, indent=1, ensure_ascii=False),
                               encoding="utf-8")
        self.status.set(f"Respaldo guardado en {path}")

    def _backup_load(self):
        path = filedialog.askopenfilename(
            parent=self, initialdir=APP_DIR, filetypes=[("Respaldo del X11", "*.json")])
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if data.get("format") != "x11-control/1":
                raise ValueError("Este archivo no es un respaldo de x11-control.")
            dpi = device.DpiConfig(**data["dpi"])
            light = device.LightingConfig(**data["luces"])
            poll = device.PollingConfig(**data["sondeo"])
        except (ValueError, KeyError, TypeError) as e:
            messagebox.showerror("Respaldo inválido", str(e), parent=self)
            return

        def escribir(mouse):
            mouse.write_dpi(dpi)
            mouse.write_lighting(light)
            mouse.write_polling(poll)

        self._job(escribir, done=lambda _: self._backup_restored(path),
                  ocupado="Restaurando el respaldo…")

    def _backup_restored(self, path):
        self._read_all()
        self.status.set(f"Respaldo de {path} restaurado.")


def main():
    root = tk.Tk()
    root.title("Attack Shark X11 — control")
    root.configure(bg=BG)
    root.resizable(False, False)
    from .reportes import en_tk
    en_tk(root)
    App(root).pack(fill="both", expand=True)
    root.mainloop()
