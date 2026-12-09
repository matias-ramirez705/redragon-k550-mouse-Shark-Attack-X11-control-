"""La captura de teclas con AltGr y los clics del mouse dentro de las macros.

Dos cosas nuevas en la pestaña de macros:

- ``CazaTeclas`` (yama/captura.py): en teclados con AltGr, Windows avisa de
  un Ctrl izq. de mentira junto al Alt der.; antes, al pulsar AltGr en el
  diálogo de teclas base quedaba capturado «Ctrl».
- Los clics «Insertar botón…» (yama/acciones.py): una combinación especial
  (Ctrl der. + Shift der. + AltGr + 1–5) dentro de la macro que el gancho
  traduce en el clic de verdad.
"""
import unittest

from yama import acciones, captura
from yama import macros as mc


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


class CapturaDeTeclasBase(unittest.TestCase):
    """Lo que le llega al diálogo de teclas base (lo que reportó el usuario)."""

    def test_pulsar_altgr_captura_altgr(self):
        aceptadas = []
        reloj = ProgramadorDeMentira()
        caza = captura.CazaTeclas(lambda ks, kc: aceptadas.append((ks, kc)),
                                  reloj.programar, reloj.cancelar)
        caza.tecla("Control_L", 162)            # el Ctrl sintético de Windows
        caza.tecla("Alt_R", 165)                # el AltGr que llega detrás
        teclas = [acciones.tecla_de_tk(ks, kc) for ks, kc in aceptadas]
        self.assertEqual(len(teclas), 1)        # antes quedaba «Ctrl»
        self.assertEqual(teclas[0]["nombre"], "AltGr")
        self.assertTrue(teclas[0]["mod"])
        self.assertEqual(teclas[0]["hid"], mc.MOD_RALT)
        self.assertEqual(teclas[0]["vk"], 0xA5)  # lo que ve el gancho

    def test_los_nombres_del_altgr_mapean_a_modificador_der(self):
        for keysym in ("Alt_R", "ISO_Level3_Shift", "Mode_switch"):
            self.assertEqual(mc.tk_key_to_event(keysym, 0), (True, mc.MOD_RALT))


class ClicsEnMacros(unittest.TestCase):
    def test_eventos_marca(self):
        marca = acciones.eventos_marca("izq")
        self.assertEqual([(e.is_modifier, e.code, e.down) for e in marca], [
            (True, mc.MOD_RCTRL, True), (True, mc.MOD_RSHIFT, True),
            (True, mc.MOD_RALT, True), (False, 0x1E, True),
            (False, 0x1E, False),
            (True, mc.MOD_RALT, False), (True, mc.MOD_RSHIFT, False),
            (True, mc.MOD_RCTRL, False)])
        self.assertTrue(all(e.delay_ms == 10 for e in marca))

    def test_cada_boton_con_su_numero(self):
        for boton, hid in acciones.MARCA_HID.items():
            marca = acciones.eventos_marca(boton)
            self.assertEqual(marca[3].code, hid, boton)

    def test_boton_desconocido(self):
        with self.assertRaises(ValueError):
            acciones.eventos_marca("noexiste")

    def test_combos_marca(self):
        combos = {boton: vks for vks, boton in acciones.combos_marca()}
        base = {0xA3, 0xA1, 0xA5}               # Ctrl der. + Shift der. + AltGr
        for boton, vk in acciones.MARCA_VK.items():
            self.assertEqual(combos[boton], frozenset(base | {vk}), boton)

    def test_clic_detectado(self):
        marcas = acciones.combos_marca()
        # faltan los tres modificadores: nada
        self.assertIsNone(acciones.clic_detectado(marcas, frozenset({0x31}), 0x31))
        self.assertIsNone(acciones.clic_detectado(
            marcas, frozenset({0xA1, 0xA5, 0x31}), 0x31))
        # completa: el clic del botón «1»
        self.assertEqual(acciones.clic_detectado(
            marcas, frozenset({0xA3, 0xA1, 0xA5, 0x31}), 0x31), "izq")
        # el Ctrl izq. de mentira que arrastra el AltGr no estorba
        self.assertEqual(acciones.clic_detectado(
            marcas, frozenset({0xA3, 0xA1, 0xA5, 0x31, 0xA2}), 0x31), "izq")

    def test_el_clic_sobrevive_al_teclado(self):
        """El marcador aguanta el ida y vuelta por la memoria del teclado."""
        macro = mc.Macro("con clic", acciones.eventos_marca("der"))
        leida = mc.decode_blob(mc.encode_blob([macro]))[0]
        self.assertEqual(acciones.marcas_en_eventos(leida.events), [(0, 8, "der")])

    def test_marcas_con_otras_esperas_se_ven_igual(self):
        marca = acciones.eventos_marca("x1")
        for e in marca:
            e.delay_ms = 40
        marca.insert(0, mc.Event(False, 0x04, True, 20))    # una A al principio
        self.assertEqual(acciones.marcas_en_eventos(marca), [(1, 8, "x1")])

    def test_dos_clics_y_uno_roto(self):
        eventos = acciones.eventos_marca("izq") + acciones.eventos_marca("x2")
        eventos[0].code = mc.MOD_LCTRL          # rompe el primero (izq. por der.)
        self.assertEqual(acciones.marcas_en_eventos(eventos), [(8, 8, "x2")])

    def test_borrar_todo_no_deja_marcas(self):
        self.assertEqual(acciones.marcas_en_eventos([]), [])
        suelta = mc.Event(False, 0x1E, False, 10)           # un trozo suelto
        self.assertEqual(acciones.marcas_en_eventos([suelta]), [])


if __name__ == "__main__":
    unittest.main()
