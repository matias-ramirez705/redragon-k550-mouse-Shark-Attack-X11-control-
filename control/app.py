"""Ventana unificada: el teclado Yama y el mouse Attack Shark X11 juntos.

Un solo programa (Control.bat) muestra el estado de los dos dispositivos y
deja pasar de uno al otro sin abrir nada más. Las páginas son las mismas apps
de `yama/` y `x11/`, incrustadas como marcos. La ventana se puede
redimensionar (el teclado dibujado se acomoda) y, con el ajuste de la
bandeja, cerrar la esconde sin detener el programa.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from x11.app import App as MouseApp
from yama import device as yama_device
from yama.app import App as KeyboardApp
from yama.theme import BG

POLL_MS = 2000


class Shell(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Teclado Yama + Mouse X11 — control")
        self.configure(bg=BG)

        self._ultimo_ajuste = None
        self._usuario_toco = False
        self.bind("<Configure>", self._configurada)

        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        self.kb_btn = ttk.Button(top, text="Teclado Yama", style="Accent.TButton",
                                 command=lambda: self._show(self.keyboard_page))
        self.kb_btn.pack(side="left")
        self.mouse_btn = ttk.Button(top, text="Mouse X11",
                                    command=lambda: self._show(self.mouse_page))
        self.mouse_btn.pack(side="left", padx=6)
        self.device_status = tk.StringVar(value="Buscando los dispositivos…")
        ttk.Label(top, textvariable=self.device_status).pack(side="right")

        self.container = ttk.Frame(self)
        self.container.pack(fill="both", expand=True)

        # Las dos páginas viven a la vez: así el control del mouse (batería,
        # lecturas) sigue funcionando aunque no esté a la vista.
        self.keyboard_page = KeyboardApp(self.container)
        self.mouse_page = MouseApp(self.container)
        self._show(self.keyboard_page)

        self.after(600, self._poll_devices)

    # --- páginas ------------------------------------------------------------

    def _show(self, page):
        """Deja a la vista una de las páginas."""
        other = self.mouse_page if page is self.keyboard_page else self.keyboard_page
        other.pack_forget()
        page.pack(fill="both", expand=True)
        for btn, pg in ((self.kb_btn, self.keyboard_page), (self.mouse_btn, self.mouse_page)):
            btn.configure(style="Accent.TButton" if pg is page else "TButton")
        self._fit()
        self._refresh_status()

    # --- tamaño de la ventana -----------------------------------------------

    def _configurada(self, event):
        """Anota si el usuario cambió el tamaño a mano (ya no lo toco)."""
        if event.widget is not self:
            return
        if self._ultimo_ajuste is not None \
                and (event.width, event.height) != self._ultimo_ajuste:
            self._usuario_toco = True

    def _fit(self):
        """Ajusta la ventana al tamaño que pide lo que se ve ahora, mientras
        el usuario no la haya redimensionado (la batería del mouse aparece
        unos segundos después de abrir, que no quede cortada)."""
        if self._usuario_toco:
            return
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        if (w, h) != self.winfo_geometry_size():
            self._ultimo_ajuste = (w, h)
            self.geometry(f"{w}x{h}")

    def winfo_geometry_size(self):
        return (self.winfo_width(), self.winfo_height())

    # --- estado de los dispositivos -----------------------------------------

    def _probe_keyboard(self) -> bool:
        """¿Responde el teclado? Solo abre y cierra el puerto, sin comandos."""
        try:
            with yama_device.Yama():
                return True
        except (yama_device.KeyboardNotFound, OSError):
            return False

    def _refresh_status(self):
        kb = "conectado" if self._probe_keyboard() else "no encontrado"
        self.device_status.set(f"Teclado: {kb} · Mouse: {self.mouse_page.estado()}")
        self._fit()

    def _poll_devices(self):
        self._refresh_status()
        self.after(POLL_MS, self._poll_devices)


def main():
    from yama import bandeja, reportes
    shell = Shell()
    reportes.en_tk(shell)
    bandeja.preparar(shell, "control")
    shell.mainloop()
