"""Smoke test de la interfaz del mouse con pantalla virtual (sin hardware).

Arranca su propio Xvfb, construye la ventana del control del X11 y prueba
lo esencial: las pestañas, insertar un clic en la macro con su retardo,
las ranuras de botones con su macro y un trabajo sin mouse conectado (no
revienta: queda en la barra de estado). Si no hay Xvfb disponible, se
salta.
"""
import os
import shutil
import subprocess
import sys
import unittest

SMOKE = r"""import contextlib, os, tempfile, time

# Todo el estado de la prueba (el HOME incluido) en una carpeta temporal:
# la prueba no toca al usuario.
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["APPDATA"]

import tkinter as tk
from tkinter import ttk
from x11.app import App as X11App


def pestanas(widget):
    for w in widget.winfo_children():
        if isinstance(w, ttk.Notebook):
            return [w.tab(t, 'text').strip() for t in w.tabs()]
    return []

root = tk.Tk()
x11 = X11App(root)
x11.pack(fill="both", expand=True)
x11.update_idletasks()
assert 'Botones y macros' in pestanas(x11), pestanas(x11)
x11.click_kind.set('Clic izquierdo')
x11._macro_insert_click()
assert len(x11.macro.actions) == 2
assert x11.macro.actions[0].code == 0xF1 and x11.macro.actions[0].down
assert x11.macro.actions[1].down is False
x11.macro_view.selection_set('0')
x11._macro_delay(10); x11._macro_delay(10)
assert x11.macro.actions[0].delay_ms == 40
x11._macro_delay(0)
assert x11.macro.actions[0].delay_ms == 10
from x11 import device as xdev
x11.button_changes[8] = xdev.ButtonSlot(0x12, 0, 3)
x11._refresh_slots()
assert x11.slot_boxes[8].get() == 'Macro #3', x11.slot_boxes[8].get()
assert x11.worker.mouse is None
assert x11._busy == 0
assert x11._estado == 'sin conectar', x11._estado
x11._job(lambda mouse: mouse.read_dpi(), silent=True)
import time as _t
_deadline = _t.time() + 6
while _t.time() < _deadline and x11._busy:
    x11.update(); _t.sleep(0.05)
assert x11._busy == 0, 'el trabajo nunca terminó'
assert 'No encontré' in x11.status.get(), x11.status.get()
root.destroy()
print('X11 OK')
"""


@unittest.skipIf(not shutil.which("Xvfb"), "necesita Xvfb (o Windows)")
class GuiSmoke(unittest.TestCase):
    def test_la_ventana_del_mouse(self):
        display = ":77"
        xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "1280x900x24"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        env = dict(os.environ, DISPLAY=display)
        try:
            import time
            time.sleep(1.5)
            out = subprocess.run([sys.executable, "-c", SMOKE], env=env,
                                 capture_output=True, text=True, timeout=180,
                                 cwd=os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
        finally:
            xvfb.terminate()
        self.assertEqual(out.returncode, 0,
                         msg=out.stdout[-2000:] + out.stderr[-3000:])
        self.assertIn("X11 OK", out.stdout)


if __name__ == "__main__":
    unittest.main()
