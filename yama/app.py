"""Ventana principal: iluminación, macros en G1–G12 (con acciones del
software: abrir programas, bucles y textos), perfiles (con su programa) y
respaldos."""
from __future__ import annotations

import json
import os
import queue
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import acciones
from . import appprofiles, captura, device, disenos, layout
from . import macros as mc
from . import vigia
from .effects import BY_CODE, CUSTOM, reload_names
from .lighting import LightingTab
from .profiles import Perfiles, ProfileEditor
from .theme import APP_DIR, BG, FG, PANEL, abrir_carpeta, cargar_ajustes, guardar_ajustes

FACTORY = "De fábrica"
NUEVO_PROGRAMA = "Abrir programa…"
NUEVO_BUCLE = "Repetir en bucle…"
NUEVO_TEXTO = "Texto…"
# Con espera 0 el teclado se salta el evento (p. ej. Shift no alcanza a aplicarse).
MIN_DELAY_MS = 10


def _demora_texto(v):
    """6.0 → "6", 6.5 → "6.5": para el Spinbox de la demora."""
    v = float(v)
    return str(int(v)) if v == int(v) else str(v)


class App(ttk.Frame):
    """Página del teclado (Yama.bat): se incrusta en su propia ventana."""

    def __init__(self, master=None):
        super().__init__(master, padding=0)
        self._style()
        reload_names()          # nombres de efectos ajustados por el usuario
        layout.cargar_grupos_extra()   # grupos guardados (p. ej. «Multimedia»)

        # el perfil a editar se recuerda entre sesiones: la marca de activo
        # del teclado no es de fiar para esto (ver read_active_profile)
        ajustes = cargar_ajustes()
        perfil = ajustes.get("perfil", 0)
        if not isinstance(perfil, int) or not 0 <= perfil < device.PROFILES:
            perfil = 0
        self.profile = tk.IntVar(value=perfil)
        self.lighting = [None] * device.PROFILES
        self.colors = [[(0, 0, 0)] * device.LED_COUNT for _ in range(device.PROFILES)]
        self.secciones = [None] * device.PROFILES     # secciones de teclas (o None)
        self.macros: list[mc.Macro] = []
        self.assign = [{n: None for n in range(1, 13)} for _ in range(device.PROFILES)]
        self.recording = False
        self._insert_at = 0
        self.macro_limit = device.MACRO_AREA_LIMIT
        self._pressed = set()
        self._last_event_time = None
        self._macros_sucias = False    # hay macros sin guardar en el teclado
        self._macros_leidas = False    # ¿se pudieron leer las macros del teclado?
        self._arranque_reintentos = 0  # veces que se reintentó leer al arrancar

        # acciones del software (abrir programas, bucles) y perfiles
        self.acciones = acciones.Acciones()
        self.perfiles = Perfiles()
        self.motor = appprofiles.MotorProgramas()
        self._cola = queue.Queue()         # eventos del gancho y del vigilante
        self._gancho = vigia.GanchoTeclado(self._cola)
        self._vigilante = vigia.VigilaProcesos(self._cola)
        self._bucles: dict[str, str] = {}  # id de acción → id de after()
        self._applying = False
        self.profile_dirty = False

        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        ttk.Label(top, text="Perfil a editar:").pack(side="left")
        for p in range(device.PROFILES):
            ttk.Radiobutton(top, text=f"P{p + 1}", value=p, variable=self.profile,
                            command=self._profile_changed).pack(side="left", padx=4)
        ttk.Button(top, text="Leer del teclado", command=self.load_all).pack(side="right")

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.nb = nb
        self.lighting_tab = LightingTab(nb, self)
        nb.add(self.lighting_tab, text="  Iluminación  ")
        nb.add(self._build_macros(nb), text="  Macros G1–G12  ")
        nb.add(self._build_profiles(nb), text="  Perfiles  ")
        nb.add(self._build_backup(nb), text="  Respaldo  ")

        self.status = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.status, padding=(10, 0, 10, 8)).pack(fill="x")

        self._gancho.set_combos(self.acciones.combos())
        self._gancho.set_marcas(acciones.combos_marca())   # clics «Insertar botón…»
        self._gancho.start()
        self._rebuild_mapa()
        self._vigilante.start()
        self.after(300, self._poll_eventos)
        self.after(100, self._startup)

    # --- utilidades ---------------------------------------------------------

    def _style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background=PANEL, foreground=FG, fieldbackground="#3a3c42")
        style.configure("TFrame", background=PANEL)
        style.configure("TLabel", background=PANEL, foreground=FG)
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background="#3a3c42", foreground=FG, padding=(8, 4))
        style.map("TNotebook.Tab", background=[("selected", "#c62828")])
        style.configure("TButton", background="#3a3c42", foreground=FG)
        style.map("TButton", background=[("active", "#4a4d55")])
        style.configure("Accent.TButton", background="#c62828", foreground="#ffffff")
        style.map("Accent.TButton", background=[("active", "#e53935")])
        style.configure("Treeview", background="#232428", fieldbackground="#232428", foreground=FG)
        style.configure("TRadiobutton", background=PANEL, foreground=FG)
        style.configure("TCheckbutton", background=PANEL, foreground=FG)
        for widget in ("TLabel", "TCheckbutton", "TRadiobutton"):
            style.map(widget, foreground=[("disabled", "#6b6e75")], background=[("disabled", PANEL)])
        style.map("TCombobox", fieldbackground=[("readonly", "#3a3c42")], foreground=[("readonly", FG)],
                  selectbackground=[("readonly", "#3a3c42")], selectforeground=[("readonly", FG)])
        self.option_add("*TCombobox*Listbox.background", "#232428")
        self.option_add("*TCombobox*Listbox.foreground", FG)

    def with_keyboard(self, action, done_msg=None, silent=False, parent=None):
        """Corre action(kb) con el teclado abierto y sesión iniciada.

        Con silent=True no abre diálogos de error (el mensaje queda en la
        barra de estado): sirve al arrancar, cuando aún puede que el teclado
        no esté conectado.
        """
        try:
            with device.Yama() as kb, kb.session():
                result = action(kb)
        except device.KeyboardNotFound as e:
            if silent:
                self.status.set(str(e))
                return None
            messagebox.showerror("Teclado no encontrado", str(e), parent=parent)
            return None
        except (device.ProtocolError, ValueError, OSError) as e:
            if silent:
                self.status.set(f"Error al hablar con el teclado: {e}")
                return None
            messagebox.showerror("Error", str(e), parent=parent)
            return None
        if done_msg:
            self.status.set(done_msg)
        return result if result is not None else True

    def _startup(self):
        APP_DIR.mkdir(parents=True, exist_ok=True)
        first = APP_DIR / "respaldo-inicial.json"
        if not first.exists():
            data = self.with_keyboard(lambda kb: kb.dump(), silent=True)
            if data:
                first.write_text(json.dumps(data, indent=1), encoding="utf-8")
        self.load_all(silent=True)
        if not self._macros_leidas and not self._arranque_reintentos:
            # el teclado no contestó (se conectó tarde…): una vuelta más
            self._arranque_reintentos = 1
            self.after(2500, self._startup)

    def load_all(self, silent=False):
        def read(kb):
            active = kb.read_active_profile()
            lighting = [kb.read_lighting(p) for p in range(device.PROFILES)]
            colors = [kb.read_colors(p) for p in range(device.PROFILES)]
            keymaps = [kb.read_keymap(p) for p in range(device.PROFILES)]
            blob = kb.read_macros_blob()
            return active, lighting, colors, keymaps, blob, kb.read_macro_limit()

        res = self.with_keyboard(read, silent=silent)
        if not res:
            return
        active, self.lighting, self.colors, keymaps, blob, self.macro_limit = res
        self.macros = mc.decode_blob(blob)
        for p, km in enumerate(keymaps):
            for n, idx in layout.G_KEY_INDEX.items():
                entry = km[idx * 3:idx * 3 + 3]
                is_macro = entry[0] == 0x05 and entry[1] == 0x01
                self.assign[p][n] = entry[2] if is_macro else None
        self._separar_macros_de_accion()
        self._macros_sucias = False
        self._macros_leidas = True
        self._profile_changed()
        self._refresh_macro_list()
        editando = self.profile.get()
        if active != editando:
            # la marca (byte 0x11) es la que dejó el software al activar un
            # perfil; no cambia al cambiar de perfil con las teclas del
            # teclado, así que aquí solo se avisa de ella, sin mover el editor
            self.status.set(
                f"Leído del teclado. El teclado tiene guardada la marca de activo "
                f"en P{active + 1} (se pone al activar un perfil desde el "
                f"software o al arrancar el PC); editas P{editando + 1}.")
        else:
            self.status.set(f"Leído del teclado. Perfil activo: P{active + 1}.")

    def _separar_macros_de_accion(self):
        """Saca de la lista las macros de disparo (se regeneran solas) y
        recoloca los índices que apuntaban a ellas."""
        nombres = {acciones.nombre_macro(a): a["id"] for a in self.acciones.items}
        autos = [i for i, m in enumerate(self.macros) if m.name in nombres]
        if not autos:
            return
        conjunto = set(autos)
        mapa = {}
        nuevas = []
        corrimiento = 0
        for i, m in enumerate(self.macros):
            if i in conjunto:
                corrimiento += 1
            else:
                mapa[i] = i - corrimiento
                nuevas.append(m)
        self.macros = nuevas
        for p in range(device.PROFILES):
            for n in range(1, 13):
                valor = self.assign[p][n]
                if isinstance(valor, int):
                    self.assign[p][n] = mapa.get(valor, None)
        # las asignaciones guardadas en este PC mandan sobre el teclado
        for perfil, teclas in self.acciones.asignaciones.items():
            for n, iden in teclas.items():
                self.assign[int(perfil)][int(n)] = "accion:" + iden

    def _profile_changed(self):
        ajustes = cargar_ajustes()
        ajustes["perfil"] = self.profile.get()
        guardar_ajustes(ajustes)
        self.lighting_tab.show()
        self._show_assignments()

    # --- macros -------------------------------------------------------------

    def _build_macros(self, parent):
        frame = ttk.Frame(parent, padding=10)

        left = ttk.Frame(frame)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        ttk.Label(left, text="Macros guardadas").pack(anchor="w")
        self.macro_list = tk.Listbox(left, height=14, width=24, bg="#232428", fg=FG,
                                     selectbackground="#c62828", exportselection=False,
                                     highlightthickness=0, borderwidth=0)
        self.macro_list.pack(fill="y", expand=True)
        self.macro_list.bind("<<ListboxSelect>>", lambda e: self._show_macro())
        row = ttk.Frame(left)
        row.pack(fill="x", pady=4)
        ttk.Button(row, text="Nueva", command=self._new_macro).pack(side="left")
        ttk.Button(row, text="Borrar", command=self._delete_macro).pack(side="left", padx=4)

        mid = ttk.Frame(frame)
        mid.grid(row=0, column=1, sticky="nsew")
        head = ttk.Frame(mid)
        head.pack(fill="x")
        ttk.Label(head, text="Nombre").pack(side="left")
        self.name_var = tk.StringVar()
        name_entry = ttk.Entry(head, textvariable=self.name_var, width=22)
        name_entry.pack(side="left", padx=6)
        name_entry.bind("<KeyRelease>", lambda e: self._rename_macro())
        ttk.Label(head, text="Repetir").pack(side="left", padx=(10, 0))
        self.repeat_var = tk.IntVar(value=1)
        ttk.Spinbox(head, from_=1, to=255, width=5, textvariable=self.repeat_var,
                    command=self._set_repeat).pack(side="left", padx=6)

        self.events_view = ttk.Treeview(mid, columns=("acc", "tecla", "espera"), show="headings", height=13)
        for col, title, width in (("acc", "Acción", 80), ("tecla", "Tecla", 120), ("espera", "Espera (ms)", 85)):
            self.events_view.heading(col, text=title)
            self.events_view.column(col, width=width, anchor="w")
        self.events_view.pack(fill="both", expand=True, pady=6)
        self.events_view.bind("<Double-1>", self._on_double_click)

        tools = ttk.Frame(mid)
        tools.pack(fill="x")
        self.rec_button = ttk.Button(tools, text="● Grabar", command=self._toggle_record)
        self.rec_button.pack(side="left")
        ttk.Button(tools, text="Escribir texto…", command=self._from_text).pack(side="left", padx=4)
        ttk.Button(tools, text="Insertar tecla…", command=self._insert_key).pack(side="left")
        ttk.Button(tools, text="Insertar botón…", command=self._insert_mouse_button).pack(
            side="left", padx=4)
        tools2 = ttk.Frame(mid)
        tools2.pack(fill="x", pady=(3, 0))
        ttk.Button(tools2, text="Cambiar tecla", command=self._edit_key).pack(side="left")
        ttk.Button(tools2, text="Cambiar espera", command=self._edit_delay).pack(side="left", padx=4)
        ttk.Button(tools2, text="Borrar tecla", command=self._delete_event).pack(side="left")
        ttk.Button(tools2, text="Vaciar", command=self._clear_events).pack(side="left", padx=4)

        timing = ttk.Frame(mid)
        timing.pack(fill="x", pady=(4, 0))
        ttk.Label(timing, text="Retardos:").pack(side="left")
        ttk.Button(timing, text="+10 ms", command=lambda: self._bump_delay(10)).pack(
            side="left", padx=2)
        ttk.Button(timing, text="−10 ms", command=lambda: self._bump_delay(-10)).pack(
            side="left", padx=2)
        ttk.Button(timing, text="Mínimo", command=lambda: self._bump_delay(0)).pack(
            side="left", padx=2)
        ttk.Label(timing, foreground="#a0a0a0",
                  text="(a los seleccionados)").pack(side="left", padx=6)

        self.real_timing = tk.BooleanVar(value=False)
        ttk.Checkbutton(mid, text="Grabar tiempos reales", variable=self.real_timing).pack(
            anchor="w", pady=(6, 0))
        ttk.Label(mid, foreground="#a0a0a0", wraplength=440, justify="left", text=(
            "Doble clic en Tecla o Espera para corregir. Grabar, Escribir texto, "
            "Insertar tecla e Insertar botón insertan después del evento seleccionado.")).pack(
            anchor="w", pady=(6, 0))
        self.memory_label = ttk.Label(mid, text="")
        self.memory_label.pack(anchor="w", pady=(2, 0))
        self.rec_hint = ttk.Label(mid, text="", foreground="#ff8a80")
        self.rec_hint.pack(anchor="w", pady=(4, 0))
        self.rec_sink = tk.Frame(mid, width=1, height=1, bg=PANEL, takefocus=1)
        self.rec_sink.pack()
        self.rec_sink.bind("<KeyPress>", self._rec_key)
        self.rec_sink.bind("<KeyRelease>", self._rec_key)

        right = ttk.Frame(frame)
        right.grid(row=0, column=2, sticky="n", padx=(12, 0))
        self.assign_title = ttk.Label(right, text="Teclas G")
        self.assign_title.grid(row=0, column=0, columnspan=6, sticky="w", pady=(0, 6))
        self.g_boxes = {}
        for n in range(1, 13):
            r, c = (1, n - 1) if n <= 6 else (3, n - 7)
            ttk.Label(right, text=f"G{n}").grid(row=r, column=c, sticky="w", padx=2)
            box = ttk.Combobox(right, state="readonly", width=9)
            box.grid(row=r + 1, column=c, padx=2, pady=(0, 8))
            box.bind("<<ComboboxSelected>>", lambda e, n=n: self._set_assignment(n))
            self.g_boxes[n] = box
        ttk.Label(right, wraplength=470, justify="left",
                  text="«De fábrica» deja la G como viene. Las asignaciones son por perfil "
                       "(P1, P2, P3): si en el teclado usas otro perfil, pon la macro o "
                       "acción también allí. Abajo, las acciones del software: abren "
                       "programas, repiten una pulsación o escriben un texto solo si su "
                       "programa está corriendo, mientras el programa esté abierto.").grid(
            row=5, column=0, columnspan=6, sticky="w", pady=(4, 8))

        acciones_marco = ttk.LabelFrame(right, text="Acciones del software", padding=(8, 6))
        acciones_marco.grid(row=6, column=0, columnspan=6, sticky="ew", pady=(0, 8))
        self.accion_list = tk.Listbox(acciones_marco, height=4, width=40, bg="#232428", fg=FG,
                                      selectbackground="#c62828", exportselection=False,
                                      highlightthickness=0, borderwidth=0)
        self.accion_list.pack(fill="x")
        fila = ttk.Frame(acciones_marco)
        fila.pack(fill="x", pady=(4, 0))
        ttk.Button(fila, text="Programa…", command=lambda: self._dialogo_programa()).pack(side="left")
        ttk.Button(fila, text="Bucle…", command=lambda: self._dialogo_bucle()).pack(side="left", padx=4)
        ttk.Button(fila, text="Texto…", command=lambda: self._dialogo_texto()).pack(side="left")
        ttk.Button(fila, text="Editar", command=self._editar_accion).pack(side="left", padx=4)
        ttk.Button(fila, text="Quitar", command=self._quitar_accion).pack(side="left", padx=4)
        fila = ttk.Frame(acciones_marco)
        fila.pack(fill="x", pady=(4, 0))
        ttk.Label(fila, text="Disparador:").pack(side="left")
        self.base_lbl = ttk.Label(fila, text="", foreground="#e6e6e6")
        self.base_lbl.pack(side="left", padx=4)
        ttk.Button(fila, text="Cambiar…", command=self._dialogo_base).pack(side="left")
        ttk.Label(acciones_marco, foreground="#a0a0a0", wraplength=470, justify="left", text=(
            "Cada acción se pone en una tecla G eligiéndola arriba (o ya está en alguna): "
            "la tecla G manda la combinación rara del disparador y este programa, abierto, "
            "la detecta y actúa. Cambia las teclas del disparador si molestan a algo.")).pack(
            anchor="w", pady=(4, 0))

        ttk.Button(right, text="Guardar macros en el teclado", style="Accent.TButton",
                   command=self.save_macros).grid(row=7, column=0, columnspan=6, sticky="e")
        self._refresh_acciones()
        return frame

    def _current_macro(self):
        sel = self.macro_list.curselection()
        # si la lista quedó desactualizada respecto a self.macros (p. ej.
        # tras un error a mitad de camino), el índice puede apuntar fuera
        if sel and sel[0] < len(self.macros):
            return (sel[0], self.macros[sel[0]])
        return (None, None)

    def _refresh_macro_list(self, select=None):
        self.macro_list.delete(0, "end")
        for m in self.macros:
            self.macro_list.insert("end", m.name)
        if self.macros:
            idx = select if select is not None else 0
            self.macro_list.selection_set(min(idx, len(self.macros) - 1))
        self._show_macro()
        self._show_assignments()
        editor = getattr(self, "profile_editor", None)
        if editor is not None:
            editor.refresh_macros()

    def _show_macro(self):
        _, m = self._current_macro()
        self.events_view.delete(*self.events_view.get_children())
        usadas = self._macros_automaticas()
        usadas_total = self.macros + usadas
        used = len(mc.encode_blob(usadas_total))
        extra = (f" · la macro dura unos {sum(e.delay_ms for e in m.events) / 1000:.1f} s"
                 if m and m.events else "")
        self.memory_label.configure(
            text=f"Memoria de macros: {used} de {self.macro_limit} bytes "
                 f"({used * 100 // self.macro_limit}%){extra}",
            foreground="#ff8a80" if used > self.macro_limit else FG)
        if not m:
            self.name_var.set("")
            return
        self.name_var.set(m.name)
        self.repeat_var.set(m.repeat)
        etiquetas = self._labels_con_clics(m)
        for i, ev in enumerate(m.events):
            self.events_view.insert("", "end", iid=str(i),
                                    values=("Presiona" if ev.down else "Suelta",
                                            etiquetas[i], ev.delay_ms))

    def _labels_con_clics(self, m):
        """Etiquetas de los eventos, con los clics del mouse marcados.

        Un clic insertado ocupa 8 filas (la combinación especial que el
        gancho traduce): se muestran como «Clic Izquierdo (1/8)»… para que
        se vea qué es cada fila.
        """
        etiquetas = [ev.label() for ev in m.events]
        for pos, largo, boton in acciones.marcas_en_eventos(m.events):
            nombre = "Clic " + acciones.RATON[boton]
            for k in range(largo):
                etiquetas[pos + k] = f"{nombre} ({k + 1}/{largo})"
        return etiquetas

    def _new_macro(self):
        names = {m.name for m in self.macros}
        n = 1
        while f"Macro {n}" in names:
            n += 1
        self.macros.append(mc.Macro(f"Macro {n}"))
        self._macros_sucias = True
        self._refresh_macro_list(select=len(self.macros) - 1)

    def _delete_macro(self):
        i, m = self._current_macro()
        if m is None or not messagebox.askyesno("Borrar macro", f"¿Borrar «{m.name}»?"):
            return
        del self.macros[i]
        for prof in self.assign:
            for n, idx in prof.items():
                # las acciones del software guardan "accion:…", no un índice:
                # compararlas con un número reventaba (str > int)
                if not isinstance(idx, int):
                    continue
                if idx == i:
                    prof[n] = None
                elif idx > i:
                    prof[n] = idx - 1
        self._macros_sucias = True
        self._refresh_macro_list(select=max(i - 1, 0))

    def _rename_macro(self):
        i, m = self._current_macro()
        if m is not None and self.name_var.get().strip():
            m.name = self.name_var.get().strip()
            self._macros_sucias = True
            self.macro_list.delete(i)
            self.macro_list.insert(i, m.name)
            self.macro_list.selection_set(i)
            self._show_assignments()

    def _set_repeat(self):
        _, m = self._current_macro()
        if m is not None:
            m.repeat = max(1, min(int(self.repeat_var.get() or 1), 255))
            self._macros_sucias = True

    def _selected_rows(self):
        return sorted(int(x) for x in self.events_view.selection())

    def _insert_position(self, m):
        rows = self._selected_rows()
        return rows[-1] + 1 if rows else len(m.events)

    def _select_rows(self, rows):
        rows = [str(r) for r in rows]
        if rows:
            self.events_view.selection_set(rows)
            self.events_view.see(rows[-1])

    @staticmethod
    def _partner(events, i):
        """Índice del evento que cierra/abre la misma tecla (presiona ↔ suelta), o None."""
        ev = events[i]
        if ev.raw_kind != mc.TYPE_KEY:
            return None
        key = (ev.is_modifier, ev.code)
        rng = range(i + 1, len(events)) if ev.down else range(i - 1, -1, -1)
        for j in rng:
            other = events[j]
            if other.raw_kind == mc.TYPE_KEY and (other.is_modifier, other.code) == key:
                return j if other.down != ev.down else None
        return None

    def _on_double_click(self, event):
        row = self.events_view.identify_row(event.y)
        if not row:
            return
        self.events_view.selection_set(row)
        if self.events_view.identify_column(event.x) == "#3":
            self._edit_delay()
        else:
            self._edit_key()

    def _edit_delay(self):
        _, m = self._current_macro()
        rows = self._selected_rows()
        if m is None or not rows:
            return
        prompt = "Milisegundos de espera después del evento"
        prompt += " (se aplica a todos los seleccionados):" if len(rows) > 1 else ":"
        value = simpledialog.askinteger("Espera", prompt, initialvalue=m.events[rows[0]].delay_ms,
                                        minvalue=MIN_DELAY_MS, maxvalue=40950, parent=self)
        if value is not None:
            for r in rows:
                m.events[r].delay_ms = value // 10 * 10
            self._macros_sucias = True
            self._show_macro()
            self._select_rows(rows)

    def _bump_delay(self, delta):
        """±10 ms o el mínimo en los retardos de los eventos seleccionados."""
        _, m = self._current_macro()
        rows = self._selected_rows()
        if m is None or not rows:
            return
        for r in rows:
            new = MIN_DELAY_MS if delta == 0 else m.events[r].delay_ms + delta
            m.events[r].delay_ms = max(MIN_DELAY_MS, min(new, 40950)) // 10 * 10
        self._macros_sucias = True
        self._show_macro()
        self._select_rows(rows)

    def _insert_key(self):
        """Inserta la tecla que elijas (presiona + suelta) tras el evento marcado."""
        _, m = self._current_macro()
        if m is None:
            self._new_macro()
            _, m = self._current_macro()
            if m is None:
                return
        new = self._ask_key()
        if new is None:
            return
        is_mod, code = new
        pos = self._insert_position(m)
        m.events[pos:pos] = [mc.Event(is_mod, code, True, 20),
                             mc.Event(is_mod, code, False, 20)]
        self._macros_sucias = True
        self._show_macro()
        self._select_rows([pos, pos + 1])

    def _insert_mouse_button(self):
        """Diálogo para insertar el clic de un botón del mouse en la macro.

        El teclado no tiene botones que apretar: el clic entra como una
        combinación especial (Ctrl der. + Shift der. + AltGr + 1–5) que
        este programa, abierto, ve llegar por el gancho y traduce en el
        clic de verdad.
        """
        _, m = self._current_macro()
        if m is None:
            self._new_macro()
            _, m = self._current_macro()
            if m is None:
                return
        win = tk.Toplevel(self)
        win.title("Insertar botón del mouse")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)
        ttk.Label(win, text="Qué botón del mouse se aprieta en la macro:",
                  padding=(16, 10)).pack(anchor="w")

        def elegir(boton):
            _, m = self._current_macro()
            if m is None:
                win.destroy()
                return
            pos = self._insert_position(m)
            marca = acciones.eventos_marca(boton)
            m.events[pos:pos] = marca
            self._macros_sucias = True
            win.destroy()
            self._show_macro()
            self._select_rows(range(pos, pos + len(marca)))
            self.status.set(f"Insertado el clic {acciones.RATON[boton].lower()}: este "
                            "programa, abierto, lo aprieta al llegar a ese punto.")

        rejilla = ttk.Frame(win)
        rejilla.pack(padx=16)
        for i, (clave, texto) in enumerate(acciones.RATON.items()):
            r, c = divmod(i, 3)
            ttk.Button(rejilla, text=texto, width=12,
                       command=lambda b=clave: elegir(b)).grid(
                row=r, column=c, padx=3, pady=3)

        # zona para detectar el botón apretándolo (X1/X2 solo en Windows:
        # en Linux esos números son la rueda)
        zona = tk.Label(win, text="…o aprieta AQUÍ el botón del mouse que quieras",
                        bg="#232428", fg=FG, padx=14, pady=10, cursor="dotbox")
        zona.pack(padx=16, pady=(8, 0), fill="x")
        zona.bind("<Button-1>", lambda e: elegir("izq"))
        zona.bind("<Button-2>", lambda e: elegir("medio"))
        zona.bind("<Button-3>", lambda e: elegir("der"))
        if sys.platform == "win32":
            zona.bind("<Button-4>", lambda e: elegir("x1"))
            zona.bind("<Button-5>", lambda e: elegir("x2"))

        ttk.Label(win, foreground="#a0a0a0", wraplength=330, justify="left", text=(
            "El clic se guarda como una combinación especial (Ctrl der. + Shift der. "
            "+ AltGr + 1–5). Este programa, abierto, la detecta y hace el clic de "
            "verdad; cerrado, la G solo manda esa combinación. Borrar una de sus "
            "filas borra el clic entero.")).pack(padx=16, pady=8)
        ttk.Button(win, text="Cancelar", takefocus=0, command=win.destroy).pack(
            pady=(0, 14))
        win.grab_set()
        win.focus_set()

    def _edit_key(self):
        _, m = self._current_macro()
        rows = self._selected_rows()
        if m is None or len(rows) != 1:
            if rows:
                messagebox.showinfo("Cambiar tecla", "Selecciona un solo evento.")
            return
        i = rows[0]
        if m.events[i].raw_kind != mc.TYPE_KEY:
            return
        new = self._ask_key()
        if new is None:
            return
        # se cambian juntos el «presiona» y su «suelta» para no dejar teclas pegadas
        for j in (i, self._partner(m.events, i)):
            if j is not None:
                m.events[j].is_modifier, m.events[j].code = new
        self._macros_sucias = True
        self._show_macro()
        self._select_rows([i])

    def _ask_key(self):
        win = tk.Toplevel(self)
        win.title("Cambiar tecla")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)
        ttk.Label(win, text="Presiona la tecla nueva…", padding=(30, 20)).pack()
        ttk.Button(win, text="Cancelar", takefocus=0, command=win.destroy).pack(pady=(0, 14))
        result = []

        def aceptar(keysym, keycode):
            if result or not win.winfo_exists():
                return
            mapped = mc.tk_key_to_event(keysym, keycode)
            if mapped:
                result.append(mapped)
                caza.cerrar()
                win.destroy()

        caza = captura.CazaTeclas(
            aceptar, lambda ms, fn: self.after(ms, fn), self.after_cancel)

        def on_key(e):
            caza.tecla(e.keysym, e.keycode)
            return "break"

        win.bind("<KeyPress>", on_key)
        win.grab_set()
        win.focus_force()
        self.wait_window(win)
        return result[0] if result else None

    def _delete_event(self):
        _, m = self._current_macro()
        rows = set(self._selected_rows())
        if m is None or not rows:
            return
        # borrar una fila de un clic del mouse borra el clic entero
        for pos, largo, _boton in acciones.marcas_en_eventos(m.events):
            if any(pos <= r < pos + largo for r in rows):
                rows.update(range(pos, pos + largo))
        for r in list(rows):  # borrar también su par para no dejar una tecla presionada
            partner = self._partner(m.events, r)
            if partner is not None:
                rows.add(partner)
        for r in sorted(rows, reverse=True):
            del m.events[r]
        self._macros_sucias = True
        self._show_macro()
        if m.events:
            self._select_rows([min(min(rows), len(m.events) - 1)])

    def _clear_events(self):
        _, m = self._current_macro()
        if m is not None:
            m.events.clear()
            self._macros_sucias = True
            self._show_macro()

    def _from_text(self):
        _, m = self._current_macro()
        if m is None:
            self._new_macro()
            _, m = self._current_macro()
        text = simpledialog.askstring("Escribir texto", "Texto que debe escribir la macro "
                                      "(usa \\n para Enter):", parent=self)
        if not text:
            return
        events, missing = mc.text_to_events(text.replace("\\n", "\n"))
        pos = self._insert_position(m)
        m.events[pos:pos] = events
        self._macros_sucias = True
        self._show_macro()
        self._select_rows(range(pos, pos + len(events)))
        if missing:
            messagebox.showwarning("Caracteres omitidos",
                                   "No encontré cómo escribir: " + " ".join(sorted(set(missing))))

    def _toggle_record(self):
        _, m = self._current_macro()
        if not self.recording and m is None:
            self._new_macro()
        self.recording = not self.recording
        self._pressed.clear()
        self._last_event_time = None
        if self.recording:
            _, m = self._current_macro()
            self._insert_at = self._insert_position(m)
            where = "al final" if self._insert_at == len(m.events) else f"después del evento {self._insert_at}"
            self.rec_button.configure(text="■ Detener")
            self.rec_hint.configure(text=f"Grabando ({where}): presiona las teclas "
                                         "(la tecla Windows abre el menú Inicio).")
            self.rec_sink.focus_set()
        else:
            self.rec_button.configure(text="● Grabar")
            self.rec_hint.configure(text="")
            self.focus_set()

    def _rec_key(self, event):
        if not self.recording:
            return "break"
        _, m = self._current_macro()
        if m is None:
            return "break"
        if event.type == tk.EventType.KeyPress and event.keysym in captura.ALTGR:
            # Windows manda el AltGr con un Ctrl izq. de mentira detrás:
            # no queda en la grabación
            self._quitar_ctrl_sintetico(m)
        mapped = mc.tk_key_to_event(event.keysym, event.keycode)
        if mapped is None:
            return "break"
        is_mod, code = mapped
        down = event.type == tk.EventType.KeyPress
        key = (is_mod, code)
        if down and key in self._pressed:      # repetición automática al mantener
            return "break"
        if not down and key not in self._pressed:
            return "break"
        (self._pressed.add if down else self._pressed.discard)(key)
        now = time.monotonic()
        if self._insert_at > 0 and self._last_event_time is not None:
            m.events[self._insert_at - 1].delay_ms = (max(MIN_DELAY_MS, min(int((now - self._last_event_time) * 1000), 40950) // 10 * 10)
                                     if self.real_timing.get() else 20)
        self._last_event_time = now
        m.events.insert(self._insert_at, mc.Event(is_mod, code, down, 20))
        self._insert_at += 1
        self._macros_sucias = True
        self._show_macro()
        self._select_rows([self._insert_at - 1])
        return "break"

    def _quitar_ctrl_sintetico(self, m):
        """Borra el Ctrl izq. de mentira que Windows mete junto al AltGr.

        Llega justo antes del AltGr (en la grabación quedó como último
        evento): el AltGr ya lo trae todo, así que el Ctrl sobra.
        """
        if self._insert_at > 0:
            ultimo = m.events[self._insert_at - 1]
            if (ultimo.raw_kind == mc.TYPE_KEY and ultimo.is_modifier
                    and ultimo.code == mc.MOD_LCTRL and ultimo.down):
                del m.events[self._insert_at - 1]
                self._insert_at -= 1
                self._pressed.discard((True, mc.MOD_LCTRL))

    # --- teclas G y asignaciones -------------------------------------------

    def _macros_automaticas(self) -> list[mc.Macro]:
        """Las macros de disparo de las acciones usadas en alguna tecla G."""
        usadas = self.acciones.usadas()
        return [self.acciones.macro_de(a) for a in self.acciones.items
                if a["id"] in usadas]

    def _valores_g(self) -> list[str]:
        valores = [FACTORY] + [f"{i + 1}. {m.name}" for i, m in enumerate(self.macros)]
        for a in self.acciones.items:
            valores.append(acciones.nombre_macro(a))
        valores += [NUEVO_PROGRAMA, NUEVO_BUCLE, NUEVO_TEXTO]
        return valores

    def _mostrar_valor_g(self, valor, valores):
        """El texto que muestra el combobox de una tecla G para ese valor."""
        if valor is None:
            return FACTORY
        if isinstance(valor, int):
            return valores[valor + 1] if valor + 1 < 1 + len(self.macros) else FACTORY
        if isinstance(valor, str) and valor.startswith("accion:"):
            accion = self.acciones.por_id(valor[7:])
            return acciones.nombre_macro(accion) if accion else FACTORY
        return FACTORY

    def _show_assignments(self):
        p = self.profile.get()
        self.assign_title.configure(text=f"Teclas G del perfil P{p + 1}")
        valores = self._valores_g()
        for n, box in self.g_boxes.items():
            box.configure(values=valores)
            box.set(self._mostrar_valor_g(self.assign[p][n], valores))

    def _set_assignment(self, n):
        value = self.g_boxes[n].get()
        p = self.profile.get()
        if value == NUEVO_PROGRAMA:
            self._dialogo_programa(asignar_a=(p, n))
            self._show_assignments()
            return
        if value == NUEVO_BUCLE:
            self._dialogo_bucle(asignar_a=(p, n))
            self._show_assignments()
            return
        if value == NUEVO_TEXTO:
            self._dialogo_texto(asignar_a=(p, n))
            self._show_assignments()
            return
        accion = next((a for a in self.acciones.items
                       if acciones.nombre_macro(a) == value), None)
        if accion is not None:
            self.acciones.asignar(p, n, accion)
            self.acciones.save()
            self.assign[p][n] = "accion:" + accion["id"]
        else:
            self.acciones.asignar(p, n, None)
            self.acciones.save()
            self.assign[p][n] = None if value == FACTORY else int(value.split(".")[0]) - 1
        self._macros_sucias = True
        self._show_macro()
        self.status.set("Asignación cambiada: falta «Guardar macros en el teclado».")

    def _entradas_g(self, p: int, g_del_perfil: dict | None = None,
                    tocar_fabrica: bool = True) -> dict[int, bytes]:
        """Las entradas del mapa de teclas para las G del perfil p.

        Las acciones del software mandan sobre lo que diga el perfil: si una
        tecla G tiene una acción en este perfil, va su macro de disparo.

        Con ``tocar_fabrica`` en False NO se escribe la entrada de fábrica
        de las G sin asignación: se usan para aplicar un perfil guardado,
        que así no pisa las macros que el usuario tenga puestas fuera del
        perfil (antes las volvía de fábrica en cada arranque del juego).
        """
        usadas = self.acciones.usadas()
        auto_indices = {a["id"]: len(self.macros) + i
                        for i, a in enumerate(self.acciones.items) if a["id"] in usadas}
        entries = {}
        g_del_perfil = g_del_perfil or {}
        for n, idx in layout.G_KEY_INDEX.items():
            accion = self.acciones.asignada(p, n)
            if accion is not None and accion["id"] in auto_indices:
                entries[idx] = layout.g_macro_entry(auto_indices[accion["id"]])
                continue
            # las claves llegan como número (self.assign) o como texto (los
            # "g" de los perfiles guardados): buscar de las dos formas
            want = g_del_perfil.get(n, g_del_perfil.get(str(n)))
            if not isinstance(want, int) or not 0 <= want <= 255:
                want = None
            if want is not None:
                entries[idx] = layout.g_macro_entry(want)
            elif tocar_fabrica:
                entries[idx] = layout.g_default_entry(n)
        return entries

    def _escribir_macros(self, kb):
        """Escribe en el teclado las macros normales + las de disparo.

        Si las macros del teclado nunca se pudieron leer (p. ej. se conectó
        después de abrir el programa), no se escribe nada: hacerlo
        reemplazaría TODAS las macros guardadas por las de aquí y dejaría
        las teclas G de fábrica. Primero hay que «Leer del teclado».
        """
        if not self._macros_leidas:
            raise ValueError("No he leído las macros del teclado (quizá se conectó "
                             "después de abrir el programa): pulsa «Leer del "
                             "teclado» primero, para no borrar las que ya tiene.")
        limit = kb.read_macro_limit()
        todas = self.macros + self._macros_automaticas()
        blob = mc.encode_blob(todas)
        if len(blob) > limit:
            short = mc.encode_blob(todas, names=False)
            if len(short) > limit or not messagebox.askyesno(
                    "Falta espacio",
                    f"Las macros ocupan {len(blob)} de {limit} bytes. Sin guardar sus nombres "
                    f"ocupan {len(short)} y sí caben (al volver a leerlas se llamarán «Macro 1», "
                    "«Macro 2»…). ¿Guardarlas sin nombres?"):
                raise ValueError(f"Las macros ocupan {len(blob)} bytes y el teclado admite {limit}. "
                                 "Acorta o borra alguna.")
            blob = short
        kb.write_macros_blob(blob)
        return f"{len(blob)} de {limit} bytes usados"

    def save_macros(self):
        if self.recording:
            self._toggle_record()
        empty = [m.name for m in self.macros if not m.events]
        if empty:
            messagebox.showerror("Macros vacías", "Estas macros no tienen eventos: " + ", ".join(empty))
            return

        def write(kb):
            uso.append(self._escribir_macros(kb))
            for p in range(device.PROFILES):
                kb.write_keymap_entries(p, self._entradas_g(p, self.assign[p]))

        uso = []
        if self.with_keyboard(write):
            self._macros_sucias = False
            self._show_macro()
            self.status.set(f"Macros guardadas en el teclado ({uso[0]}).")

    # --- acciones del software: programas y bucles -------------------------

    def _refresh_acciones(self):
        self.accion_list.delete(0, "end")
        for a in self.acciones.items:
            if a["tipo"] == "programa":
                detalle = a["ruta"]
            elif a["tipo"] == "texto":
                detalle = (f"{len(a['texto'])} caracteres si {a['programa']} "
                           "está corriendo")
            else:
                que = (mc.HID_NAMES.get(a["tecla"]["hid"], "?") if a["tecla"]
                       else "mouse " + acciones.RATON.get(a["mouse"], "?"))
                detalle = f"{que} cada {a['intervalo']} ms"
            self.accion_list.insert("end", f"{acciones.nombre_macro(a)} · {detalle}")
        self.base_lbl.configure(text=acciones.describe_teclas(self.acciones.base)
                                if self.acciones.base else "—")
        self._gancho.set_combos(self.acciones.combos())
        self._show_assignments()

    def _accion_elegida(self):
        sel = self.accion_list.curselection()
        if not sel:
            return None
        return self.acciones.items[sel[0]]

    def _editar_accion(self):
        accion = self._accion_elegida()
        if accion is None:
            return
        if accion["tipo"] == "programa":
            self._dialogo_programa(accion=accion)
        elif accion["tipo"] == "texto":
            self._dialogo_texto(accion=accion)
        else:
            self._dialogo_bucle(accion=accion)

    def _quitar_accion(self):
        accion = self._accion_elegida()
        if accion is None:
            return
        if not messagebox.askyesno("Quitar acción",
                                   f"¿Quitar «{acciones.nombre_macro(accion)}»? "
                                   "Sus teclas G quedan de fábrica al guardar."):
            return
        self.acciones.items = [a for a in self.acciones.items if a["id"] != accion["id"]]
        for perfil in self.acciones.asignaciones.values():
            for n, iden in list(perfil.items()):
                if iden == accion["id"]:
                    del perfil[n]
        self.acciones.asignaciones = {p: t for p, t in self.acciones.asignaciones.items() if t}
        self.acciones.save()
        for p in range(device.PROFILES):
            for n in range(1, 13):
                if self.assign[p][n] == "accion:" + accion["id"]:
                    self.assign[p][n] = None
        self._macros_sucias = True
        self._refresh_acciones()
        self.status.set(f"Acción «{accion['nombre']}» quitada. Guarda las macros para "
                        "que sus teclas G vuelvan a su valor de fábrica.")

    # -- captura de teclas ---------------------------------------------------

    def _capturar_teclas(self, parent, titulo="Presiona las teclas…", maximo=4):
        """Diálogo para capturar una a una las teclas identificadoras.

        El AltGr llega con un Ctrl izq. de mentira detrás (así lo manda
        Windows): se espera un momento para contarlo como AltGr solo.
        """
        win = tk.Toplevel(parent)
        win.title(titulo)
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(parent.winfo_toplevel())
        ttk.Label(win, text="Presiona las teclas, una a una. Esc termina.", padding=(16, 10)).pack()
        lista = tk.Listbox(win, height=4, width=30, bg="#232428", fg=FG,
                           selectbackground="#c62828", highlightthickness=0, borderwidth=0)
        lista.pack(padx=16)
        capturadas = []
        cancelado = [False]

        def aceptar(keysym, keycode):
            if not win.winfo_exists():
                return
            tecla = acciones.tecla_de_tk(keysym, keycode)
            if tecla is None:
                return
            if not any(x["mod"] == tecla["mod"] and x["hid"] == tecla["hid"]
                       for x in capturadas):
                capturadas.append(tecla)
                lista.insert("end", tecla["nombre"])
                if len(capturadas) >= maximo:
                    caza.cerrar()
                    win.destroy()

        caza = captura.CazaTeclas(
            aceptar, lambda ms, fn: self.after(ms, fn), self.after_cancel)

        def on_key(e):
            if e.keysym == "Escape":
                cancelado[0] = True
                caza.cerrar()
                win.destroy()
                return "break"
            caza.tecla(e.keysym, e.keycode)
            return "break"

        win.bind("<KeyPress>", on_key)
        fila = ttk.Frame(win)
        fila.pack(pady=10)

        def salir(cancela=False):
            caza.cerrar()
            if cancela:
                cancelado[0] = True
            win.destroy()

        ttk.Button(fila, text="Listo", command=salir).pack(side="left")
        ttk.Button(fila, text="Cancelar", command=lambda: salir(True)).pack(side="left", padx=6)
        win.protocol("WM_DELETE_WINDOW", lambda: salir(True))
        win.grab_set()
        win.focus_force()
        self.wait_window(win)
        return None if cancelado[0] or not capturadas else capturadas

    def _dialogo_programa(self, accion=None, asignar_a=None):
        """Crear o editar una acción que abre un programa."""
        nuevo = accion is None
        win = tk.Toplevel(self)
        win.title("Programa nuevo" if nuevo else "Editar programa")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)

        cuerpo = ttk.Frame(win, padding=(14, 10))
        cuerpo.pack(fill="both", expand=True)
        ttk.Label(cuerpo, text="Nombre").grid(row=0, column=0, sticky="w")
        nombre_var = tk.StringVar(value=accion["nombre"] if accion else "")
        ttk.Entry(cuerpo, textvariable=nombre_var, width=34).grid(row=0, column=1, sticky="w", padx=6)

        ttk.Label(cuerpo, text="Programa").grid(row=1, column=0, sticky="w")
        ruta_var = tk.StringVar(value=accion["ruta"] if accion else "")
        entrada = ttk.Entry(cuerpo, textvariable=ruta_var, width=34)
        entrada.grid(row=1, column=1, sticky="w", padx=6)

        def examinar():
            ruta = filedialog.askopenfilename(parent=win, title="Programa que abrir",
                                              filetypes=[("Programas", "*.exe *.lnk *.bat *.url"),
                                                         ("Todo", "*.*")])
            if ruta:
                ruta_var.set(ruta)
                if not nombre_var.get().strip():
                    nombre_var.set(Path(ruta).stem)
        ttk.Button(cuerpo, text="Examinar…", command=examinar).grid(row=1, column=2, padx=4)

        ttk.Label(cuerpo, text="Tecla(s) que lo\nidentifican").grid(row=2, column=0, sticky="nw")
        teclas = [dict(t) for t in accion["teclas"]] if accion else []

        lista = tk.Listbox(cuerpo, height=3, width=22, bg="#232428", fg=FG,
                           selectbackground="#c62828", highlightthickness=0, borderwidth=0)
        lista.grid(row=2, column=1, sticky="w", padx=6)

        # combo va ANTES de refresca(): refresca lo toca al pintarse
        combo = ttk.Label(cuerpo, text="", foreground="#e6e6e6")
        combo.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))

        def refresca():
            lista.delete(0, "end")
            for t in teclas:
                lista.insert("end", t["nombre"])
            combo.configure(text="Disparo: " + acciones.describe_teclas(
                self.acciones.base + teclas))
        refresca()

        def capturar():
            nuevas = self._capturar_teclas(win, "Teclas identificadoras…")
            if nuevas:
                teclas[:] = nuevas
                refresca()
        ttk.Button(cuerpo, text="Pulsar…", command=capturar).grid(row=2, column=2, sticky="w")

        def quitar():
            sel = lista.curselection()
            if sel:
                del teclas[sel[0]]
                refresca()
        ttk.Button(cuerpo, text="Quitar", command=quitar).grid(row=3, column=1, sticky="w", padx=6)

        error = ttk.Label(cuerpo, text="", foreground="#ff8a80")
        error.grid(row=5, column=0, columnspan=3, sticky="w")

        def aceptar():
            item = self.acciones.sanitize({
                "id": accion["id"] if accion else None,
                "tipo": "programa", "nombre": nombre_var.get().strip(),
                "ruta": ruta_var.get().strip(), "teclas": teclas})
            if item is None:
                error.configure(text="Falta el nombre, el programa o la tecla identificadora.")
                return
            choca = self.acciones.en_uso(teclas, excepto=accion["id"] if accion else None)
            if choca is not None:
                error.configure(text=f"Esa combinación ya la usa «{choca['nombre']}»: "
                                      "elige otras teclas.")
                return
            if nuevo:
                self.acciones.items.append(item)
            else:
                self.acciones.items = [item if a["id"] == accion["id"] else a
                                       for a in self.acciones.items]
            if asignar_a is not None:
                self.acciones.asignar(asignar_a[0], asignar_a[1], item)
                self.assign[asignar_a[0]][asignar_a[1]] = "accion:" + item["id"]
            self.acciones.save()
            self._macros_sucias = True
            self._refresh_acciones()
            donde = f" y puesta en G{asignar_a[1]} (P{asignar_a[0] + 1})" if asignar_a else ""
            self.status.set(f"Acción «{item['nombre']}» guardada{donde}. Guarda las macros "
                            "para que la tecla G la dispare.")
            win.destroy()

        fila = ttk.Frame(win)
        fila.pack(pady=(4, 12))
        ttk.Button(fila, text="Aceptar", style="Accent.TButton", command=aceptar).pack(side="left")
        ttk.Button(fila, text="Cancelar", command=win.destroy).pack(side="left", padx=6)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()

    def _dialogo_bucle(self, accion=None, asignar_a=None):
        """Crear o editar una acción que repite una pulsación hasta volver
        a pulsar la tecla G."""
        nuevo = accion is None
        win = tk.Toplevel(self)
        win.title("Bucle nuevo" if nuevo else "Editar bucle")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)

        cuerpo = ttk.Frame(win, padding=(14, 10))
        cuerpo.pack(fill="both", expand=True)
        ttk.Label(cuerpo, text="Nombre").grid(row=0, column=0, sticky="w")
        nombre_var = tk.StringVar(value=accion["nombre"] if accion else "")
        ttk.Entry(cuerpo, textvariable=nombre_var, width=32).grid(row=0, column=1, columnspan=3,
                                                                  sticky="w", padx=6)

        ttk.Label(cuerpo, text="Al activarse, repetir").grid(row=1, column=0, sticky="w", pady=(8, 0))
        tecla = dict(accion["tecla"]) if accion and accion.get("tecla") else None
        tecla_lbl = ttk.Label(cuerpo, text="—", foreground="#e6e6e6")

        def refresca_tecla():
            tecla_lbl.configure(text=tecla["nombre"] if tecla else "—")
        refresca_tecla()

        def capturar():
            nonlocal tecla
            nuevas = self._capturar_teclas(win, "La tecla que repite el bucle…", maximo=1)
            if nuevas:
                tecla = nuevas[0]
                mouse_var.set("")
                refresca_tecla()
                refresca_combo()
        ttk.Button(cuerpo, text="Pulsar una tecla…", command=capturar).grid(
            row=1, column=1, sticky="w", padx=6)
        tecla_lbl.grid(row=1, column=2, sticky="w")

        mouse_var = tk.StringVar(value=(accion.get("mouse") if accion else "") or "")

        # limpiar_tecla va ANTES de los radiobotones: su comando se mira al
        # crearlos (reventaba al abrir «Bucle…»)
        def limpiar_tecla():
            nonlocal tecla
            tecla = None
            refresca_tecla()
            refresca_combo()

        fila = ttk.Frame(cuerpo)
        fila.grid(row=2, column=0, columnspan=3, sticky="w", pady=(2, 0))
        ttk.Label(fila, text="o botón del mouse:").pack(side="left")
        for clave, texto in acciones.RATON.items():
            ttk.Radiobutton(fila, value=clave, variable=mouse_var, text=texto,
                            command=limpiar_tecla).pack(side="left", padx=3)

        ttk.Label(cuerpo, text="cada").grid(row=3, column=0, sticky="w", pady=(6, 0))
        intervalo = tk.IntVar(value=accion["intervalo"] if accion else 60)
        ttk.Spinbox(cuerpo, from_=acciones.MIN_INTERVALO, to=acciones.MAX_INTERVALO,
                    width=6, textvariable=intervalo).grid(row=3, column=1, sticky="w", padx=6)
        ttk.Label(cuerpo, text="ms, hasta volver a pulsar la tecla G").grid(
            row=3, column=1, sticky="w", padx=(70, 0))

        ttk.Label(cuerpo, text="Tecla(s) que lo\nidentifican").grid(row=4, column=0, sticky="nw",
                                                                    pady=(8, 0))
        teclas = [dict(t) for t in accion["teclas"]] if accion else []
        lista = tk.Listbox(cuerpo, height=3, width=22, bg="#232428", fg=FG,
                           selectbackground="#c62828", highlightthickness=0, borderwidth=0)
        lista.grid(row=4, column=1, sticky="w", padx=6)

        combo = ttk.Label(cuerpo, text="", foreground="#e6e6e6")

        def refresca_combo():
            combo.configure(text="Disparo: " + acciones.describe_teclas(
                self.acciones.base + teclas))
        refresca_combo()

        def refresca_lista():
            lista.delete(0, "end")
            for t in teclas:
                lista.insert("end", t["nombre"])
            refresca_combo()

        def capturar_id():
            nuevas = self._capturar_teclas(win, "Teclas identificadoras…")
            if nuevas:
                teclas[:] = nuevas
                refresca_lista()
        ttk.Button(cuerpo, text="Pulsar…", command=capturar_id).grid(row=4, column=2, sticky="w")
        ttk.Button(cuerpo, text="Quitar", command=lambda: (del_tecla(),)).grid(row=5, column=1,
                                                                               sticky="w", padx=6)

        def del_tecla():
            sel = lista.curselection()
            if sel:
                del teclas[sel[0]]
                refresca_lista()

        combo.grid(row=6, column=0, columnspan=3, sticky="w", pady=(6, 0))
        error = ttk.Label(cuerpo, text="", foreground="#ff8a80")
        error.grid(row=7, column=0, columnspan=3, sticky="w")

        def aceptar():
            item = self.acciones.sanitize({
                "id": accion["id"] if accion else None,
                "tipo": "bucle", "nombre": nombre_var.get().strip(),
                "tecla": tecla, "mouse": mouse_var.get() or None,
                "intervalo": intervalo.get(), "teclas": teclas})
            if item is None:
                error.configure(text="Falta el nombre, la tecla o botón que repite, "
                                     "o la tecla identificadora.")
                return
            choca = self.acciones.en_uso(teclas, excepto=accion["id"] if accion else None)
            if choca is not None:
                error.configure(text=f"Esa combinación ya la usa «{choca['nombre']}»: "
                                      "elige otras teclas.")
                return
            if nuevo:
                self.acciones.items.append(item)
            else:
                self.acciones.items = [item if a["id"] == accion["id"] else a
                                       for a in self.acciones.items]
            if asignar_a is not None:
                self.acciones.asignar(asignar_a[0], asignar_a[1], item)
                self.assign[asignar_a[0]][asignar_a[1]] = "accion:" + item["id"]
            self.acciones.save()
            self._macros_sucias = True
            self._refresh_acciones()
            self.status.set(f"Bucle «{item['nombre']}» guardado. Guarda las macros para "
                            "que la tecla G lo active y lo detenga.")
            win.destroy()

        fila = ttk.Frame(win)
        fila.pack(pady=(4, 12))
        ttk.Button(fila, text="Aceptar", style="Accent.TButton", command=aceptar).pack(side="left")
        ttk.Button(fila, text="Cancelar", command=win.destroy).pack(side="left", padx=6)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()

    def _dialogo_texto(self, accion=None, asignar_a=None):
        """Crear o editar una acción que escribe un texto —p. ej. una
        contraseña— solo cuando su programa está corriendo."""
        nuevo = accion is None
        win = tk.Toplevel(self)
        win.title("Texto nuevo" if nuevo else "Editar texto")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)

        cuerpo = ttk.Frame(win, padding=(14, 10))
        cuerpo.pack(fill="both", expand=True)
        ttk.Label(cuerpo, text="Nombre").grid(row=0, column=0, sticky="w")
        nombre_var = tk.StringVar(value=accion["nombre"] if accion else "")
        ttk.Entry(cuerpo, textvariable=nombre_var, width=34).grid(row=0, column=1,
                                                                  sticky="w", padx=6)

        ttk.Label(cuerpo, text="Programa que debe\nestar corriendo").grid(
            row=1, column=0, sticky="nw", pady=(8, 0))
        programa_var = tk.StringVar(value=accion["programa"] if accion else "")
        ttk.Entry(cuerpo, textvariable=programa_var, width=20).grid(
            row=1, column=1, sticky="w", padx=6, pady=(8, 0))

        def poner_programa(exe):
            if exe:
                programa_var.set(exe)
                if not nombre_var.get().strip():
                    nombre_var.set(Path(exe).stem)

        def de_los_corriendo():
            poner_programa(self._pick_exe(
                titulo="Programa que debe estar corriendo",
                etiqueta="Programa (.exe) que debe estar corriendo:"))

        def examinar():
            ruta = filedialog.askopenfilename(
                parent=win, title="Programa que debe estar corriendo",
                filetypes=[("Programas", "*.exe"), ("Todo", "*.*")])
            if ruta:
                poner_programa(Path(ruta).name.lower())

        fila_prog = ttk.Frame(cuerpo)
        fila_prog.grid(row=1, column=2, sticky="w", pady=(8, 0))
        ttk.Button(fila_prog, text="En ejecución…", command=de_los_corriendo).pack(side="left")
        ttk.Button(fila_prog, text="Examinar…", command=examinar).pack(side="left", padx=4)

        ttk.Label(cuerpo, text="Texto que escribe\n(queda oculto)").grid(
            row=2, column=0, sticky="nw", pady=(8, 0))
        # los saltos de línea se muestran como \n (el campo es de una línea)
        texto_var = tk.StringVar(
            value=acciones.mostrar_escapes(accion["texto"]) if accion else "")
        texto_entry = ttk.Entry(cuerpo, textvariable=texto_var, width=34, show="•")
        texto_entry.grid(row=2, column=1, sticky="w", padx=6, pady=(8, 0))
        mostrar = tk.BooleanVar(value=False)

        def alternar_mostrar():
            texto_entry.configure(show="" if mostrar.get() else "•")
        ttk.Checkbutton(cuerpo, text="Mostrar", variable=mostrar,
                        command=alternar_mostrar).grid(row=2, column=2, sticky="w",
                                                       pady=(8, 0))

        ttk.Label(cuerpo, text="Tecla(s) que lo\nidentifican").grid(row=3, column=0,
                                                                    sticky="nw", pady=(8, 0))
        teclas = [dict(t) for t in accion["teclas"]] if accion else []
        lista = tk.Listbox(cuerpo, height=3, width=22, bg="#232428", fg=FG,
                           selectbackground="#c62828", highlightthickness=0, borderwidth=0)
        lista.grid(row=3, column=1, sticky="w", padx=6, pady=(8, 0))

        combo = ttk.Label(cuerpo, text="", foreground="#e6e6e6")

        def refresca():
            lista.delete(0, "end")
            for t in teclas:
                lista.insert("end", t["nombre"])
            combo.configure(text="Disparo: " + acciones.describe_teclas(
                self.acciones.base + teclas))
        refresca()

        def capturar():
            nuevas = self._capturar_teclas(win, "Teclas identificadoras…")
            if nuevas:
                teclas[:] = nuevas
                refresca()
        ttk.Button(cuerpo, text="Pulsar…", command=capturar).grid(row=3, column=2,
                                                                   sticky="w", pady=(8, 0))

        def quitar():
            sel = lista.curselection()
            if sel:
                del teclas[sel[0]]
                refresca()
        ttk.Button(cuerpo, text="Quitar", command=quitar).grid(row=4, column=1,
                                                                sticky="w", padx=6)

        combo.grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(cuerpo, foreground="#a0a0a0", wraplength=420, justify="left", text=(
            "En el texto puedes escribir \\n para un Enter y \\t para un Tab "
            "(por ejemplo usuario, Tab y contraseña en el mismo texto). Al "
            "pulsar la tecla G: si el "
            "programa está corriendo, el texto se escribe de golpe en la "
            "ventana que esté al frente (sin la demora de una macro y sin "
            "pasar por el portapapeles); si no está corriendo, no escribe nada.")).grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))

        error = ttk.Label(cuerpo, text="", foreground="#ff8a80")
        error.grid(row=7, column=0, columnspan=3, sticky="w")

        def aceptar():
            item = self.acciones.sanitize({
                "id": accion["id"] if accion else None,
                "tipo": "texto", "nombre": nombre_var.get().strip(),
                "programa": programa_var.get(),
                "texto": acciones.convertir_escapes(texto_var.get()),
                "teclas": teclas})
            if item is None:
                error.configure(text="Falta el nombre, el programa, el texto o la tecla "
                                     "identificadora.")
                return
            choca = self.acciones.en_uso(teclas, excepto=accion["id"] if accion else None)
            if choca is not None:
                error.configure(text=f"Esa combinación ya la usa «{choca['nombre']}»: "
                                      "elige otras teclas.")
                return
            if nuevo:
                self.acciones.items.append(item)
            else:
                self.acciones.items = [item if a["id"] == accion["id"] else a
                                       for a in self.acciones.items]
            if asignar_a is not None:
                self.acciones.asignar(asignar_a[0], asignar_a[1], item)
                self.assign[asignar_a[0]][asignar_a[1]] = "accion:" + item["id"]
            self.acciones.save()
            self._macros_sucias = True
            self._refresh_acciones()
            donde = f" y puesta en G{asignar_a[1]} (P{asignar_a[0] + 1})" if asignar_a else ""
            self.status.set(f"Acción «{item['nombre']}» guardada{donde}. Guarda las macros "
                            "para que la tecla G la dispare.")
            win.destroy()

        fila = ttk.Frame(win)
        fila.pack(pady=(4, 12))
        ttk.Button(fila, text="Aceptar", style="Accent.TButton", command=aceptar).pack(side="left")
        ttk.Button(fila, text="Cancelar", command=win.destroy).pack(side="left", padx=6)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()

    def _dialogo_base(self):
        """Cambiar las teclas base del disparador de las acciones.

        Puede haber 1, 2 o 3: una casilla vacía es una tecla que NO se usa
        (el disparo funciona igual con menos teclas en la combinación).
        """
        slots = [dict(self.acciones.base[i]) if i < len(self.acciones.base) else None
                 for i in range(acciones.MAX_BASE)]
        win = tk.Toplevel(self)
        win.title("Teclas base del disparador")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)
        ttk.Label(win, text="Estas teclas van siempre en la combinación que disparan las "
                            "teclas G.\nCámbialas si molestan a un juego o a un programa.\n"
                            "Una casilla vacía no se usa: vale 1, 2 o 3 teclas.",
                  padding=(16, 10), justify="left").pack()
        cuerpo = ttk.Frame(win)
        cuerpo.pack()

        botones = []

        def refresca():
            for i, b in enumerate(botones):
                b.configure(text=slots[i]["nombre"] if slots[i] else "— sin usar —")

        def cambiar(i):
            nuevas = self._capturar_teclas(win, f"Tecla base {i + 1}…", maximo=1)
            if nuevas:
                slots[i] = nuevas[0]
                refresca()

        def vaciar(i):
            slots[i] = None
            refresca()

        for i in range(acciones.MAX_BASE):
            ttk.Label(cuerpo, text=f"Tecla {i + 1}").grid(row=i, column=0, sticky="w",
                                                          padx=(0, 6))
            b = ttk.Button(cuerpo, width=14, command=lambda i=i: cambiar(i))
            b.grid(row=i, column=1, pady=2)
            botones.append(b)
            ttk.Button(cuerpo, text="Vaciar", command=lambda i=i: vaciar(i)).grid(
                row=i, column=2, padx=6)
        refresca()
        error = ttk.Label(win, text="", foreground="#ff8a80")
        error.pack()

        def aceptar():
            vistos, base = set(), []
            for t in slots:               # sin repetidas: la misma en dos casillas
                if t is not None and (t["mod"], t["hid"]) not in vistos:
                    vistos.add((t["mod"], t["hid"]))
                    base.append(t)
            if not base:
                error.configure(text="Deja al menos una tecla base: sin ninguna, las "
                                     "teclas G no pueden disparar nada.")
                return
            if base != self.acciones.base:
                self.acciones.base = base
                self.acciones.save()
                self._macros_sucias = True
                self._refresh_acciones()
                self.status.set("Teclas base cambiadas: guarda las macros para que las "
                                "teclas G disparen con la combinación nueva.")
            win.destroy()

        ttk.Label(win, foreground="#a0a0a0",
                  text="Las macros de disparo se regeneran al guardar.").pack(pady=(4, 0))
        fila = ttk.Frame(win)
        fila.pack(pady=10)
        ttk.Button(fila, text="Listo", style="Accent.TButton", command=aceptar).pack(side="left")
        ttk.Button(fila, text="Cancelar", command=win.destroy).pack(side="left", padx=6)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()

    # --- eventos del gancho y del vigilante ----------------------------------

    def _poll_eventos(self):
        """Recoge lo que reportaron el gancho y el vigilante (en el hilo de la
        interfaz: Tk no es de confianza entre hilos)."""
        mensajes = []
        try:
            while True:
                mensajes.append(self._cola.get_nowait())
        except queue.Empty:
            pass
        for tipo, valor in mensajes:
            if tipo == "combo":
                self._combo_detectado(valor)
            elif tipo == "clic":
                self._clic_de_macro(valor)
            elif tipo == "inicio":
                self._programa_inicio(valor)
            elif tipo == "fin":
                self._programa_fin(valor)
        self.after(300, self._poll_eventos)

    def _clic_de_macro(self, boton):
        """Un clic pedido por una macro (visto el marcador por el gancho)."""
        vigia.pulsar_mouse(boton, True)
        self.after(30, lambda: vigia.pulsar_mouse(boton, False))

    def _combo_detectado(self, iden):
        """Una tecla G disparó su acción (combinación detectada)."""
        accion = self.acciones.por_id(iden)
        if accion is None:
            return
        if accion["tipo"] == "programa":
            self.status.set(f"Abriendo {accion['nombre']}…")
            try:
                os.startfile(accion["ruta"])            # solo existe en Windows
            except (OSError, AttributeError) as e:
                self.status.set(f"No pude abrir «{accion['ruta']}»: {e}")
        elif accion["tipo"] == "bucle":
            self._alternar_bucle(accion)
        else:                     # «Texto…»: solo si su programa está corriendo
            if acciones.corre_programa(accion, vigia.procesos_corriendo()):
                vigia.escribir_texto(accion["texto"])
                self.status.set(f"Texto de «{accion['nombre']}» escrito.")
            else:
                self.status.set(f"{accion['programa']} no está corriendo: la tecla G "
                                "no escribió nada.")

    def _alternar_bucle(self, accion):
        """Arranca o detiene el bucle de una acción."""
        iden = accion["id"]
        if iden in self._bucles:
            self.after_cancel(self._bucles.pop(iden))
            self.status.set(f"Bucle «{accion['nombre']}» detenido.")
            return

        def vuelta():
            if accion["tecla"] and accion["tecla"].get("vk"):
                vigia.pulsar_tecla(accion["tecla"]["vk"], True)
                vigia.pulsar_tecla(accion["tecla"]["vk"], False)
            elif accion["mouse"]:
                vigia.pulsar_mouse(accion["mouse"], True)
                vigia.pulsar_mouse(accion["mouse"], False)
            self._bucles[iden] = self.after(accion["intervalo"], vuelta)

        self._bucles[iden] = self.after(0, vuelta)
        que = (accion["tecla"]["nombre"] if accion["tecla"]
               else "mouse " + acciones.RATON.get(accion["mouse"], "?"))
        self.status.set(f"Bucle «{accion['nombre']}» activo: {que} cada "
                        f"{accion['intervalo']} ms. La misma tecla G lo detiene.")

    # --- perfiles con nombre (y su programa) ---------------------------------

    def _build_profiles(self, parent):
        frame = ttk.Frame(parent, padding=10)
        body = ttk.Frame(frame)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        ttk.Label(left, text="Perfiles guardados").pack(anchor="w")
        self.profile_list = tk.Listbox(left, height=12, width=20, bg="#232428", fg=FG,
                                       selectbackground="#c62828", exportselection=False,
                                       highlightthickness=0, borderwidth=0)
        self.profile_list.pack(fill="y", expand=True, pady=(0, 4))
        self.profile_list.bind("<<ListboxSelect>>", lambda e: self._profile_selected())
        self.profile_info = ttk.Label(left, text="", foreground="#a0a0a0",
                                       wraplength=150, justify="left")
        self.profile_info.pack(anchor="w", pady=(2, 4))
        row = ttk.Frame(left)
        row.pack(fill="x")
        self.profile_new_btn = ttk.Button(row, text="Nueva", command=self._profile_new)
        self.profile_new_btn.pack(side="left")
        self.profile_dup_btn = ttk.Button(row, text="Duplicar",
                                          command=self._profile_duplicate)
        self.profile_dup_btn.pack(side="left", padx=4)
        self.profile_del_btn = ttk.Button(row, text="Borrar", command=self._profile_delete)
        self.profile_del_btn.pack(side="left")
        row2 = ttk.Frame(left)
        row2.pack(fill="x", pady=(6, 0))
        self.perfil_activo_var = tk.BooleanVar(value=True)
        self.perfil_activo_btn = ttk.Checkbutton(
            row2, text="Activo", variable=self.perfil_activo_var,
            command=self._perfil_activo_cambiado)
        self.perfil_activo_btn.pack(side="left")
        ttk.Label(left, foreground="#a0a0a0", wraplength=170, justify="left", text=(
            "Los desactivados no se aplican aunque arranque su programa.")).pack(
            anchor="w", pady=(2, 0))

        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nw")
        self.profile_editor = ProfileEditor(right, self, on_change=self._profile_editor_changed)
        self.profile_editor.pack(side="top", anchor="nw")

        # --- el programa que activa este perfil ----------------------------
        prog = ttk.LabelFrame(right, text="Programa", padding=(8, 6))
        prog.pack(side="top", fill="x", pady=(8, 0), anchor="nw")
        fila = ttk.Frame(prog)
        fila.pack(fill="x")
        ttk.Label(fila, text="Al iniciarse:").pack(side="left")
        self.prog_lbl = ttk.Label(fila, text="—", foreground="#e6e6e6")
        self.prog_lbl.pack(side="left", padx=6)
        ttk.Button(fila, text="Elegir…", command=self._profile_elegir_programa).pack(side="left")
        ttk.Button(fila, text="Quitar", command=self._profile_quitar_programa).pack(side="left", padx=4)
        fila2 = ttk.Frame(prog)
        fila2.pack(fill="x", pady=(4, 0))
        ttk.Label(fila2, text="Cargarlo en:").pack(side="left")
        self.destino_box = ttk.Combobox(fila2, state="readonly", width=4,
                                        values=[f"P{p + 1}" for p in range(device.PROFILES)])
        self.destino_box.pack(side="left", padx=6)
        self.destino_box.bind("<<ComboboxSelected>>", lambda e: self._destino_changed())
        fila3 = ttk.Frame(prog)
        fila3.pack(fill="x", pady=(4, 0))
        ttk.Label(fila3, text="Al cerrarse:").pack(side="left")
        self.cierre_box = ttk.Combobox(fila3, state="readonly", width=18)
        self.cierre_box.pack(side="left", padx=6)
        self.cierre_box.bind("<<ComboboxSelected>>", lambda e: self._cierre_changed())
        ttk.Label(prog, foreground="#a0a0a0", text=(
            "(al iniciarse se carga solo lo que falte y el teclado pasa a ese perfil; "
            "al cerrarse se aplica el perfil que elijas aquí, o «Nada»: se queda como "
            "esté, porque el cambio de P1/P2/P3 es manual en el teclado)"),
            wraplength=560, justify="left").pack(anchor="w", padx=2)
        self.programas_lbl = ttk.Label(prog, text="", foreground="#a0a0a0", wraplength=560,
                                       justify="left")
        self.programas_lbl.pack(anchor="w", pady=(4, 0))

        # botones del editor
        self.profile_save_btn = ttk.Button(self.profile_editor.actions,
                                           text="Guardar cambios", style="Accent.TButton",
                                           command=self._profile_save)
        self.profile_save_btn.pack(side="left")
        self.profile_saveas_btn = ttk.Button(self.profile_editor.actions,
                                             text="Guardar como…",
                                             command=self._profile_save_as)
        self.profile_saveas_btn.pack(side="left", padx=6)
        self.profile_to_editor_btn = ttk.Button(self.profile_editor.actions,
                                                text="Cargar en el editor",
                                                command=self._profile_to_editor)
        self.profile_to_editor_btn.pack(side="left")
        self.profile_apply_btn = ttk.Button(self.profile_editor.actions,
                                            text="Aplicar al teclado en",
                                            command=self._profile_apply)
        self.profile_apply_btn.pack(side="left", padx=(6, 0))
        self.apply_target = ttk.Combobox(self.profile_editor.actions, state="readonly", width=4,
                                         values=[f"P{p + 1}" for p in range(device.PROFILES)])
        self.apply_target.pack(side="left", padx=4)

        ttk.Label(frame, foreground="#a0a0a0", wraplength=640, justify="left", text=(
            "Un perfil junta un estilo de luces (un efecto, o un diseño de la fila "
            "«Diseño») y las macros de las teclas G. «Nueva» crea uno con lo que hay "
            "ahora en el editor de arriba; «Cargar en el editor» lo trae de vuelta para "
            "retocarlo y «Guardar cambios» lo devuelve aquí. «Aplicar al teclado en» lo "
            "escribe en el P1/P2/P3 que elijas. Con un PROGRAMA asignado, el perfil se "
            "carga solo al iniciarse ese programa (y solo lo que falte); al cerrarse, "
            "aplica el perfil de «Al cerrarse» (o nada). Los perfiles viven en este PC "
            "(%APPDATA%\\yama-control\\perfiles.json).")).pack(anchor="w", pady=(8, 0))

        self._refresh_profiles()
        return frame

    def _refresh_profiles(self, select=None):
        nombres = self.perfiles.nombres()
        self._filas = list(nombres)          # fila elegida → nombre (sin la marca)
        self.profile_list.delete(0, "end")
        for nombre in nombres:
            data = self.perfiles.get(nombre) or {}
            marca = "●" if data.get("activo", True) else "○"
            self.profile_list.insert("end", f"{marca} {nombre}")
        if select and select in nombres:
            self.profile_list.selection_set(nombres.index(select))
        elif nombres and not self.profile_list.curselection():
            self.profile_list.selection_set(0)
        self._profile_buttons()
        self._profile_selected()

    def _profile_nombre(self):
        sel = self.profile_list.curselection()
        filas = getattr(self, "_filas", [])
        return filas[sel[0]] if sel and sel[0] < len(filas) else None

    def _profile_selected(self):
        nombre = self._profile_nombre()
        data = self.perfiles.get(nombre) if nombre else None
        if data is not None:
            self.profile_editor.set_data(disenos.resolver(data))
        self._profile_buttons()

    def _profile_buttons(self):
        nombre = self._profile_nombre()
        hay = nombre is not None
        data = self.perfiles.get(nombre) if hay else None
        estado = ["!disabled"] if hay else ["disabled"]
        for btn in (self.profile_dup_btn, self.profile_del_btn, self.profile_save_btn,
                    self.profile_saveas_btn, self.profile_to_editor_btn,
                    self.profile_apply_btn, self.apply_target, self.perfil_activo_btn):
            btn.state(estado)
        if data is not None:
            self.perfil_activo_var.set(bool(data.get("activo", True)))
        self.profile_save_btn.configure(
            text="Guardar cambios *" if hay and self.profile_dirty else "Guardar cambios")
        # «Al cerrarse»: los OTROS perfiles, o «Nada»
        otros = [n for n in self.perfiles.nombres() if n != nombre]
        self.cierre_box.configure(values=["Nada"] + otros)
        al_cerrar = data.get("al_cerrar") if data else None
        self.cierre_box.set(al_cerrar if al_cerrar in otros else "Nada")
        if data is None:
            self.profile_info.configure(text="")
            self.prog_lbl.configure(text="—", foreground="#a0a0a0")
            self.destino_box.set("")
            self.apply_target.set(f"P{self.profile.get() + 1}")
        else:
            trozos = []
            if data.get("diseno"):
                trozos.append(f"diseño «{data['diseno']}»")
            else:
                eff = BY_CODE.get(data["luces"]["mode"])
                if eff:
                    trozos.append(eff.name)
            if data.get("programa"):
                trozos.append(f"→ {data['programa']}")
            self.profile_info.configure(text=" · ".join(trozos))
            self.prog_lbl.configure(text=data["programa"] or "—",
                                    foreground="#e6e6e6" if data.get("programa") else "#a0a0a0")
            destino = data.get("destino")
            self.destino_box.set(f"P{destino + 1}" if destino is not None else "")
            self.apply_target.set(f"P{(destino if destino is not None else self.profile.get()) + 1}")

    def _profile_editor_changed(self, dirty):
        self.profile_dirty = dirty
        self._profile_buttons()

    def _profile_new(self):
        nombre = simpledialog.askstring(
            "Perfil nuevo", "Nombre del perfil nuevo (se crea con lo que hay "
            "ahora en el editor):", parent=self)
        if not nombre:
            return
        creado = self.perfiles.upsert(nombre, self._editor_snapshot())
        self.perfiles.save()
        self._refresh_profiles(select=creado)
        self._rebuild_mapa()
        self.status.set(f"Perfil «{creado}» creado con lo que hay ahora en el editor "
                        f"(perfil P{self.profile.get() + 1}).")

    def _editor_snapshot(self) -> dict:
        """La iluminación y las G del editor, tal como están ahora."""
        params = self.lighting_tab.params()
        p = self.profile.get()
        editor_secs = self.secciones[p] if params["mode"] == CUSTOM else None
        return {
            "luces": {"mode": params["mode"], "brightness": params["brightness"],
                      "speed": params["speed"], "direction": params["direction"],
                      "random": params["random"], "color": list(params["color"])},
            "colores": ([list(c) for c in self.lighting_tab.current_colors()]
                        if params["mode"] == CUSTOM else None),
            "secciones": ([dict(s) for s in editor_secs] if editor_secs else None),
            "g": {str(n): self.assign[p][n] for n in range(1, 13)},
        }

    def _profile_save(self):
        nombre = self._profile_nombre()
        if not nombre:
            return
        # el editor no toca el programa ni el destino: se conservan
        viejo = self.perfiles.get(nombre) or {}
        data = self.profile_editor.get_data()
        data["programa"] = viejo.get("programa")
        data["destino"] = viejo.get("destino")
        data["activo"] = viejo.get("activo", True)
        data["al_cerrar"] = viejo.get("al_cerrar")
        self.perfiles.update(nombre, data)
        self.perfiles.save()
        self._refresh_profiles(select=nombre)
        self._rebuild_mapa()
        self.status.set(f"Cambios del perfil «{nombre}» guardados.")

    def _profile_save_as(self):
        actual = self._profile_nombre()
        nombre = simpledialog.askstring("Guardar como", "Nombre del perfil nuevo:",
                                        parent=self, initialvalue=actual)
        if not nombre:
            return
        creado = self.perfiles.upsert(nombre, self.profile_editor.get_data())
        self.perfiles.save()
        self._refresh_profiles(select=creado)
        self._rebuild_mapa()
        self.status.set(f"Perfil «{creado}» guardado.")

    def _profile_duplicate(self):
        actual = self._profile_nombre()
        data = self.perfiles.get(actual) if actual else None
        if data is None:
            return
        creado = self.perfiles.upsert((actual or "Perfil") + " (copia)", data)
        self.perfiles.save()
        self._refresh_profiles(select=creado)

    def _profile_delete(self):
        nombre = self._profile_nombre()
        if not nombre or not messagebox.askyesno("Borrar perfil",
                                                 f"¿Borrar el perfil «{nombre}»?"):
            return
        self.perfiles.remove(nombre)
        self.perfiles.save()
        self._refresh_profiles()
        self._rebuild_mapa()

    def _profile_to_editor(self):
        """Trae el perfil a las pestañas de edición (Iluminación y Macros)."""
        from . import secciones as secs_mod
        nombre = self._profile_nombre()
        data = self.perfiles.get(nombre) if nombre else None
        if data is None:
            return
        data = disenos.resolver(data)
        p = self.profile.get()
        self.lighting[p] = {**data["luces"], "color": tuple(data["luces"]["color"])}
        self.secciones[p] = secs_mod.sanitize(data.get("secciones"))
        if data["luces"]["mode"] == CUSTOM and data["colores"]:
            self.colors[p] = [tuple(c) for c in data["colores"]]
        self.assign[p] = {n: data["g"][str(n)] for n in range(1, 13)}
        self._aplicar_acciones_a_assign(p)
        self.lighting_tab.show()
        self._show_assignments()
        self.status.set(f"Perfil «{nombre}» cargado en el editor (P{p + 1}). Ajusta lo que "
                        "quieras y pásalo de vuelta con «Guardar cambios».")

    def _profile_apply(self):
        nombre = self._profile_nombre()
        data = self.perfiles.get(nombre) if nombre else None
        if data is None:
            return
        target = self.apply_target.get()
        p = int(target[1:]) - 1 if target else self.profile.get()
        if self._write_profile_data(data, profile=p) is not None:
            self.status.set(f"Perfil «{nombre}» aplicado al teclado (P{p + 1}).")

    def _profile_elegir_programa(self):
        nombre = self._profile_nombre()
        data = self.perfiles.get(nombre) if nombre else None
        if data is None:
            return
        exe = self._pick_exe()
        if not exe:
            return
        data = dict(data)
        data["programa"] = exe
        if data.get("destino") is None:
            data["destino"] = self.profile.get()
        self.perfiles.update(nombre, data)
        self.perfiles.save()
        self._refresh_profiles(select=nombre)
        self._rebuild_mapa()
        self.status.set(f"Al iniciarse {exe}, el perfil «{nombre}» se carga en "
                        f"P{data['destino'] + 1} y el teclado cambia a ese perfil.")

    def _profile_quitar_programa(self):
        nombre = self._profile_nombre()
        data = self.perfiles.get(nombre) if nombre else None
        if data is None or not data.get("programa"):
            return
        data = dict(data)
        data["programa"] = None
        self.perfiles.update(nombre, data)
        self.perfiles.save()
        self._refresh_profiles(select=nombre)
        self._rebuild_mapa()
        self.status.set(f"«{nombre}» ya no tiene programa asignado.")

    def _perfil_activo_cambiado(self):
        """Activa o desactiva el perfil elegido (los desactivados no se
        aplican aunque arranque su programa: sirve para tener varios y
        usar solo algunos)."""
        nombre = self._profile_nombre()
        if not nombre:
            return
        data = dict(self.perfiles.get(nombre) or {})
        data["activo"] = bool(self.perfil_activo_var.get())
        self.perfiles.update(nombre, data)
        self.perfiles.save()
        self._refresh_profiles(select=nombre)
        self._rebuild_mapa()
        if data["activo"]:
            self.status.set(f"Perfil «{nombre}» activo: su programa lo carga al arrancar.")
        else:
            self.status.set(f"Perfil «{nombre}» desactivado: no se aplicará aunque "
                            "arranque su programa.")

    def _cierre_changed(self):
        """Elige el perfil que se aplica al CERRARSE el programa de este
        perfil («Nada» = no hacer nada: el teclado se queda como esté)."""
        nombre = self._profile_nombre()
        data = self.perfiles.get(nombre) if nombre else None
        if data is None:
            return
        data = dict(data)
        valor = self.cierre_box.get()
        data["al_cerrar"] = valor if valor != "Nada" else None
        self.perfiles.update(nombre, data)
        self.perfiles.save()
        self._rebuild_mapa()
        if data["al_cerrar"]:
            self.status.set(f"Al cerrarse {data.get('programa') or 'el programa'}, se "
                            f"aplica el perfil «{data['al_cerrar']}».")
        else:
            self.status.set(f"Al cerrarse {data.get('programa') or 'el programa'}, no se "
                            "aplica nada: el teclado se queda como esté.")

    def _destino_changed(self):
        nombre = self._profile_nombre()
        data = self.perfiles.get(nombre) if nombre else None
        if data is None:
            return
        target = self.destino_box.get()
        if not target:
            return
        data = dict(data)
        data["destino"] = int(target[1:]) - 1
        self.perfiles.update(nombre, data)
        self.perfiles.save()
        self._rebuild_mapa()
        self.apply_target.set(target)
        self.status.set(f"«{nombre}» se cargará en {target} al iniciarse su programa.")

    # --- motor de perfiles por programa ---------------------------------------

    def _rebuild_mapa(self):
        """Los programas a vigilar: los perfiles ACTIVOS con programa y destino.

        Cada uno trae su perfil, su destino y el perfil «al_cerrar» que se
        aplica al cerrarse ese programa (con el destino de ese otro perfil,
        o el P activo si no tiene).
        """
        mapa = {}
        for nombre, data in self.perfiles.items.items():
            if data.get("activo", True) and data.get("programa") \
                    and data.get("destino") is not None:
                entrada = {"perfil": nombre, "destino": int(data["destino"])}
                cierre = data.get("al_cerrar")
                if cierre and cierre != nombre and cierre in self.perfiles.items:
                    entrada["al_cerrar"] = cierre
                    entrada["al_cerrar_destino"] = self.perfiles.get(cierre).get("destino")
                mapa[data["programa"]] = entrada
        inst = self.motor.mapa(mapa)
        self._vigilante.vigilar(set(mapa))
        if inst is not None:
            # el perfil que mandaba dejó de estar activo: como si se cerrara
            self._ejecutar_instruccion(inst, inst.get("exe", ""))
        if hasattr(self, "programas_lbl"):
            self._refresca_estado_programas()

    def _refresca_estado_programas(self):
        if not self.motor.vigilar():
            texto = "Ningún perfil tiene programa asignado."
        elif self.motor.dueno:
            cola = ", ".join(self.motor.cola) if self.motor.cola else "nada en cola"
            texto = f"Al mando: {self.motor.dueno} · en cola: {cola}."
        else:
            texto = "Vigilando: " + ", ".join(sorted(self.motor.vigilar())) + "."
        self.programas_lbl.configure(text=texto)

    def _programa_inicio(self, exe):
        if self._applying:      # ya se está cargando algo: no pisarse
            self._cola.put(("inicio", exe))
            return
        activo = self.with_keyboard(lambda kb: kb.read_active_profile(), silent=True)
        if activo is None:
            activo = self.profile.get()
        inst = self.motor.inicio(exe, activo)
        if inst is not None:
            self._ejecutar_instruccion(inst, exe)

    def _programa_fin(self, exe):
        inst = self.motor.fin(exe)
        if inst is not None:
            self._ejecutar_instruccion(inst, exe)
        else:
            self.status.set(f"Se cerró {exe}: sin perfil de cierre, el teclado se "
                            "queda como está (el P1/P2/P3 se cambia en el teclado).")
            self._refresca_estado_programas()

    def _ejecutar_instruccion(self, inst, exe):
        """Ejecuta lo que decidió el motor (aplicar al abrir / siguiente en
        la cola / aplicar el perfil del cierre)."""
        self._applying = True
        try:
            if inst["hacer"] in ("aplicar", "siguiente"):
                nombre, destino = inst["perfil"], inst.get("destino")
                data = self.perfiles.get(nombre) if nombre else None
                if data is None:
                    self.motor.reset()
                    return
                p = self._write_profile_data(data, profile=destino, activar=True,
                                             silent=True)
                if p is None:
                    self.motor.reset()
                    return
                self.profile.set(p)
                self._profile_changed()
                if inst.get("motivo") == "cierre":
                    self.status.set(f"Se cerró {exe}: aplicado el perfil «{nombre}» "
                                    f"en P{p + 1}.")
                elif inst["hacer"] == "siguiente":
                    self.status.set(f"Se cerró {exe}: sigue {inst['exe']} al mando, "
                                    f"con su perfil «{nombre}» en P{p + 1}.")
                else:
                    self.status.set(f"{exe} al mando: perfil «{nombre}» cargado en "
                                    f"P{p + 1}.")
        finally:
            self._applying = False
            self._refresca_estado_programas()

    def _aplicar_acciones_a_assign(self, p):
        """Las acciones del software mandan sobre lo que diga el perfil."""
        for n in range(1, 13):
            accion = self.acciones.asignada(p, n)
            if accion is not None:
                self.assign[p][n] = "accion:" + accion["id"]
            elif isinstance(self.assign[p][n], str):
                self.assign[p][n] = None

    # --- escribir un perfil en el teclado ----------------------------------

    def _write_profile_data(self, data, profile=None, activar=False, silent=False):
        """Escribe un perfil (guardado o de un programa) en el teclado.

        Sin ``profile`` usa el perfil ACTIVO del teclado; si no, el indicado
        (P1–P3). Solo se escribe lo que DIFFIERA de lo que ya hay: si en el
        perfil de destino ya está todo cargado, no se toca nada (y solo
        cambia el perfil activo). Con ``activar`` además cambia el teclado a
        ese perfil (como hacen las teclas Fn+P1–P3). Si el perfil llama a un
        diseño por su nombre, se lee ahora mismo: los retoques al diseño
        llegan solos. Devuelve el perfil usado o None si no se pudo hablar
        con el teclado.
        """
        from . import secciones as secs_mod
        data = disenos.resolver(data)
        secs = secs_mod.sanitize(data.get("secciones"))

        def write(kb):
            p = kb.read_active_profile() if profile is None else profile
            light = data["luces"]
            current = kb.read_lighting(p)
            if any(current.get(k) != v for k, v in light.items() if k != "color") \
                    or tuple(current.get("color", ())) != tuple(light["color"]):
                kb.write_lighting(p, **light)
            if light["mode"] == CUSTOM:
                if secs is not None:
                    # las secciones mandan: el teclado recibe su foto estática
                    colores = secs_mod.snapshot(secs)
                    if colores is not None and kb.read_colors(p) != colores:
                        kb.write_colors(p, colores)
                elif data["colores"] and len(data["colores"]) == device.LED_COUNT:
                    colores = [tuple(c) for c in data["colores"]]
                    if kb.read_colors(p) != colores:
                        kb.write_colors(p, colores)
            entries = self._entradas_g(p, data.get("g") or {}, tocar_fabrica=False)
            if self._macros_sucias:
                self._escribir_macros(kb)
            kb.write_keymap_entries(p, entries)
            if activar:
                kb.set_active_profile(p)
            return p

        p = self.with_keyboard(write, silent=silent)
        if p is None:
            return None
        self._macros_sucias = False
        self._mirror_applied(p, data)
        return p

    def _mirror_applied(self, p, data):
        """Deja el editor del perfil p como quedó el teclado."""
        from . import secciones as secs_mod
        self.lighting[p] = {**data["luces"], "color": tuple(data["luces"]["color"])}
        self.secciones[p] = secs_mod.sanitize(data.get("secciones"))
        if self.secciones[p] is not None:
            snap = secs_mod.snapshot(self.secciones[p])
            if snap is not None:
                self.colors[p] = snap
        elif data["luces"]["mode"] == CUSTOM and data["colores"]:
            self.colors[p] = [tuple(c) for c in data["colores"]]
        self.assign[p] = {n: data["g"][str(n)] for n in range(1, 13)}
        self._aplicar_acciones_a_assign(p)
        if self.profile.get() == p:
            self.lighting_tab.show()
            self._show_assignments()

    # --- vigilante: elegir un .exe -------------------------------------------

    def _pick_exe(self, titulo="Programa para el perfil",
                 etiqueta="Programa (.exe) al que asignarle un perfil:"):
        """Diálogo para elegir un .exe de los que están corriendo (o escribirlo)."""
        win = tk.Toplevel(self)
        win.title(titulo)
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self)
        ttk.Label(win, text=etiqueta,
                  padding=(16, 12)).pack()

        lista = tk.Listbox(win, height=12, width=42, bg="#232428", fg=FG,
                          selectbackground="#c62828", highlightthickness=0, borderwidth=0)
        lista.pack(padx=16, fill="both", expand=True)
        estado = ttk.Label(win, text="cargando la lista de programas…",
                           foreground="#a0a0a0")
        estado.pack(pady=(4, 2))

        ttk.Label(win, text="o escríbelo:").pack()
        entrada = ttk.Entry(win, width=32)
        entrada.pack(pady=(4, 8))

        def elegir():
            valor = entrada.get().strip().lower()
            if not valor and lista.curselection():
                valor = lista.get(lista.curselection()[0])
            if not valor:
                return
            if not valor.endswith(".exe"):
                valor += ".exe"
            resultado.append(valor)
            win.destroy()

        def doble_clic(_):
            if lista.curselection():
                entrada.delete(0, "end")
                entrada.insert(0, lista.get(lista.curselection()[0]))
            elegir()

        resultado = []
        lista.bind("<Double-1>", doble_clic)
        lista.bind("<Return>", lambda e: elegir())
        entrada.bind("<Return>", lambda e: elegir())

        botones = ttk.Frame(win)
        botones.pack(pady=(0, 14))
        ttk.Button(botones, text="Elegir", command=elegir).pack(side="left")
        ttk.Button(botones, text="Cancelar", command=win.destroy).pack(side="left", padx=6)

        win.grab_set()
        entrada.focus_set()
        self.update_idletasks()
        programas = appprofiles.running_exes()   # ~1 s: la lista se llena después
        for nombre in programas:
            lista.insert("end", nombre)
        estado.configure(text=f"{len(programas)} programas en ejecución — doble clic "
                             f"para elegirlo")
        self.wait_window(win)
        return resultado[0] if resultado else None

    # --- avisos entre pestañas -------------------------------------------------

    def on_effect_names_changed(self, keep_code):
        """Los efectos cambiaron de nombre: refrescar los otros editores."""
        editor = getattr(self, "profile_editor", None)
        if editor is not None:
            editor.refresh_effect_names(keep_code)

    def on_designs_changed(self, select=None):
        """Los diseños cambiaron (guardados o borrados): refrescar todos los
        menús donde se eligen (iluminación y perfiles)."""
        self.lighting_tab._refresh_designs(select)
        editor = getattr(self, "profile_editor", None)
        if editor is not None:
            editor.refresh_designs()    # solo la lista: no mover la selección

    # --- respaldo -----------------------------------------------------------

    def _build_backup(self, parent):
        frame = ttk.Frame(parent, padding=16)
        ttk.Label(frame, wraplength=700, justify="left", text=(
            "Un respaldo guarda todo lo que hay en la memoria del teclado: efectos y colores de "
            "los 3 perfiles, macros y asignación de teclas.\n\n"
            f"La primera vez que abriste este programa se guardó uno automático en:\n{APP_DIR / 'respaldo-inicial.json'}\n\n"
            f"En la misma carpeta viven también tus diseños, perfiles y acciones: {APP_DIR}"
        )).pack(anchor="w")
        row = ttk.Frame(frame)
        row.pack(anchor="w", pady=16)
        ttk.Button(row, text="Guardar respaldo…", command=self._save_backup).pack(side="left")
        ttk.Button(row, text="Restaurar respaldo…", command=self._restore_backup).pack(side="left", padx=8)
        ttk.Button(row, text="Abrir carpeta de respaldos",
                   command=self._open_backup_dir).pack(side="left", padx=8)

        sistema = ttk.LabelFrame(frame, text="Sistema", padding=(10, 8))
        sistema.pack(anchor="w", fill="x")
        ajustes = cargar_ajustes()
        self.bandeja_var = tk.BooleanVar(value=bool(ajustes.get("bandeja", True)))
        ttk.Checkbutton(sistema, text="Al cerrar, quedarse en la barra de tareas",
                       variable=self.bandeja_var,
                       command=self._bandeja_cambiada).pack(anchor="w")
        ttk.Label(sistema, foreground="#a0a0a0", text=(
            "El programa sigue corriendo (las acciones de las teclas G siguen "
            "funcionando). Ábrelo con clic en su icono; ciérralo con clic derecho.")).pack(
            anchor="w")
        if vigia.SOPORTADO:
            from . import bandeja
            self.arranque_var = tk.BooleanVar(value=bandeja.arranque_activado())
            ttk.Checkbutton(sistema, text="Iniciar con Windows",
                            variable=self.arranque_var,
                            command=self._arranque_cambiada).pack(anchor="w", pady=(8, 0))
        return frame

    def _bandeja_cambiada(self):
        ajustes = cargar_ajustes()
        ajustes["bandeja"] = bool(self.bandeja_var.get())
        guardar_ajustes(ajustes)
        self.status.set("Al cerrar, el programa se queda en la barra de tareas."
                        if ajustes["bandeja"] else
                        "Al cerrar, el programa se cierra del todo.")

    def _arranque_cambiada(self):
        from . import bandeja
        try:
            if self.arranque_var.get():
                bandeja.activar_arranque()
                self.status.set("El programa arrancará con Windows (arranca en la "
                                "bandeja).")
            else:
                bandeja.quitar_arranque()
                self.status.set("El programa ya no arranca con Windows.")
        except OSError as e:
            self.arranque_var.set(not self.arranque_var.get())
            messagebox.showerror("Arranque de Windows", f"No pude cambiarlo:\n{e}",
                                 parent=self)

    def _open_backup_dir(self):
        """Abre la carpeta de los respaldos en el explorador de archivos."""
        APP_DIR.mkdir(parents=True, exist_ok=True)
        error = abrir_carpeta(APP_DIR)
        if error:
            messagebox.showerror("Abrir carpeta",
                                 f"No pude abrir la carpeta:\n{APP_DIR}\n\n{error}",
                                 parent=self)
        else:
            self.status.set(f"Carpeta abierta: {APP_DIR}")

    def _save_backup(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json",
                                            initialdir=APP_DIR, initialfile="respaldo-yama.json",
                                            filetypes=[("Respaldo", "*.json")])
        if not path:
            return
        data = self.with_keyboard(lambda kb: kb.dump())
        if data:
            Path(path).write_text(json.dumps(data, indent=1), encoding="utf-8")
            self.status.set(f"Respaldo guardado en {path}")

    def _restore_backup(self):
        path = filedialog.askopenfilename(parent=self, initialdir=APP_DIR, filetypes=[("Respaldo", "*.json")])
        if not path or not messagebox.askyesno("Restaurar", "Esto reemplaza todo lo que tiene el teclado. ¿Seguir?"):
            return
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if self.with_keyboard(lambda kb: kb.restore(data), "Respaldo restaurado."):
            self.load_all()


def main():
    root = tk.Tk()
    root.title("Redragon Yama — control")
    root.configure(bg=BG)
    from . import bandeja, reportes
    reportes.en_tk(root)
    bandeja.preparar(root)
    App(root).pack(fill="both", expand=True)
    root.mainloop()
