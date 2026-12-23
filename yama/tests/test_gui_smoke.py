"""Smoke test de la interfaz del teclado con pantalla virtual (sin hardware).

Arranca su propio Xvfb, construye la ventana del teclado y prueba la lógica
nueva: paleta guardada, selección de teclas con clic derecho y «Brillo
tecla», secciones con degradado, acciones del software (programas, bucles
y textos en las teclas G), perfiles con programa y su cola de carga, además
de lo de siempre (macros, nombres de efectos, diseños) y la casilla «Iniciar
con Windows». Si no hay Xvfb disponible, se salta.
"""
import os
import shutil
import subprocess
import sys
import unittest

SMOKE = r"""
import contextlib, os, tempfile, time

# Todo el estado del programa (efectos, acciones, perfiles) en una carpeta
# temporal: la prueba no toca al usuario.
os.environ["APPDATA"] = tempfile.mkdtemp()

import tkinter as tk
import tkinter.messagebox as messagebox
from tkinter import ttk
from yama import acciones as yacc, appprofiles, disenos as ydis
from yama import device as ydev
from yama import effects as yeffects
from yama import layout as ylayout
from yama import macros as mc
from yama import theme as ytheme
from yama import vigia as yvigia
from yama.app import App


def pestanas(widget):
    for w in widget.winfo_children():
        if isinstance(w, ttk.Notebook):
            return [w.tab(t, 'text').strip() for t in w.tabs()]
    return []


# un teclado de mentira: registra lo que le escriben
class FakeKB:
    def __init__(self):
        self.activo = 0
        self.lighting = [dict(mode=6, brightness=4, speed=3, direction=0,
                              random=0, color=(255, 0, 0)) for _ in range(3)]
        self.colors = [[(0, 0, 0)] * ydev.LED_COUNT for _ in range(3)]
        self.keymaps = [bytearray(b"\x00" * 0x1B0) for _ in range(3)]
        self.blob = b""
        self.set_active = []

    def read_active_profile(self):
        return self.activo

    def set_active_profile(self, p):
        self.activo = p
        self.set_active.append(p)

    def read_lighting(self, p):
        return dict(self.lighting[p])

    def write_lighting(self, p, **kw):
        self.lighting[p] = dict(kw)

    def read_colors(self, p):
        return list(self.colors[p])

    def write_colors(self, p, colores):
        self.colors[p] = list(colores)

    def read_keymap(self, p):
        return bytes(self.keymaps[p])

    def write_keymap_entries(self, p, entries):
        for idx, entry in entries.items():
            self.keymaps[p][idx * 3:idx * 3 + 3] = entry

    def read_macro_limit(self):
        return 3072

    def read_macros_blob(self):
        return self.blob

    def write_macros_blob(self, blob):
        self.blob = blob

    def dump(self):
        return {"format": "yama-control/1"}


fake = FakeKB()
root = tk.Tk()
app = App(root)
app.pack(fill="both", expand=True)


def _wk(action, done_msg=None, silent=False, parent=None):
    # como el with_keyboard de verdad, pero con el teclado de mentira
    res = action(fake)
    if done_msg:
        app.status.set(done_msg)
    return res if res is not None else True


app.with_keyboard = _wk
app.update_idletasks()

# --- pestañas: «Por programa» se fundió con «Perfiles» ---
tabs = pestanas(app)
assert 'Iluminación' in tabs and 'Macros G1–G12' in tabs, tabs
assert 'Perfiles' in tabs and 'Respaldo' in tabs, tabs
assert 'Por programa' not in tabs, tabs

lt = app.lighting_tab
from yama import paleta as ypal

# --- paleta de colores guardados (la fila nueva de 8) ---
assert len(lt.paleta_buttons) == 8
assert all(c is None for c in lt.paleta)
lt.set_brush((12, 34, 56))
lt._usar_paleta(0)                       # clic en vacía: guarda el pincel
assert lt.paleta[0] == (12, 34, 56), lt.paleta[0]
assert ypal.cargar()[0] == (12, 34, 56)
lt.set_brush((1, 2, 3))
lt._usar_paleta(0)                       # clic en llena: la usa
assert lt.brush == (12, 34, 56)
lt._borrar_paleta(0)                     # clic derecho: la vacía
assert lt.paleta[0] is None and ypal.cargar()[0] is None

# --- selección de teclas (clic derecho) y «Brillo tecla» ---
lt.mode_box.set(yeffects.BY_CODE[20].name)        # Personalizado
lt._update_controls()
app.colors[0][0] = (200, 100, 50)
lt.seleccionar([0])
assert lt.sel_keys == {0} and lt.kb_view.selection == {0}
assert str(lt.key_bright_scale.state()) != ('disabled',)
lt._brillo_tecla_moved(50)               # mitad: negro → el color de la tecla
assert lt.current_colors()[0] == (100, 50, 25), lt.current_colors()[0]
lt._brillo_tecla_moved(0)                # a cero: apagada (mismo arrastre)
assert lt.current_colors()[0] == (0, 0, 0)
lt._brillo_tecla_soltado()
lt.undo()                                # un paso de Deshacer por arrastre
assert lt.current_colors()[0] == (200, 100, 50), lt.current_colors()[0]
lt.seleccionar([1, 2], ctrl=True)         # Ctrl+clic derecho suma
assert lt.sel_keys == {0, 1, 2}
lt.seleccionar_arrastre([3])              # arrastrar con el derecho suma
assert lt.sel_keys == {0, 1, 2, 3}
lt.seleccionar([9], ctrl=True)            # Ctrl suma la 9
assert 9 in lt.sel_keys and 0 in lt.sel_keys
lt.seleccionar([0], ctrl=True)            # Ctrl sobre una ya elegida la quita
assert 0 not in lt.sel_keys and 9 in lt.sel_keys

# --- gotero: herramienta nueva ---
lt.tool.set('gotero')
assert 'gotero' in str(lt.tool.get())
lt.current_colors()[9] = (10, 20, 30)
lt.set_brush(lt.current_colors()[9], remember=False)
assert lt.brush == (10, 20, 30)

# --- secciones: desplegable + borrar la elegida ---
app.secciones[0] = None
lt._set_sections([{'nombre': 'WASD', 'efecto': 'fijo', 'color': (255, 0, 0),
                   'color2': (0, 0, 255), 'teclas': [44, 64, 65, 66]},
                  {'resto': True, 'nombre': 'Resto del teclado', 'efecto': 'apagado'}])
assert lt.section_box.get() == 'WASD'
assert app.secciones[0][0]['efecto'] == 'fijo'
assert app.colors[0][44] == (255, 0, 0)
lt._borrar_seccion()                     # borrar la del desplegable
assert app.secciones[0] is None          # sin propias no queda nada
assert lt.section_box.get().startswith('(sin')

# el editor de secciones: color o degradado, sin efectos ni velocidad
lt._open_sections()
def buscar_dlg(widget, titulo):
    for c in widget.winfo_children():
        if isinstance(c, tk.Toplevel) and c.title().startswith(titulo):
            return c
        r = buscar_dlg(c, titulo)
        if r is not None:
            return r
    return None


def buscar_widgets(widget, clase):
    # todos los widgets de esa clase, en orden de creación
    hallados = []
    for c in widget.winfo_children():
        if isinstance(c, clase):
            hallados.append(c)
        hallados += buscar_widgets(c, clase)
    return hallados


def boton_de(widget, texto):
    for b in buscar_widgets(widget, ttk.Button):
        if b.cget('text') == texto:
            return b
    return None
dlg = buscar_dlg(root, 'Secciones') or buscar_dlg(app, 'Secciones')
assert dlg is not None, 'no abrió el editor de secciones'
assert not hasattr(dlg, 'velocidad') and not hasattr(dlg, 'efecto_var')
dlg._suma_grupo([44, 64, 65, 66])            # WASD
dlg.degradado.set(True)
dlg._cambia()
dlg._elige(1)                               # el resto del teclado
dlg.degradado.set(False)
dlg._cambia()
dlg._guardar()
assert app.secciones[0][0]['efecto'] == 'degradado'
assert lt.current_effect().code == 20       # Personalizado
from yama import secciones as ysec
assert app.colors[0] == ysec.snapshot(app.secciones[0])
assert app.colors[0] == ysec.renderizar(1.2, app.secciones[0])   # estática

# --- degradado ENTRE las secciones elegidas (2 o más) ---
tres = ysec.degradado_entre([{'nombre': 'a', 'teclas': [1]},
                             {'nombre': 'b', 'teclas': [2]},
                             {'nombre': 'c', 'teclas': [3]}], (0, 0, 0), (90, 0, 0))
assert tres[0]['color'] == (0, 0, 0) and tres[1]['color'] == (45, 0, 0)
assert tres[2]['color'] == (90, 0, 0), tres[2]['color']
assert ysec.degradado_entre([{'nombre': 'sola'}], (0, 0, 0), (0, 0, 0)) is None

lt._open_sections()
dlg = buscar_dlg(root, 'Secciones de teclas') or buscar_dlg(app, 'Secciones de teclas')
assert dlg is not None, 'no reabrió el editor de secciones'
wasd = dlg.trabajo[0]['nombre']               # la que ya estaba (teclas WASD)
dlg._nueva()                                  # una sección nueva al principio
nueva = dlg.trabajo[0]['nombre']
dlg._suma_grupo([0, 1, 2, 3])                 # con teclas propias
dlg.lista.selection_clear(0, 'end')
dlg.lista.selection_set(0, 1)
dlg._aplicar_degradado([0, 1], (255, 0, 0), (0, 0, 255))
assert dlg.trabajo[0]['color'] == (255, 0, 0), dlg.trabajo[0]['color']
assert dlg.trabajo[1]['color'] == (0, 0, 255), dlg.trabajo[1]['color']
assert len(dlg.lista.curselection()) == 2     # quedaron elegidas las dos
# con una sola elegida, avisa y no abre nada
dlg.lista.selection_clear(0, 'end')
dlg.lista.selection_set(1)
dlg._degradado_entre()
assert 'dos o m' in dlg.pista.cget('text'), dlg.pista.cget('text')
# con las dos elegidas: el diálogo aplica los colores elegidos
dlg.lista.selection_set(0)
dlg._degradado_entre()
win = buscar_dlg(root, 'Degradado entre') or buscar_dlg(app, 'Degradado entre')
assert win is not None, 'no abrió el diálogo del degradado'
boton_de(win, 'Degradar').invoke()
assert dlg.trabajo[0]['color'] == (255, 0, 0)   # los colores que ya tenían
assert dlg.trabajo[1]['color'] == (0, 0, 255)
dlg._guardar()

# --- «Cargar»: pintar la sección en la VISTA (sin tocar el teclado) ---
app.colors[0] = [(0, 0, 0)] * ydev.LED_COUNT
fake.lighting[0] = dict(fake.lighting[0], mode=6)   # para ver que NO se escribe
lt.section_box.set(nueva)
lt._seccion_elegida()                       # elegirla en el desplegable
assert lt.sel_keys == set(range(4)), lt.sel_keys    # demarca sus teclas
assert 'demarcadas' in app.status.get(), app.status.get()
lt._cargar_seccion()
assert lt.current_effect().code == 20
assert fake.lighting[0]['mode'] == 6         # el teclado NO se escribió
for led in (0, 1, 2, 3):
    assert app.colors[0][led] == (255, 0, 0), (led, app.colors[0][led])
assert app.colors[0][44] == (0, 0, 0)        # lo demás no se tocó
lt.section_box.set(wasd)
lt._cargar_seccion()
azul = app.colors[0][44]
assert azul[0] == 0 and azul[2] == 255 and 0 <= azul[1] <= 80, azul
assert app.colors[0][0] == (255, 0, 0)       # lo de la otra sección sigue
assert 'solo la vista' in app.status.get(), app.status.get()
# el que escribe de verdad es «Aplicar al teclado»
lt.apply()
assert fake.lighting[0]['mode'] == 20        # ahora sí se escribió

# --- degradado del pincel: cuadros con «+», hasta 8, sin el color del pincel ---
lt.degradado = [(255, 0, 0), (0, 0, 255)]
assert lt.color_del_degradado(0.0) == (255, 0, 0)
assert lt.color_del_degradado(0.5) == (127, 0, 127)
assert lt.color_del_degradado(1.0) == (0, 0, 255)
lt._mas_grad()
assert len(lt.degradado) == 3 and lt.degradado[2] == (255, 255, 255)
while len(lt.degradado) < 8:
    lt._mas_grad()
lt._mas_grad()
assert len(lt.degradado) == 8                # tope de casillas
lt._quitar_grad(7)
assert len(lt.degradado) == 7
for _ in range(5):
    lt._quitar_grad(0)
assert len(lt.degradado) == 2                # mínimo dos colores
lt.degradado = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
assert lt.color_del_degradado(0.0) == (255, 0, 0)
assert lt.color_del_degradado(0.25) == (127, 127, 0)
assert lt.color_del_degradado(0.5) == (0, 255, 0)
assert lt.color_del_degradado(0.75) == (0, 127, 127)
assert lt.color_del_degradado(1.0) == (0, 0, 255)
lt._gradient(0)                               # horizontal sobre todo el teclado
primera = min(ylayout.KEYS, key=lambda k: k[1])
ultima = max(ylayout.KEYS, key=lambda k: k[1] + k[3])
assert app.colors[0][primera[5][0]] == lt.color_del_degradado(
    (primera[1] + primera[3] / 2) / ylayout.WIDTH_UNITS)
assert app.colors[0][ultima[5][0]] == lt.color_del_degradado(
    (ultima[1] + ultima[3] / 2) / ylayout.WIDTH_UNITS)
usados = {tuple(app.colors[0][k[5][0]]) for k in ylayout.KEYS}
assert len(usados) > 4                        # varios tonos entre los cuadros
lt.set_brush((0, 255, 255), remember=False)  # el color del pincel no manda
assert (0, 255, 255) not in usados, 'el pincel no entra en el degradado'

# --- macros: lista y eventos (como siempre) ---
app.macros.append(mc.Macro('Saludo'))
app.macros.append(mc.Macro('Prueba', [mc.Event(False, 0x05, True, 20),
                                     mc.Event(False, 0x05, False, 20)]))
app._refresh_macro_list()
app.macros[0].events = []
app._show_macro()
orig = app._ask_key
app._ask_key = lambda: (False, 0x04)
app._insert_key(); app._insert_key()
app._ask_key = orig
assert len(app.macros[0].events) == 4
app._select_rows([0, 1])
app._bump_delay(10); app._bump_delay(10)
assert app.macros[0].events[0].delay_ms == 40, app.macros[0].events[0].delay_ms
app._bump_delay(0)
assert app.macros[0].events[0].delay_ms == 10

# --- «Insertar botón…»: clics del mouse dentro de la macro ---
# (el update() de abajo dispara los after pendientes, entre ellos el
# _startup de la app: que no lea el teclado y vacíe las macros de la prueba)
app.load_all = lambda silent=False: None
assert len(yacc.combos_marca()) == 5
app._insert_mouse_button()
dlg = buscar_dlg(root, 'Insertar botón') or buscar_dlg(app, 'Insertar botón')
assert dlg is not None, 'no abrió el diálogo de insertar botón'
boton_de(dlg, 'Derecho').invoke()
assert len(app.macros[0].events) == 12, len(app.macros[0].events)   # 4 + 8 del clic
filas = [app.events_view.item(str(i), 'values')[1] for i in range(12)]
assert filas[2].startswith('Clic Derecho (1/8)'), filas[2]
assert filas[9] == 'Clic Derecho (8/8)', filas[9]
# borrar una sola fila del clic lo borra entero
app._select_rows([4])
app._delete_event()
assert len(app.macros[0].events) == 4, len(app.macros[0].events)

# grabar con AltGr: el Ctrl izq. de mentira de Windows no queda en la macro
import types as _types
def ev_tk(keysym, tipo):
    return _types.SimpleNamespace(keysym=keysym, keycode=0, type=tipo)
app._new_macro()
app._toggle_record()
app._rec_key(ev_tk('Control_L', tk.EventType.KeyPress))
app._rec_key(ev_tk('Alt_R', tk.EventType.KeyPress))
app._rec_key(ev_tk('Alt_R', tk.EventType.KeyRelease))
app._rec_key(ev_tk('Control_L', tk.EventType.KeyRelease))
app._toggle_record()
pares = [(e.is_modifier, e.code, e.down) for e in app.macros[-1].events]
assert pares == [(True, mc.MOD_RALT, True), (True, mc.MOD_RALT, False)], pares
app.macros.pop()                        # fuera la macro de esta prueba
app._refresh_macro_list(select=0)

# el gancho avisa el clic y el programa aprieta el botón de verdad
clics = []
yvigia.pulsar_mouse = lambda b, abajo: clics.append((b, abajo))
app._cola.put(('clic', 'izq'))
app._poll_eventos()
assert clics == [('izq', True)], clics
time.sleep(0.06)
app.update()
assert clics == [('izq', True), ('izq', False)], clics
app._clic_de_macro('x2')
assert clics[-1] == ('x2', True)
time.sleep(0.06)
app.update()
assert clics[-1] == ('x2', False)

# sin leer las macros del teclado y con la lista vacía, no se escribe nada:
# es lo que borraba las macros del usuario (quedaban «de fábrica»)
_guardadas = app.macros
app.macros = []
app._macros_leidas = False
try:
    app._escribir_macros(fake)
    raise AssertionError('debía negarse a escribir sin haber leído')
except ValueError as e:
    assert 'Leer del teclado' in str(e), e
assert fake.blob == b'', fake.blob      # el teclado no se tocó
# ni aunque haya macros nuevas hechas a ciegas: guardar sin haber leído
# reemplazaba TODAS las macros del teclado (el otro «me las reinicia»)
app.macros = [mc.Macro('Nueva', [mc.Event(False, 0x06, True, 20),
                                  mc.Event(False, 0x06, False, 20)])]
try:
    app._escribir_macros(fake)
    raise AssertionError('tampoco debía escribir macros nuevas sin leer')
except ValueError:
    pass
assert fake.blob == b'', fake.blob      # el teclado sigue sin tocarse
app.macros = []
app._macros_leidas = True               # leídas (aunque sea vacías): sí se puede
app._escribir_macros(fake)
assert fake.blob and 'Macro' not in str(fake.blob), fake.blob
app.macros = _guardadas
app._macros_leidas = False              # como estaba: sin leer
fake.blob = b''

# --- acciones del software: abrir un programa y un bucle en las teclas G ---
assert app.accion_list is not None and app.base_lbl.cget('text')
steam = yacc.Acciones.sanitize({
    'tipo': 'programa', 'nombre': 'Steam', 'ruta': 'C:/Steam/steam.exe',
    'teclas': [yacc.tecla_por_defecto(False, 0x16, 83, 'S')]})
click = yacc.Acciones.sanitize({
    'tipo': 'bucle', 'nombre': 'Click loco', 'mouse': 'izq', 'intervalo': 80,
    'teclas': [yacc.tecla_por_defecto(False, 0x07, 89, 'X')]})
app.acciones.items = [steam, click]
app.acciones.asignar(0, 10, steam)
app.acciones.asignar(0, 5, click)
app.acciones.save()
app._refresh_acciones()
assert app.accion_list.get(0).startswith('Abrir: Steam')
assert app.accion_list.get(1).startswith('Bucle: Click loco')
assert app.base_lbl.cget('text').count('+') == 2, app.base_lbl.cget('text')

# el combobox de la tecla G muestra las acciones
app._profile_changed()
valores = list(app.g_boxes[10].cget('values'))
assert 'Abrir: Steam' in valores and 'Bucle: Click loco' in valores, valores
assert 'Abrir programa…' in valores and 'Repetir en bucle…' in valores
app.g_boxes[10].set('1. Saludo')
app._set_assignment(10)                # macro normal: quita la acción
assert app.assign[0][10] == 0 and app.acciones.asignada(0, 10) is None
app.g_boxes[10].set('Abrir: Steam')
app._set_assignment(10)                # la acción: referencia guardada
assert app.assign[0][10] == 'accion:' + steam['id']
assert app.g_boxes[10].get() == 'Abrir: Steam'

# leer del teclado: las macros de disparo se separan y se recolocan índices
blob = mc.encode_blob(app.macros + [app.acciones.macro_de(steam),
                                     app.acciones.macro_de(click)])
app.macros = mc.decode_blob(blob)
app._macros_leidas = True              # (como si se hubiera pulsado «Leer»)
app.assign[0][10] = 2                  # apuntaba a «Abrir: Steam»
app.assign[0][5] = 3                   # apuntaba a «Bucle: Click loco»
app._separar_macros_de_accion()
assert [m.name for m in app.macros] == ['Saludo', 'Prueba']
assert app.assign[0][10] == 'accion:' + steam['id']
assert app.assign[0][5] == 'accion:' + click['id']

# guardar en el teclado: la tecla G apunta a la macro de disparo generada
app._macros_sucias = True
app.save_macros()
blob = mc.decode_blob(fake.blob)
assert [m.name for m in blob] == ['Saludo', 'Prueba', 'Abrir: Steam', 'Bucle: Click loco']
idx_g10 = ylayout.G_KEY_INDEX[10]
assert fake.keymaps[0][idx_g10 * 3:idx_g10 * 3 + 3] == bytes((5, 1, 2))
idx_g5 = ylayout.G_KEY_INDEX[5]
assert fake.keymaps[0][idx_g5 * 3:idx_g5 * 3 + 3] == bytes((5, 1, 3))

# el bucle se activa y se detiene con el mismo disparo
app._combo_detectado(click['id'])
assert click['id'] in app._bucles
assert 'Click loco' in app.status.get()
app.update()                            # deja correr una vuelta (Linux: no-op)
app._combo_detectado(click['id'])
assert click['id'] not in app._bucles

# --- «Programa…» y «Bucle…» reventaban al abrirse (fallos reportados) ---
fallos = []
root.report_callback_exception = lambda t, v, tb: fallos.append(f"{t.__name__}: {v}")
app._dialogo_programa()
dlg = buscar_dlg(root, 'Programa nuevo') or buscar_dlg(app, 'Programa nuevo')
assert dlg is not None, 'no abrió el diálogo de «Programa…»'
dlg.destroy()
app._dialogo_bucle()
dlg = buscar_dlg(root, 'Bucle nuevo') or buscar_dlg(app, 'Bucle nuevo')
assert dlg is not None, 'no abrió el diálogo de «Bucle…»'
for rb in buscar_widgets(dlg, ttk.Radiobutton):   # el botón del mouse limpiaba la tecla
    rb.invoke()
assert not fallos, fallos
dlg.destroy()

# --- acción «Texto…»: escribe solo si su programa está corriendo ---
clave = yacc.Acciones.sanitize({
    'tipo': 'texto', 'nombre': 'Clave', 'programa': 'KeePass.EXE',
    'texto': 's3cr3t0', 'teclas': [yacc.tecla_por_defecto(False, 0x25, 76, 'L')]})
assert clave['programa'] == 'keepass.exe', clave['programa']
app.acciones.items.append(clave)
app._refresh_acciones()
fila_clave = app.accion_list.get(2)
assert fila_clave.startswith('Texto: Clave'), fila_clave
assert 's3cr3t0' not in fila_clave, fila_clave      # el texto no se muestra
app.g_boxes[1].set('Texto: Clave')                   # asignable como las demás
app._set_assignment(1)
assert app.assign[0][1] == 'accion:' + clave['id']
app.g_boxes[1].set('De fábrica')
app._set_assignment(1)                              # y se quita igual
assert app.assign[0][1] is None

escritos = []
yvigia.escribir_texto = lambda t: escritos.append(t)
procesos_de_veras = yvigia.procesos_corriendo
try:
    yvigia.procesos_corriendo = lambda: set()       # KeePass no está corriendo
    app._combo_detectado(clave['id'])
    assert escritos == []
    assert 'no está corriendo' in app.status.get(), app.status.get()
    yvigia.procesos_corriendo = lambda: {'keepass.exe', 'explorer.exe'}
    app._combo_detectado(clave['id'])
    assert escritos == ['s3cr3t0'], escritos
    assert 'escrito' in app.status.get(), app.status.get()
finally:
    yvigia.procesos_corriendo = procesos_de_veras
app.acciones.items = [a for a in app.acciones.items if a['id'] != clave['id']]
app._refresh_acciones()

# el diálogo de «Texto…» abre (nueva y editando) sin reventar
app._dialogo_texto()
dlg = buscar_dlg(root, 'Texto nuevo') or buscar_dlg(app, 'Texto nuevo')
assert dlg is not None, 'no abrió el diálogo de «Texto…»'
entradas = buscar_widgets(dlg, ttk.Entry)
assert len(entradas) == 3, len(entradas)         # nombre, programa y texto
assert entradas[2].cget('show') == '\u2022'      # el texto queda oculto
dlg.destroy()
app._dialogo_texto(accion=clave)
dlg = buscar_dlg(root, 'Editar texto') or buscar_dlg(app, 'Editar texto')
assert dlg is not None, 'no abrió el diálogo de edición de «Texto…»'
assert not fallos, fallos
dlg.destroy()

# --- borrar una macro vacía no revienta con acciones en las G ---
# (fallos reportados: TypeError «'>' entre str e int» al borrarla y luego
# IndexError al clicar de nuevo la macro borrada en la lista guardada)
app._new_macro(); app._new_macro()        # dos vacías: «Macro 1» y «Macro 2»
app.assign[0][2] = 2                      # G3 → «Macro 1», la que se borra
app.assign[0][3] = 3                      # G4 → «Macro 2», la de detrás
app.macro_list.selection_set(2)
_preguntar = messagebox.askyesno
messagebox.askyesno = lambda *a, **k: True
try:
    app._delete_macro()                   # borrar la vacía «Macro 1»
finally:
    messagebox.askyesno = _preguntar
assert [m.name for m in app.macros] == ['Saludo', 'Prueba', 'Macro 2']
assert app.assign[0][2] is None           # G3 apuntaba a la borrada
assert app.assign[0][3] == 2              # G4: la de detrás se corre un lugar
assert app.assign[0][10] == 'accion:' + steam['id']   # la acción, intacta
assert app.macro_list.get(0, 'end') == ('Saludo', 'Prueba', 'Macro 2')
assert app.macro_list.curselection() == (1,)          # lista y datos a la par

# y si la selección quedara caducada (macro ya borrada), sin IndexError
_guardadas = app.macros
app.macros = _guardadas[:1]               # como si la lista no se refrescó
assert app._current_macro() == (None, None)
app._show_macro()                         # pintar la pestaña no revienta
app.macros = _guardadas
app._refresh_macro_list(select=0)

# --- las macros normales de las G se escriben de verdad en el teclado ---
# (fallos reportados: «me reinicia de fábrica las teclas macros» y «no se
# aplica la macro en G12»: las claves de self.assign se buscaban como texto
# y siempre salía la entrada de fábrica)
app.macros[2].events = [mc.Event(False, 0x06, True, 20),
                       mc.Event(False, 0x06, False, 20)]   # «Macro 2» con algo
app.assign[0][12] = 1                     # G12 → «Prueba»
app._macros_sucias = True
app.save_macros()
blob2 = mc.decode_blob(fake.blob)
assert [m.name for m in blob2] == ['Saludo', 'Prueba', 'Macro 2',
                                   'Abrir: Steam', 'Bucle: Click loco'], \
    [m.name for m in blob2]
i12 = ylayout.G_KEY_INDEX[12]
assert fake.keymaps[0][i12 * 3:i12 * 3 + 3] == bytes((5, 1, 1)), \
    fake.keymaps[0][i12 * 3:i12 * 3 + 3]         # G12 → macro 1 («Prueba»)
i3 = ylayout.G_KEY_INDEX[3]
assert fake.keymaps[0][i3 * 3:i3 * 3 + 3] == bytes((5, 1, 2)), \
    fake.keymaps[0][i3 * 3:i3 * 3 + 3]           # G3 → macro 2 («Macro 2»)
i4 = ylayout.G_KEY_INDEX[4]
assert fake.keymaps[0][i4 * 3:i4 * 3 + 3] == bytes((6, 0x15, 0x15)), \
    fake.keymaps[0][i4 * 3:i4 * 3 + 3]           # G4 sin nada: de fábrica

# «Leer del teclado» ya no salta a la marca clavada del teclado (el byte
# 0x11 no cambia al cambiar de perfil con las teclas del teclado)
fake.blob = mc.encode_blob(app.macros + [app.acciones.macro_de(steam),
                                         app.acciones.macro_de(click)])
fake.activo = 2                          # la marca del teclado: P3
app.profile.set(0)                       # el usuario edita P1
App.load_all(app)
assert app.profile.get() == 0            # sigue editando P1: no saltó
assert 'marca' in app.status.get(), app.status.get()
assert [m.name for m in app.macros] == ['Saludo', 'Prueba', 'Macro 2']
assert app.assign[0][12] == 1            # G12 → «Prueba», vuelta del teclado
assert app.assign[0][3] == 2             # G3 → «Macro 2», vuelta del teclado
assert app.assign[0][10] == 'accion:' + steam['id']
assert app.assign[0][5] == 'accion:' + click['id']

# --- teclas base: 1, 2 o 3 (una vacía no se usa) ---
app._dialogo_base()
dlg = buscar_dlg(root, 'Teclas base') or buscar_dlg(app, 'Teclas base')
assert dlg is not None, 'no abrió el diálogo de teclas base'
boton_de(dlg, 'Vaciar').invoke()              # la primera queda sin usar
assert len(app.acciones.base) == 3             # sin aceptar, nada cambia
boton_de(dlg, 'Listo').invoke()                # aceptar con las otras dos
assert len(app.acciones.base) == 2, app.acciones.base
assert app.base_lbl.cget('text').count('+') == 1, app.base_lbl.cget('text')
# sin ninguna no deja: avisa y se queda abierto
app._dialogo_base()
dlg = buscar_dlg(root, 'Teclas base')
for b in [b for b in buscar_widgets(dlg, ttk.Button) if b.cget('text') == 'Vaciar']:
    b.invoke()
boton_de(dlg, 'Listo').invoke()
assert len(app.acciones.base) == 2             # rechazado: sigue con dos
assert dlg.winfo_exists(), 'no debía cerrarse sin ninguna tecla'
dlg.destroy()
app.acciones.base = yacc.base_por_defecto()    # de vuelta a las tres
app.acciones.save()
app._refresh_acciones()

# --- perfiles con nombre y su programa ---
creado = app.perfiles.upsert('The Finals', {**app._editor_snapshot(),
                                            'programa': 'thefinals.exe', 'destino': 2})
app._refresh_profiles(select=creado)
app._rebuild_mapa()
assert app.profile_list.get(0).endswith(creado)
assert app.profile_list.get(0).startswith('● '), app.profile_list.get(0)
assert app.prog_lbl.cget('text') == 'thefinals.exe'
assert app.destino_box.get() == 'P3'
assert app.apply_target.get() == 'P3'
assert app.motor.vigilar() == {'thefinals.exe'}, app.motor.vigilar()

app.profile_editor.bright.set(1)
app.profile_editor._changed()
assert app.profile_editor.is_dirty()
app._profile_save()
assert app.perfiles.get(creado)['luces']['brightness'] == 1
assert not app.profile_editor.is_dirty()

# el programa arranca: su perfil se carga en P3 y el teclado cambia a P3
# (antes, aplicar el perfil volvía DE FÁBRICA las G que el perfil no define:
# otra forma de «se me reinician las teclas G»)
i2 = ylayout.G_KEY_INDEX[2]
fake.keymaps[2][i2 * 3:i2 * 3 + 3] = bytes((5, 1, 0))   # G2 de P3 con macro
fake.activo = 0
app._programa_inicio('thefinals.exe')
assert app.motor.dueno == 'thefinals.exe'
assert fake.activo == 2 and app.profile.get() == 2
assert fake.lighting[2]['brightness'] == 1
assert 'The Finals' in app.status.get()
assert fake.keymaps[2][i2 * 3:i2 * 3 + 3] == bytes((5, 1, 0)), \
    fake.keymaps[2][i2 * 3:i2 * 3 + 3]   # la G2 que el perfil no define: intacta
# minimizar o cambiar de ventana no toca nada (no hay evento de foco)

# otro programa con perfil: se queda en cola
app.perfiles.upsert('Steam grande', {**app._editor_snapshot(),
                                     'programa': 'steam.exe', 'destino': 1})
app._rebuild_mapa()
app._programa_inicio('steam.exe')
assert app.motor.cola == ['steam.exe'] and app.motor.dueno == 'thefinals.exe'
assert fake.activo == 2                  # no se movió

# se cierra el que mandaba: manda el de la cola
app._programa_fin('thefinals.exe')
assert app.motor.dueno == 'steam.exe'
assert fake.activo == 1 and app.profile.get() == 1
# se cierra el último sin «Al cerrarse»: no hace nada (queda donde está)
antes = dict(fake.lighting[1])
app._programa_fin('steam.exe')
assert app.motor.dueno is None
assert fake.activo == 1 and fake.lighting[1] == antes   # intacto
assert 'sin perfil de cierre' in app.status.get(), app.status.get()

# «Al cerrarse»: elegir el perfil que se aplica al cerrarse el programa
app._refresh_profiles(select='Steam grande')
assert app.cierre_box.get() == 'Nada'          # sin elegir: nada
app.cierre_box.set('The Finals')
app._cierre_changed()
assert app.perfiles.get('Steam grande')['al_cerrar'] == 'The Finals'
app._refresh_profiles(select='Steam grande')
assert app.cierre_box.get() == 'The Finals'    # el desplegable lo recuerda
# el propio perfil no se ofrece entre las opciones
assert 'Steam grande' not in list(app.cierre_box.cget('values'))
app._programa_inicio('steam.exe')
fake.lighting[2]['brightness'] = 4             # para ver que se escribe el cierre
app._programa_fin('steam.exe')
assert app.motor.dueno is None
assert fake.activo == 2 and fake.lighting[2]['brightness'] == 1   # «The Finals»
assert 'aplicado el perfil' in app.status.get(), app.status.get()

# los eventos llegan también por la cola del vigilante
app._cola.put(('inicio', 'thefinals.exe'))
fake.activo = 0
app._poll_eventos()
assert app.motor.dueno == 'thefinals.exe'
app._cola.put(('fin', 'thefinals.exe'))
app._poll_eventos()
assert app.motor.dueno is None and fake.activo == 2   # sin cierre: no se toca

# --- nombres de efectos ajustables ---
from yama.effect_namer import EffectNamer
namer = EffectNamer(app.lighting_tab)
namer._fill(select_code=0x11)
namer.name_var.set('Mi efecto')
namer._save()
assert yeffects.BY_CODE[0x11].name == 'Mi efecto'
assert 'Mi efecto' in app.lighting_tab.mode_box.cget('values')
assert 'Mi efecto' in app.profile_editor.mode_box.cget('values')
namer._restore()
assert yeffects.BY_CODE[0x11].name == 'Cambio lento de color'
namer.code_var.set('zz')
namer._test_manual()
namer.destroy()

# --- diseños en el editor de perfiles ---
ydis.guardar('Rojo total', {"mode": 20, "brightness": 4, "speed": 3, "direction": 0,
                            "random": 0, "color": [0, 255, 0]},
             [[255, 0, 0]] * ydev.LED_COUNT, [])
app.on_designs_changed()
assert 'Rojo total' in app.lighting_tab.design_box.cget('values')
assert 'Rojo total' in app.profile_editor.design_box.cget('values')
app.profile_editor.design_box.set('Rojo total')
app.profile_editor._apply_design()
d = app.profile_editor.get_data()
assert d['diseno'] == 'Rojo total' and d['luces']['mode'] == 20
assert d['colores'][0] == [255, 0, 0]
# pintar en su propia ventana sigue funcionando
app.profile_editor._open_painter()
p = app.profile_editor._painter
p.controller.paint([0, 1, 2])
p._done()
assert app.profile_editor.get_data()['colores'][0] == [255, 0, 0]
assert app.profile_editor.get_data()['diseno'] is None   # se retozó a mano

# el perfil con programa conserva su asignación al retocarlo
app.perfiles.update('The Finals', {**app.profile_editor.get_data(),
                                   'programa': 'thefinals.exe', 'destino': 2})
app._refresh_profiles(select='The Finals')
assert app.perfiles.get('The Finals')['programa'] == 'thefinals.exe'
assert app.perfiles.get('The Finals')['destino'] == 2
assert app.perfiles.get('The Finals')['diseno'] is None   # lo desvinculó pintar

# quitar el programa del perfil
app._profile_quitar_programa()
assert app.perfiles.get('The Finals')['programa'] is None
assert app.motor.vigilar() == {'steam.exe'}

# --- perfiles activables: la casilla «Activo» y la marca ●/○ ---
app.perfiles.upsert('Solo lujo', {**app._editor_snapshot(),
                                  'programa': 'lujo.exe', 'destino': 1,
                                  'activo': False})
app._refresh_profiles(select='Solo lujo')
app._rebuild_mapa()
assert 'lujo.exe' not in app.motor.vigilar()   # desactivado: no se vigila
fila = app.profile_list.get(app._filas.index('Solo lujo'))
assert fila.startswith('○ ') and fila.endswith('Solo lujo'), fila
app.perfil_activo_var.set(True)                # activarlo desde la casilla
app._perfil_activo_cambiado()
assert 'lujo.exe' in app.motor.vigilar()
fila = app.profile_list.get(app._filas.index('Solo lujo'))
assert fila.startswith('● '), fila
app.perfil_activo_var.set(False)               # y desactivarlo otra vez
app._perfil_activo_cambiado()
assert 'lujo.exe' not in app.motor.vigilar()
assert app.perfiles.get('Solo lujo')['activo'] is False
# «Guardar cambios» conserva el estado (no lo revive)
data = app.perfiles.get('Solo lujo')
app.perfiles.update('Solo lujo', {**data, 'programa': 'lujo.exe'})
app._profile_save()
assert app.perfiles.get('Solo lujo')['activo'] is False
assert 'lujo.exe' not in app.motor.vigilar()

# --- respaldo: abrir la carpeta ---
abiertas = []
ytheme.subprocess.Popen = lambda *a, **k: abiertas.append(a) or True
app._open_backup_dir()
assert abiertas and abiertas[0][0][1] == str(ytheme.APP_DIR), abiertas
assert 'Carpeta abierta' in app.status.get()

# el ajuste de la bandeja se guarda
app.bandeja_var.set(True)
app._bandeja_cambiada()
assert ytheme.cargar_ajustes().get('bandeja') is True
assert hasattr(yvigia, 'GanchoTeclado') and hasattr(yvigia, 'VigilaProcesos')

root.destroy()
print('YAMA OK')

# --- «Iniciar con Windows» se construye también aquí (fallo histórico) -----
# Esa casilla solo se armaba en Windows (if vigia.SOPORTADO), así que una
# errata en su comando reventaba en tu PC y nunca en las pruebas.
root3 = tk.Tk()
soportado_antes = yvigia.SOPORTADO
yvigia.SOPORTADO = True
try:
    app3 = App(root3)
    app3.pack(fill="both", expand=True)
    app3.update_idletasks()
    assert hasattr(app3, 'arranque_var'), 'no se construyó la casilla de arranque'
finally:
    yvigia.SOPORTADO = soportado_antes
# su comando existe y se puede llamar (en Linux no toca el registro)
app3.arranque_var.set(True)
app3._arranque_cambiada()
assert 'rranca' in app3.status.get(), app3.status.get()
app3.arranque_var.set(False)
app3._arranque_cambiada()
assert 'ya no arranca' in app3.status.get(), app3.status.get()
app3._gancho.parar()
app3._vigilante.parar()
root3.destroy()
print('ARRANQUE OK')
"""


@unittest.skipIf(not shutil.which("Xvfb"), "necesita Xvfb (o Windows)")
class GuiSmoke(unittest.TestCase):
    def test_la_ventana_del_teclado(self):
        display = ":78"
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
        self.assertIn("YAMA OK", out.stdout)
        self.assertIn("ARRANQUE OK", out.stdout)


if __name__ == "__main__":
    unittest.main()
