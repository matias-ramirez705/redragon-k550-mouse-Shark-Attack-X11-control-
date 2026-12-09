"""Capturar teclas distinguiendo el AltGr del Ctrl sintético de Windows.

En teclados con AltGr (latinoamericano, español…) Windows avisa de DOS
teclas cuando lo pulsas: primero un Ctrl izq. de mentira y enseguida el
Alt der. Así, en las ventanas que capturan teclas (la base del disparador,
las identificadoras, «Cambiar tecla»…), al apretar AltGr quedaba «Ctrl».

La cura es esperar un momento: si tras un Ctrl izq. llega Alt der.
enseguida, era un AltGr (el Ctrl no se cuenta); si no llega nada en ese
rato, era un Ctrl de verdad.
"""
from __future__ import annotations

CTRL = "Control_L"                     # el Ctrl izq. que acompaña al AltGr
ALTGR = ("Alt_R", "ISO_Level3_Shift", "Mode_switch")
RETARDO_MS = 90                        # margen para que llegue el Alt der.


class CazaTeclas:
    """Pasa los ``<KeyPress>`` de una ventana por :meth:`tecla` y acepta las
    teclas una a una, en orden, llamando ``aceptar(keysym, keycode)``.

    El Ctrl izq. no se acepta al momento: se espera ``RETARDO_MS`` por si
    venga el AltGr detrás. ``programar(retardo_ms, funcion)`` y
    ``cancelar(id)`` son el ``after``/``after_cancel`` de Tk (van inyectados
    para poder probar esto sin pantalla).
    """

    def __init__(self, aceptar, programar, cancelar, retardo_ms=RETARDO_MS):
        self._aceptar = aceptar
        self._programar = programar
        self._cancelar = cancelar
        self._retardo = retardo_ms
        self._pendiente = None        # (keysym, keycode) del Ctrl en espera
        self._timer = None             # id del after pendiente, si hay uno

    def tecla(self, keysym, keycode):
        """Un ``<KeyPress>`` (uno por vez; el que venga mientras se decide
        un Ctrl se procesa después, en su orden)."""
        if keysym in ALTGR:
            if self._pendiente is not None:   # el Ctrl era el sintético
                self._pendiente = None
                self._soltar_timer()
            self._aceptar(keysym, keycode)
            return
        if keysym == CTRL:
            if self._pendiente is None:       # a ver si viene el AltGr…
                self._pendiente = (keysym, keycode)
                self._timer = self._programar(self._retardo, self.expira)
            return
        if self._pendiente is not None:       # otra tecla: el Ctrl era de verdad
            self.expira()
        self._aceptar(keysym, keycode)

    def expira(self):
        """El retardo acabó sin AltGr: aceptar el Ctrl que esperaba."""
        if self._pendiente is None:
            return
        self._soltar_timer()
        keysym, keycode = self._pendiente
        self._pendiente = None
        self._aceptar(keysym, keycode)

    def cerrar(self):
        """La ventana se cierra: tirar el Ctrl pendiente sin aceptarlo."""
        self._soltar_timer()
        self._pendiente = None

    def _soltar_timer(self):
        if self._timer is not None:
            self._cancelar(self._timer)
            self._timer = None
