"""La captura de teclas del control del mouse, con el AltGr bien cazado.

El control del X11 pide teclas en sus diálogos de macros y botones; usa
``captura.CazaTeclas`` (la copia que viaja con la carpeta del mouse, la
misma idea que en el teclado): en teclados con AltGr, Windows avisa de un
Ctrl izq. de mentira junto al Alt der. y hay que dejarlo pasar para no
capturar «Ctrl» en vez del AltGr.
"""
import unittest

from x11 import captura
from x11 import macros as mc


class ProgramadorDeMentira:
    """El ``after``/``after_cancel`` de Tk a mano: guarda lo pendiente."""

    def __init__(self):
        self.pendientes = []      # [(retardo, función)] o None si se canceló
        self.corridos = 0

    def programar(self, retardo, fn):
        self.pendientes.append((retardo, fn))
        return len(self.pendientes)          # el id que devuelve after

    def cancelar(self, id_):
        self.pendientes[id_ - 1] = None

    def expira(self):
        for i, pend in enumerate(self.pendientes):
            if pend is not None:
                self.pendientes[i] = None
                self.corridos += 1
                pend[1]()
                return


class CazaAltGr(unittest.TestCase):
    def _caza(self):
        aceptadas = []
        reloj = ProgramadorDeMentira()
        caza = captura.CazaTeclas(lambda ks, kc: aceptadas.append((ks, kc)),
                                  reloj.programar, reloj.cancelar)
        return caza, aceptadas, reloj

    def test_altgr_no_pasa_por_ctrl(self):
        """Windows manda Ctrl izq. y Alt der. juntos: queda solo el AltGr."""
        caza, aceptadas, reloj = self._caza()
        caza.tecla("Control_L", 162)
        self.assertEqual(aceptadas, [])          # el Ctrl se espera un momento
        caza.tecla("Alt_R", 165)
        self.assertEqual(aceptadas, [("Alt_R", 165)])
        self.assertEqual(reloj.pendientes.count(None), 1)   # el timer se canceló

    def test_ctrl_solo_se_acepta_al_acabarse_el_retardo(self):
        caza, aceptadas, reloj = self._caza()
        caza.tecla("Control_L", 17)
        self.assertEqual(aceptadas, [])
        reloj.expira()
        self.assertEqual(aceptadas, [("Control_L", 17)])

    def test_ctrl_y_luego_otra_tecla(self):
        """Un Ctrl de verdad seguido de otra tecla: entran las dos."""
        caza, aceptadas, _ = self._caza()
        caza.tecla("Control_L", 17)
        caza.tecla("k", 75)
        self.assertEqual(aceptadas, [("Control_L", 17), ("k", 75)])

    def test_ctrl_derecho_no_se_espera(self):
        caza, aceptadas, _ = self._caza()
        caza.tecla("Control_R", 163)
        self.assertEqual(aceptadas, [("Control_R", 163)])

    def test_cerrar_tira_el_ctrl_pendiente(self):
        caza, aceptadas, reloj = self._caza()
        caza.tecla("Control_L", 17)
        caza.cerrar()
        reloj.expira()                          # tarde: ya no hay nada
        self.assertEqual(aceptadas, [])

    def test_el_altgr_se_puede_capturar_otra_vez(self):
        caza, aceptadas, reloj = self._caza()
        caza.tecla("Control_L", 17)
        reloj.expira()                          # un Ctrl de verdad
        caza.tecla("Control_L", 17)
        caza.tecla("Alt_R", 165)                # y luego un AltGr de verdad
        self.assertEqual(aceptadas, [("Control_L", 17), ("Alt_R", 165)])

    def test_otros_nombres_del_altgr(self):
        for nombre in captura.ALTGR:
            caza, aceptadas, _ = self._caza()
            caza.tecla("Control_L", 17)
            caza.tecla(nombre, 0)
            self.assertEqual(aceptadas, [(nombre, 0)], nombre)

    def test_los_nombres_del_altgr_mapean_a_modificador_der(self):
        """La tecla cazada se traduce con el códec de macros (macros.py)."""
        for keysym in ("Alt_R", "ISO_Level3_Shift", "Mode_switch"):
            self.assertEqual(mc.tk_key_to_event(keysym, 0), (True, mc.MOD_RALT))

    def test_una_tecla_normal_se_traduce(self):
        # «Insertar tecla…» del mouse: la tecla cazada llega a usage HID
        self.assertEqual(mc.tk_key_to_event("Up", 0), (False, 0x52))
        self.assertEqual(mc.tk_key_to_event("Delete", 0), (False, 0x4C))


if __name__ == "__main__":
    unittest.main()
