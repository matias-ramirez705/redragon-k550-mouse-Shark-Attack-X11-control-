"""Diálogo «Ajustar nombres de efectos»: renombra los efectos al teclado real.

La lista de efectos viene de la tabla del chip (OpenRGB), pero cada teclado de
la familia trae su propio firmware y a veces un mismo código hace otra cosa.
Aquí se ve el código crudo de cada efecto, se puede probar en el teclado, leer
el efecto que quedó activo (cambiándolo con las propias teclas del teclado) y
guardarle un nombre a cada código. Los nombres quedan en este PC
(efectos.json); el teclado no se toca.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from .effects import (BY_CODE, EFFECTS, factory_name, remove_override,
                       reset_overrides, save_override)
from .theme import FG, PANEL


class EffectNamer(tk.Toplevel):
    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab
        self.title("Ajustar nombres de efectos")
        self.configure(bg=PANEL)
        self.resizable(False, False)
        self.transient(tab.winfo_toplevel())

        ttk.Label(self, wraplength=540, justify="left", text=(
            "Si un efecto no coincide con lo que hace tu teclado, selecciónalo, "
            "cámbiale el nombre y guárdalo: queda guardado en este PC y el teclado no se "
            "toca. «Probar» escribe el efecto en el perfil activo, igual que "
            "«Aplicar al teclado».")).pack(anchor="w", padx=12, pady=(10, 6))

        body = ttk.Frame(self)
        body.pack(fill="both", padx=12)

        lista_frame = ttk.Frame(body)
        lista_frame.pack(side="left", fill="y")
        self.lista = tk.Listbox(lista_frame, width=30, height=14, bg="#232428", fg=FG,
                                selectbackground="#c62828", exportselection=False,
                                highlightthickness=0, borderwidth=0)
        self.lista.pack(side="left", fill="y")
        scrollbar = ttk.Scrollbar(lista_frame, command=self.lista.yview)
        scrollbar.pack(side="left", fill="y")
        self.lista.configure(yscrollcommand=scrollbar.set)
        self.lista.bind("<<ListboxSelect>>", lambda e: self._show_selected())

        panel = ttk.Frame(body)
        panel.pack(side="left", fill="both", expand=True, padx=(12, 0))

        self.code_lbl = ttk.Label(panel, text="", font=("Segoe UI", 10, "bold"))
        self.code_lbl.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        ttk.Label(panel, text="Nombre:").grid(row=1, column=0, sticky="w")
        self.name_var = tk.StringVar()
        entry = ttk.Entry(panel, textvariable=self.name_var, width=26)
        entry.grid(row=1, column=1, sticky="w", padx=6)
        entry.bind("<Return>", lambda e: self._save())

        row = ttk.Frame(panel)
        row.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 2))
        ttk.Button(row, text="Guardar nombre", style="Accent.TButton",
                   command=self._save).pack(side="left")
        ttk.Button(row, text="Restaurar", command=self._restore).pack(side="left", padx=6)

        ttk.Button(panel, text="Probar en el teclado",
                   command=self._test).grid(row=3, column=0, columnspan=2,
                                            sticky="w", pady=(10, 2))
        ttk.Button(panel, text="Leer el efecto activo del teclado",
                   command=self._read_active).grid(row=4, column=0, columnspan=2,
                                                   sticky="w", pady=2)
        ttk.Label(panel, foreground="#a0a0a0", text=(
            "(cámbiale el efecto al teclado con sus propias teclas\ny luego mira aquí cuál es)"
        )).grid(row=5, column=0, columnspan=2, sticky="w")

        manual = ttk.Frame(panel)
        manual.grid(row=6, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(manual, text="Probar un código a mano: 0x").pack(side="left")
        self.code_var = tk.StringVar()
        code_entry = ttk.Entry(manual, textvariable=self.code_var, width=4)
        code_entry.pack(side="left")
        code_entry.bind("<Return>", lambda e: self._test_manual())
        ttk.Button(manual, text="Probar", command=self._test_manual).pack(side="left", padx=4)

        self.hint = ttk.Label(panel, text="", foreground="#a0a0a0",
                              wraplength=260, justify="left")
        self.hint.grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 0))

        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=12, pady=(4, 10))
        ttk.Button(buttons, text="Restaurar todos",
                   command=self._restore_all).pack(side="left")
        ttk.Button(buttons, text="Listo", style="Accent.TButton",
                   command=self.destroy).pack(side="right")

        self._fill(select_code=self.tab.current_effect().code)
        self.grab_set()
        self.focus_set()

    # --- lista ---------------------------------------------------------------

    def _fill(self, select_code=None):
        self.lista.delete(0, "end")
        for e in EFFECTS:
            self.lista.insert("end", f"0x{e.code:02X} · {e.name}")
        codes = [e.code for e in EFFECTS]
        self.lista.selection_clear(0, "end")
        self.lista.selection_set(codes.index(select_code) if select_code in codes else 0)
        self._show_selected()

    def _selected(self):
        sel = self.lista.curselection()
        return EFFECTS[sel[0]].code if sel else None

    def _show_selected(self):
        code = self._selected()
        if code is None:
            return
        eff = BY_CODE[code]
        self.code_lbl.configure(text=f"Efecto 0x{code:02X}")
        self.name_var.set(eff.name)
        if eff.name != factory_name(code):
            self.hint.configure(text=f"Nombre cambiado (el de fábrica era «{factory_name(code)}»).")
        else:
            self.hint.configure(text="")

    # --- acciones --------------------------------------------------------------

    def _save(self):
        code, name = self._selected(), self.name_var.get().strip()
        if code is None or not name:
            return
        if any(e.code != code and e.name == name for e in EFFECTS):
            messagebox.showerror("Nombre repetido", "Ya hay otro efecto con ese nombre.",
                                 parent=self)
            return
        save_override(code, name)
        self.tab.refresh_effect_names(code)
        self._fill(select_code=code)
        self.hint.configure(text=f"Guardado: 0x{code:02X} se llama ahora «{name}».")

    def _restore(self):
        code = self._selected()
        if code is None:
            return
        remove_override(code)
        self.tab.refresh_effect_names(code)
        self._fill(select_code=code)

    def _restore_all(self):
        if not messagebox.askyesno("Restaurar todos",
                                   "¿Volver todos los efectos a sus nombres de fábrica?",
                                   parent=self):
            return
        code = self._selected()
        reset_overrides()
        self.tab.refresh_effect_names(code)
        self._fill(select_code=code)

    def _test(self, code=None):
        """Escribe el efecto en el perfil que editas, con lo que hay en el editor."""
        code = self._selected() if code is None else code
        if code is None:
            return
        params = self.tab.params()
        params["mode"] = code

        def write(kb):
            # el perfil editado (el de arriba, P1–P3), no la marca de activo
            # del teclado: esa no cambia al cambiar de perfil con las teclas
            # del teclado y puede estar clavada en otro
            p = self.tab.app.profile.get()
            kb.write_lighting(p, **params)
            return p

        p = self.tab.app.with_keyboard(write, parent=self)
        if isinstance(p, int):
            self.hint.configure(
                text=f"Aplicado en el perfil P{p + 1} (el que editas): míralo en el teclado.")

    def _test_manual(self):
        text = self.code_var.get().strip().lower()
        text = text[2:] if text.startswith("0x") else text
        try:
            code = int(text, 16)
        except ValueError:
            self.hint.configure(text="Escribe el código en hexadecimal, por ejemplo 0D o 15.")
            return
        if not 0 <= code <= 0xFF:
            self.hint.configure(text="El código va de 00 a FF.")
            return
        self._test(code)
        if code in BY_CODE:
            self._fill(select_code=code)
        else:
            self.hint.configure(text=(
                f"0x{code:02X} no está en la lista. Si te gusta cómo se ve, escribe un "
                "nombre arriba y «Guardar nombre» lo agrega a la lista."))

    def _read_active(self):
        """Dice qué código de efecto tiene el perfil que editas."""
        def read(kb):
            p = self.tab.app.profile.get()   # el perfil editado, no la marca
            return kb.read_lighting(p)["mode"], p

        res = self.tab.app.with_keyboard(read, parent=self)
        if not isinstance(res, tuple):
            return
        code, p = res
        if code in BY_CODE:
            self._fill(select_code=code)
            self.hint.configure(
                text=f"El perfil que editas (P{p + 1}) está ahora con "
                     f"0x{code:02X} «{BY_CODE[code].name}».")
        else:
            self.hint.configure(text=(
                f"El perfil que editas (P{p + 1}) reporta el efecto 0x{code:02X}, que no "
                "está en la lista. Si quieres tenerlo, ponle nombre y «Guardar nombre»."))
