"""Editor de secciones: teclas → grupos con nombre (sin color propio).

Un diálogo con el teclado dibujado: clic o arrastre sobre las teclas las
meten (o sacan) de la sección elegida. La sección es solo un grupo de
teclas: el color no se define aquí, se lo das en la pestaña de
Iluminación, con el color del pincel y las opciones de pintar. Lo que se
ve en la vista previa son los colores que tiene ahora el perfil.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import colorchooser, messagebox, ttk

from . import layout, secciones
from .lighting import KeyboardView
from .theme import MUTED, PANEL, hex_color

UNIT = 30                 # teclado del diálogo (más chico que el principal)


class SectionPicker(KeyboardView):
    """El teclado dibujado: muestra los colores del perfil y deja elegir
    teclas para la sección con clic.

    Clic (o arrastre) sobre una tecla la mete en la sección elegida o la
    saca, según tuviera ya esa tecla al empezar el arrastre. Una tecla de
    otra sección pasa a la elegida (las secciones no comparten teclas).
    """

    def __init__(self, master, editor):
        # readonly=True: solo el dibujo y la detección de teclas de
        # KeyboardView; el clic lo manejamos nosotros.
        super().__init__(master, editor, unit=UNIT, readonly=True)
        self.editor = editor
        self.configure(cursor="crosshair")
        self._modo = None            # 'add' | 'remove' durante el arrastre
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)

    def _press(self, e):
        leds = self._key_at(e.x, e.y)
        if not leds:
            return
        self._modo = self.editor.alterna_inicio(leds[0])

    def _motion(self, e):
        if self._modo is None:
            return
        leds = self._key_at(e.x, e.y)
        if leds:
            self.editor.alterna(leds[0], self._modo)

    def _release(self, e):
        self._modo = None

    def repinta(self, colores, leds_marca):
        """Muestra la luz del perfil y marca las teclas de la sección elegida."""
        self.show_keys(colores)
        for (rect, _, leds, _) in self.items:
            if leds and leds[0] in leds_marca:
                self.itemconfigure(rect, outline="#ffd54f", dash=(4, 2), width=2)
            else:
                self.itemconfigure(rect, outline="#555", dash=(), width=1)

    def al_medida(self):
        return layout.WIDTH_UNITS * UNIT + 16, layout.HEIGHT_UNITS * UNIT + 16


class SeccionesEditor(tk.Toplevel):
    """El diálogo completo: lista de secciones, editor y teclado elegidor."""

    def __init__(self, parent, secciones_actuales, on_save, on_apply=None,
                 colores_perfil=None, on_pintar=None,
                 color_a=(255, 0, 0), color_b=(0, 80, 255),
                 titulo="Secciones de teclas"):
        super().__init__(parent)
        self.title(titulo)
        self.configure(bg=PANEL)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.on_save = on_save
        self.on_apply = on_apply
        self.on_pintar = on_pintar                 # pintar desde el degradado
        self.colores_perfil = colores_perfil       # () → 144 colores del perfil
        self.color_a = tuple(color_a)
        self.color_b = tuple(color_b)

        # copia de trabajo con la sección «Resto» asegurada al final
        self.trabajo = secciones.con_resto(
            [dict(s) for s in (secciones_actuales or [])])
        if len(self.trabajo) <= 1:                # primera vez: empezar ordenado
            self.trabajo = [
                dict(nombre="Sección 1", teclas=[], resto=False),
            ]
            self.trabajo = secciones.con_resto(self.trabajo)

        self._construye()
        self._refresca_lista()     # llena la lista y elige la primera:
        # si se abre sin más, la lista quedaba vacía hasta tocar algo

    # --- construcción -------------------------------------------------------

    def _construye(self):
        ttk.Label(self, padding=(10, 8, 10, 0), text=(
            "Elige teclas con clic o arrastre: la sección es solo un grupo "
            "(no lleva color). El color se lo das luego en la pestaña de "
            "Iluminación: «Cargar» pinta la sección con el color del pincel."),
            wraplength=860, justify="left",
            foreground=MUTED).pack(anchor="w")

        cuerpo = ttk.Frame(self, padding=(10, 6))
        cuerpo.pack(fill="both", expand=True)

        # --- lista de secciones ------------------------------------------
        izq = ttk.Frame(cuerpo)
        izq.grid(row=0, column=0, sticky="ns", padx=(0, 10))
        ttk.Label(izq, text="Secciones").pack(anchor="w")
        # «extended»: se eligen varias con Ctrl+clic o arrastre (para el
        # degradado entre secciones); la elegida en primer lugar se edita
        self.lista = tk.Listbox(izq, height=12, width=30, bg="#232428", fg="#e6e6e6",
                                selectbackground="#c62828", exportselection=False,
                                selectmode="extended", highlightthickness=0, borderwidth=0)
        self.lista.pack(fill="y", expand=True)
        self.lista.bind("<<ListboxSelect>>", lambda e: self._elegida_en_lista())
        botones = ttk.Frame(izq)
        botones.pack(fill="x", pady=4)
        ttk.Button(botones, text="Nueva", command=self._nueva).pack(side="left")
        ttk.Button(botones, text="Duplicar", command=self._duplica).pack(side="left", padx=4)
        ttk.Button(botones, text="Borrar", command=self._borra).pack(side="left")
        botones2 = ttk.Frame(izq)
        botones2.pack(fill="x", pady=(0, 4))
        ttk.Button(botones2, text="Degradado entre…",
                   command=self._degradado_entre).pack(side="left")

        # --- editor de la sección ----------------------------------------
        der = ttk.Frame(cuerpo)
        der.grid(row=0, column=1, sticky="n")
        self.nombre_var = tk.StringVar()

        fila = ttk.Frame(der)
        fila.pack(anchor="w", pady=2)
        ttk.Label(fila, text="Nombre").pack(side="left")
        self.nombre_entry = ttk.Entry(fila, textvariable=self.nombre_var, width=18)
        self.nombre_entry.pack(side="left", padx=6)
        self.nombre_entry.bind("<KeyRelease>", lambda e: self._cambia())

        self.nota_resto = ttk.Label(der, foreground=MUTED, wraplength=250,
                                    justify="left", text=(
            "El «Resto del teclado» cubre las teclas que no estén en ninguna "
            "otra sección: sus teclas se calculan solas."))
        self.nota_resto.pack(anchor="w")

        self.contador = ttk.Label(der, text="", foreground=MUTED)
        self.contador.pack(anchor="w", pady=(6, 0))

        # --- teclado elegidor ---------------------------------------------
        centro = ttk.Frame(cuerpo)
        centro.grid(row=0, column=2, sticky="n", padx=(12, 0))
        self.picker = SectionPicker(centro, self)
        self.picker.pack()

        grupos = ttk.Frame(centro)
        grupos.pack(fill="x", pady=(4, 0))
        ttk.Label(grupos, text="Sumar a la sección:").grid(row=0, column=0, sticky="w")
        for col, (nombre, leds) in enumerate(layout.GROUPS.items(), start=1):
            ttk.Button(grupos, text=nombre,
                       command=lambda l=leds: self._suma_grupo(l)).grid(
                row=col // 5, column=col % 5, sticky="w", padx=1, pady=1)
        ttk.Button(grupos, text="Todo", command=lambda: self._suma_grupo(layout.ALL_LEDS)).grid(
            row=2, column=1, sticky="w", padx=1, pady=1)
        ttk.Button(grupos, text="Vaciar sección", command=self._vacia).grid(
            row=2, column=2, columnspan=2, sticky="w", padx=1, pady=1)

        # --- barra inferior -------------------------------------------------
        abajo = ttk.Frame(self, padding=(10, 6))
        abajo.pack(fill="x")
        ttk.Button(abajo, text="Cancelar", command=self.destroy).pack(side="right")
        if self.on_apply is not None:
            ttk.Button(abajo, text="Guardar y aplicar al teclado",
                       style="Accent.TButton", command=self._guarda_aplica).pack(
                side="right", padx=6)
        ttk.Button(abajo, text="Guardar", command=self._guarda).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())

    # --- selección y edición -------------------------------------------------

    def _indice(self) -> int:
        sel = self.lista.curselection()
        return sel[0] if sel else 0

    def _seccion(self) -> dict:
        return self.trabajo[self._indice()]

    def _elegida_en_lista(self):
        """El usuario tocó la lista: se edita la primera de las elegidas.

        Si hay varias elegidas (Ctrl+clic: para el degradado entre
        secciones) la selección se respeta tal cual: solo cambia el editor.
        """
        sel = self.lista.curselection()
        if not sel:
            return
        self._elige(sel[0], conservar=len(sel) > 1)

    def _elige(self, indice: int, conservar: bool = False):
        indice = max(0, min(indice, len(self.trabajo) - 1))
        # selection_set SUMA a la selección: hay que limpiar antes; y solo se
        # toca si no coincide, porque cambiarla dispara otra vez el aviso
        # de la lista (reentrada). Con «conservar» no se toca: hay varias
        # elegidas y así siguen (para el degradado entre secciones).
        if not conservar and list(self.lista.curselection()) != [indice]:
            self.lista.selection_clear(0, "end")
            self.lista.selection_set(indice)
        self.lista.see(indice)
        sec = self.trabajo[indice]
        self.nombre_var.set(sec["nombre"])
        self._refresca_controles()
        self._repinta()

    def _refresca_controles(self):
        sec = self._seccion()
        self.nombre_entry.state(["!disabled"] if not sec["resto"] else ["disabled"])
        self.nota_resto.configure(foreground=MUTED if sec["resto"] else PANEL)
        teclas = sec.get("teclas") or []
        if sec["resto"]:
            self.contador.configure(text=f"{len(teclas)} teclas (las que sobran)")
        else:
            self.contador.configure(text=f"{len(teclas)} teclas")

    def _cambia(self):
        """Recoge el nombre de la sección elegida y refresca todo."""
        sec = self._seccion()
        if not sec["resto"]:
            sec["nombre"] = self.nombre_var.get().strip() or "Sección"
        self._refresca_lista()
        self._refresca_controles()
        self._repinta()

    def _refresca_lista(self):
        actual = self._indice()      # recordarla: borrar la lista la pierde
        # el «Resto del teclado» siempre al final y con las teclas que sobran
        resto = next((s for s in self.trabajo if s.get("resto")), None)
        if resto is not None:
            self.trabajo = [s for s in self.trabajo if not s.get("resto")] + [resto]
            usadas = set()
            for sec in self.trabajo:
                if sec is not resto:
                    usadas.update(sec.get("teclas") or [])
            resto["teclas"] = sorted(set(layout.ALL_LEDS) - usadas)
        self.lista.delete(0, "end")
        for sec in self.trabajo:
            nombre = "Resto del teclado" if sec.get("resto") else sec["nombre"]
            self.lista.insert("end", f"{nombre} ({len(sec.get('teclas') or [])})")
        self._elige(max(0, min(actual, len(self.trabajo) - 1)))

    # --- teclas de la sección --------------------------------------------------

    def alterna_inicio(self, led: int) -> str:
        """Clic en una tecla: decide si el arrastre agrega o quita."""
        sec = self._seccion()
        if sec["resto"]:
            self.contador.configure(text="El «Resto del teclado» se calcula solo: "
                                         "elige teclas en otra sección.")
            return "nada"
        if led in sec["teclas"]:
            self.alterna(led, "remove")
            return "remove"
        self.alterna(led, "add")
        return "add"

    def alterna(self, led: int, modo: str):
        if modo == "nada":
            return
        sec = self._seccion()
        if sec["resto"]:
            return
        if modo == "add":
            for otra in self.trabajo:          # robarle la tecla a quien la tenga
                if otra is not sec and led in (otra.get("teclas") or []):
                    otra["teclas"].remove(led)
            if led not in sec["teclas"]:
                sec["teclas"].append(led)
        elif led in sec["teclas"]:
            sec["teclas"].remove(led)
        self._refresca_lista()
        self._refresca_controles()
        self._repinta()

    def _suma_grupo(self, leds):
        sec = self._seccion()
        if sec["resto"]:
            return
        for led in leds:
            for otra in self.trabajo:
                if otra is not sec and led in (otra.get("teclas") or []):
                    otra["teclas"].remove(led)
            if led not in sec["teclas"]:
                sec["teclas"].append(led)
        self._refresca_lista()
        self._refresca_controles()
        self._repinta()

    def _vacia(self):
        sec = self._seccion()
        if not sec["resto"]:
            sec["teclas"] = []
        self._refresca_lista()
        self._refresca_controles()
        self._repinta()

    # --- alta, baja y duplicado ---------------------------------------------

    def _nueva(self):
        base = len(self.trabajo)
        self.trabajo.insert(0, dict(nombre=f"Sección {base}",
                                    teclas=[], resto=False))
        self._refresca_lista()
        self._elige(0)

    def _duplica(self):
        i = self._indice()
        copia = dict(self.trabajo[i])
        if copia["resto"]:
            return
        copia["nombre"] = copia["nombre"] + " (copia)"
        copia["teclas"] = list(copia["teclas"])
        self.trabajo.insert(i + 1, copia)
        self._refresca_lista()
        self._elige(i + 1)

    def _borra(self):
        i, sec = self._indice(), self._seccion()
        if sec["resto"]:
            messagebox.showinfo("Resto del teclado",
                                "El resto no se borra: cubre lo que sobre.", parent=self)
            return
        if sec["teclas"] and not messagebox.askyesno(
                "Borrar sección",
                f"¿Borrar «{sec['nombre']}» ({len(sec['teclas'])} teclas)?", parent=self):
            return
        del self.trabajo[i]
        self._refresca_lista()
        self._elige(max(0, i - 1))

    # --- degradado entre secciones -----------------------------------------

    def _seleccion(self) -> list[int]:
        """Los índices elegidos en la lista, en orden (2 o más: para el
        degradado)."""
        return sorted(self.lista.curselection())

    def _degradado_entre(self):
        """Diálogo del degradado: dos colores y las secciones elegidas.

        No cambia los grupos: pinta las teclas de las secciones elegidas
        con el degradado (primera con el primer color, última con el
        segundo) y lo escribe en el teclado tal cual «Cargar».
        """
        indices = self._seleccion()
        if len(indices) < 2:
            self.contador.configure(
                text="Elige dos o más secciones (Ctrl+clic o arrastre)")
            return
        elegidas = [self.trabajo[i] for i in indices]
        win = tk.Toplevel(self)
        win.title("Degradado entre secciones")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self.winfo_toplevel())
        cuerpo = ttk.Frame(win, padding=(14, 10))
        cuerpo.pack(fill="both", expand=True)
        nombres = " → ".join(("Resto" if s.get("resto") else s["nombre"])
                             for s in elegidas)
        ttk.Label(cuerpo, text=nombres, wraplength=320, justify="left",
                  foreground=MUTED).grid(row=0, column=0, columnspan=2, sticky="w")
        colores = [tuple(self.color_a), tuple(self.color_b)]

        def elegir(i, titulo):
            rgb, _ = colorchooser.askcolor(colores[i], parent=win, title=titulo)
            if rgb:
                colores[i] = tuple(int(v) for v in rgb)
                muestra[i].configure(bg=hex_color(colores[i]))

        muestra = []
        for i, etiqueta in ((0, "De"), (1, "a")):
            ttk.Label(cuerpo, text=etiqueta).grid(row=1, column=i * 2, sticky="w",
                                                 padx=(0, 4), pady=(6, 0))
            m = tk.Button(cuerpo, width=4, relief="flat", cursor="hand2",
                          bg=hex_color(colores[i]),
                          command=lambda i=i: elegir(i, "Color del degradado"))
            m.grid(row=1, column=i * 2 + 1, sticky="w", pady=(6, 0))
            muestra.append(m)

        def aceptar():
            self._aplicar_degradado(indices, colores[0], colores[1])
            win.destroy()

        fila = ttk.Frame(cuerpo)
        fila.grid(row=2, column=0, columnspan=3, sticky="w", pady=(10, 0))
        ttk.Button(fila, text="Degradar", style="Accent.TButton", command=aceptar).pack(
            side="left")
        ttk.Button(fila, text="Cancelar", command=win.destroy).pack(side="left", padx=6)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()

    def _aplicar_degradado(self, indices, color_a, color_b):
        """Pinta las teclas de esas secciones con el degradado (en orden)."""
        elegidas = [self.trabajo[i] for i in indices]
        colores = secciones.degradado_entre(elegidas, color_a, color_b)
        if colores is None:
            return
        self.color_a, self.color_b = tuple(color_a), tuple(color_b)
        if self.on_pintar is not None:
            self.on_pintar(colores)          # pinta, escribe y deshacer listo
        self._repinta()
        self.lista.selection_clear(0, "end")      # que queden elegidas las del degradado
        for i in indices:
            self.lista.selection_set(i)
        self.contador.configure(text=f"Degradado pintado en {len(indices)} secciones.")

    # --- guardar --------------------------------------------------------------

    def _guarda(self):
        if self._guardar() is not None:
            self.destroy()

    def _guarda_aplica(self):
        resultado = self._guardar()
        if resultado is None:
            return
        if self.on_apply is not None:
            self.on_apply(resultado)
        self.destroy()

    def _guardar(self):
        # reordenar: la sección «Resto» siempre al final al sanitizar;
        # hace falta al menos una sección con teclas.
        hay = any(not s.get("resto") and s.get("teclas") for s in self.trabajo)
        if not hay:
            messagebox.showwarning(
                "Sin secciones",
                "Marca teclas en al menos una sección (clic o arrastre sobre el "
                "teclado, o los botones de grupo).", parent=self)
            return None
        resultado = secciones.sanitize(self.trabajo)
        if self.on_save is not None:
            self.on_save(resultado)
        return resultado

    # --- vista previa -----------------------------------------------------------

    def _repinta(self):
        if self.colores_perfil is not None:
            colores = self.colores_perfil() or [(20, 20, 20)] * secciones.LED_COUNT
        else:
            colores = [(20, 20, 20)] * secciones.LED_COUNT
        por_tecla = [colores[k[5][0]] for k in layout.KEYS]
        self.picker.repinta(por_tecla, set(self._seccion().get("teclas") or []))
