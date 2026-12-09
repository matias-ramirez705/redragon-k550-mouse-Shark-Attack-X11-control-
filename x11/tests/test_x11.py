"""Tests del protocolo del mouse Attack Shark X11 (sin hardware).

Los vectores "dorados" provienen de los bytes por defecto que escribe el
programa oficial, documentados por la comunidad y verificados de forma
cruzada.
"""
import unittest

from x11 import device


def checksum(buf, start, end):
    return sum(buf[start:end]) & 0xFFFF


class TablaDpi(unittest.TestCase):
    def test_largo_de_la_tabla(self):
        self.assertEqual(len(device.DPI_3311), 220)

    def test_indices_conocidos(self):
        # 800 -> (800-50)/50 = 15 ; 1600 -> 31 ; 2400 -> 47 ; 3200 -> 63 ; 5000 -> 99
        self.assertEqual(device.DPI_3311[15], 0x12)
        self.assertEqual(device.DPI_3311[31], 0x25)
        self.assertEqual(device.DPI_3311[47], 0x38)
        self.assertEqual(device.DPI_3311[63], 0x4B)
        self.assertEqual(device.DPI_3311[75], 0x59)   # 3800
        self.assertEqual(device.DPI_3311[99], 0x75)   # 5000
        self.assertEqual(device.DPI_3311[109], 0x81)  # 22000 = 11000 x2


class CodecDpi(unittest.TestCase):
    def test_valores_comunes(self):
        casos = {
            800: (0x12, 0x00, False),
            1600: (0x25, 0x00, False),
            2400: (0x38, 0x00, False),
            3200: (0x4B, 0x00, False),
            5000: (0x75, 0x00, False),
            22000: (0x81, 0x01, True),
        }
        for dpi, esperado in casos.items():
            self.assertEqual(device.dpi_to_bytes(dpi), esperado, dpi)

    def test_cero_es_la_etapa_libre(self):
        self.assertEqual(device.dpi_to_bytes(0), (0, 0, False))
        self.assertEqual(device.bytes_to_dpi(0, 0, False), 0)

    def test_ida_y_vuelta(self):
        valores = [50, 100, 400, 800, 1600, 2400, 3200, 5000, 5100, 6000,
                   8000, 10000, 10100, 11000, 12000, 13000, 20000, 22000]
        for dpi in valores:
            x, y, doble = device.dpi_to_bytes(dpi)
            self.assertEqual(device.bytes_to_dpi(x, y, doble), dpi, dpi)

    def test_limite(self):
        x, y, doble = device.dpi_to_bytes(99999)
        self.assertLessEqual(device.bytes_to_dpi(x, y, doble), device.DPI_MAX)

    def test_magico(self):
        # 20100 viaja como la constante 0xEB con Y=1 y flag doble
        self.assertEqual(device.dpi_to_bytes(device.DPI_MAGIC), (0xEB, 0x01, True))
        self.assertEqual(device.bytes_to_dpi(0xEB, 0x01, True), device.DPI_MAGIC)


class ReporteDpi(unittest.TestCase):
    VECTOR_DORADO = bytes((
        0x04, 0x38, 0x01, 0x00, 0x01, 0x3F, 0x20, 0x20,
        0x12, 0x25, 0x38, 0x4B, 0x75, 0x81, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00,
        0x02,
        0xFF, 0x00, 0x00, 0x00, 0xFF, 0x00, 0x00, 0x00, 0xFF, 0xFF, 0xFF, 0x00,
        0x00, 0xFF, 0xFF, 0xFF, 0x00, 0xFF, 0xFF, 0x40, 0x00, 0xFF, 0xFF, 0xFF,
        0x02, 0x0F, 0x68, 0x00, 0x00, 0x00, 0x00,
    ))

    def test_vector_dorado(self):
        self.assertEqual(device.DpiConfig().build(), self.VECTOR_DORADO)

    def test_checksum(self):
        buf = device.DpiConfig().build()
        self.assertEqual(checksum(buf, 3, 50), 0x0F68)
        self.assertEqual((buf[50] << 8) | buf[51], 0x0F68)

    def test_trunca_a_52_al_enviar(self):
        self.assertEqual(device.TRANSFER[device.RID_DPI], 52)

    def test_parse_reconstruye(self):
        cfg = device.DpiConfig.parse(self.VECTOR_DORADO)
        self.assertEqual(cfg.dpi, [800, 1600, 2400, 3200, 5000, 22000, 0, 0])
        self.assertEqual(cfg.active_mask, 0x3F)
        self.assertEqual(cfg.current_stage, 2)
        self.assertEqual(cfg.indicator, device.IND_FLASH)
        self.assertFalse(cfg.angle_snap)
        self.assertTrue(cfg.ripple_control)
        self.assertEqual(cfg.build(), self.VECTOR_DORADO)

    def test_parse_checksum_invalido(self):
        malo = bytearray(self.VECTOR_DORADO)
        malo[8] ^= 0xFF
        with self.assertRaises(device.ProtocolError):
            device.DpiConfig.parse(bytes(malo))


class ReporteLuces(unittest.TestCase):
    VECTOR_DORADO = bytes((
        0x05, 0x0F, 0x01, 0x00, 0x03, 0xA8, 0x00, 0xFF, 0x00, 0x01, 0x04,
        0x01, 0xAF, 0x00, 0x00,
    ))

    def test_vector_dorado(self):
        self.assertEqual(device.LightingConfig().build(), self.VECTOR_DORADO)

    def test_modo_en_nibble_alto(self):
        cfg = device.LightingConfig(mode=3, led_speed=5, brightness=8, deep_sleep=30,
                                    rgb=(1, 2, 3), sleep=12.5, debounce=20)
        buf = cfg.build()
        self.assertEqual(buf[3], 0x30)
        self.assertEqual(buf[4], (30 & 0xF0) | 5)
        self.assertEqual(buf[5], ((30 & 0x0F) << 4) | 8)
        self.assertEqual(buf[6:9], bytes((1, 2, 3)))
        self.assertEqual(buf[9], 25)     # 12.5 min * 2
        self.assertEqual(buf[10], 10)   # 20 ms / 2
        self.assertEqual((buf[11] << 8) | buf[12], checksum(buf, 3, 11))
        parseado = device.LightingConfig.parse(buf)
        self.assertEqual(parseado.mode, 3)
        self.assertEqual(parseado.led_speed, 5)
        self.assertEqual(parseado.brightness, 8)
        self.assertEqual(parseado.deep_sleep, 30)
        self.assertEqual(parseado.rgb, (1, 2, 3))
        self.assertEqual(parseado.sleep, 12.5)
        self.assertEqual(parseado.debounce, 20)

    def test_trunca_a_13_al_enviar(self):
        self.assertEqual(device.TRANSFER[device.RID_LIGHT], 13)


class ReporteSondeo(unittest.TestCase):
    def test_vector_dorado(self):
        self.assertEqual(device.PollingConfig().build(),
                         bytes((0x06, 0x09, 0x01, 0x01, 0xFE, 0, 0, 0, 0)))

    def test_complemento(self):
        for hz, byte in ((125, 0x08), (250, 0x04), (500, 0x02), (1000, 0x01)):
            buf = device.PollingConfig(hz=hz).build()
            self.assertEqual(buf[3], byte)
            self.assertEqual(buf[4], byte ^ 0xFF)
            self.assertEqual(device.PollingConfig.parse(buf).hz, hz)

    def test_tasa_invalida(self):
        with self.assertRaises(ValueError):
            device.PollingConfig(hz=123).build()


class Eventos(unittest.TestCase):
    def test_bateria(self):
        ev = device.parse_event(bytes((0x03, 0x55, 0x40, 0x03, 0x64)))
        self.assertEqual(ev.kind, "bateria")
        self.assertEqual(ev.device_id, 0x55)
        self.assertEqual(ev.payload, (0x03, 0x64))

    def test_ack(self):
        ev = device.parse_event(bytes((0x03, 0x55, 0x50, 0x00, 0x04)))
        self.assertEqual(ev.kind, "ack")
        self.assertEqual(ev.payload, (0x00, 0x04))

    def test_basura(self):
        self.assertIsNone(device.parse_event(bytes((0x01, 0x02, 0x03))))
        self.assertEqual(device.parse_event(bytes((0x03, 0x55, 0x99, 1, 2))).kind,
                         "desconocido")


class TransporteMock(unittest.TestCase):
    """Prueba la lógica de permisos/eco con un dispositivo simulado."""

    def setUp(self):
        self._tiempo = device.time
        device.time = type("FalsoTiempo", (), {"sleep": staticmethod(lambda s: None)})

    def tearDown(self):
        device.time = self._tiempo

    @staticmethod
    def _mouse(dev):
        m = device.X11Mouse.__new__(device.X11Mouse)
        m._cmd = dev
        m._ev = None
        m.device_id = None
        m.pid = 0xFA60
        return m

    def test_lectura_pide_permiso_y_recibe(self):
        dorado = bytearray(ReporteDpi.VECTOR_DORADO)
        dorado[1] = device.DPI_LENGTH + 2        # el eco de una lectura concedida
        dev = FalsoDispositivo([bytes((0xA0, 1, 0, 0, 0, 0, 0, 0)), bytes(dorado)])
        mouse = self._mouse(dev)
        data = mouse.read_report(device.RID_DPI)
        self.assertEqual(data[0], device.RID_DPI)
        self.assertEqual(len(data), device.DPI_LENGTH)
        self.assertEqual(dev.enviados[0], bytes((0xA0, 0x04, 0x38, 0, 1, 0, 0, 0)))

    def test_lectura_rechaza_respuesta_vieja(self):
        eco_de_escritura = ReporteDpi.VECTOR_DORADO      # byte 1 = 0x38, no 0x3A
        buena = bytearray(ReporteDpi.VECTOR_DORADO)
        buena[1] = device.DPI_LENGTH + 2
        dev = FalsoDispositivo([bytes((0xA0, 1, 0, 0, 0, 0, 0, 0)),
                                eco_de_escritura, bytes(buena)])
        mouse = self._mouse(dev)
        data = mouse.read_report(device.RID_DPI)
        self.assertEqual(data[1], device.DPI_LENGTH + 2)

    def test_escritura_trunca_y_verifica_el_eco(self):
        eco = bytearray(ReporteDpi.VECTOR_DORADO)
        eco[1] = device.DPI_LENGTH + 2
        dev = FalsoDispositivo([bytes((0xA0, 1, 0, 0, 0, 0, 0, 0)), bytes(eco)])
        mouse = self._mouse(dev)
        mouse.write_report(device.DpiConfig().build())
        # el DPI se envió truncado al largo real de la transferencia (52)
        self.assertEqual(len(dev.enviados[0]), device.TRANSFER[device.RID_DPI])
        # y luego se pidió permiso para leer el eco
        self.assertEqual(dev.enviados[1][0], device.RID_READ)

    def test_escritura_tolerante_cuando_el_eco_no_confirma(self):
        eco = bytearray(ReporteDpi.VECTOR_DORADO)
        eco[1] = device.DPI_LENGTH + 2
        eco[8] ^= 0xFF                           # el mouse guardó otra cosa
        dev = FalsoDispositivo([bytes((0xA0, 1, 0, 0, 0, 0, 0, 0)), bytes(eco)] * 2)
        mouse = self._mouse(dev)
        # el reporte se envió; la verificación no alcanza pero no explota
        resultado = mouse.write_report(device.DpiConfig().build())
        self.assertIsNone(resultado)

    def test_escritura_verificada_devuelve_el_eco(self):
        eco = bytearray(ReporteDpi.VECTOR_DORADO)
        eco[1] = device.DPI_LENGTH + 2
        dev = FalsoDispositivo([bytes((0xA0, 1, 0, 0, 0, 0, 0, 0)), bytes(eco)])
        mouse = self._mouse(dev)
        self.assertIsNotNone(mouse.write_report(device.DpiConfig().build()))

    def test_verificacion_corta_y_luego_completa(self):
        """Primero intenta 2 rondas de permiso y después la escala completa."""
        eco = bytearray(ReporteDpi.VECTOR_DORADO)
        eco[1] = device.DPI_LENGTH + 2
        eco[8] ^= 0xFF
        dev = FalsoDispositivo([bytes((0xA0, 1, 0, 0, 0, 0, 0, 0)), bytes(eco)] * 2)
        mouse = self._mouse(dev)
        self.assertIsNone(mouse.write_report(device.DpiConfig().build()))
        # 1 escritura + 2 pedidos de permiso (verificación corta y completa)
        enviados = dev.enviados
        self.assertEqual(enviados[0][0], device.RID_DPI)
        self.assertEqual(enviados[1][:2], bytes((0xA0, 0x04)))
        self.assertEqual(enviados[2][:2], bytes((0xA0, 0x04)))

    def test_permiso_con_rondas_limitadas(self):
        buena = bytearray(ReporteDpi.VECTOR_DORADO)
        buena[1] = device.DPI_LENGTH + 2
        # el permiso se concede pero nunca llegan datos del mouse
        dev = FalsoSinDatos([bytes((0xA0, 1, 0, 0, 0, 0, 0, 0))])
        mouse = self._mouse(dev)
        with self.assertRaises(device.ProtocolError):
            mouse.read_report(device.RID_DPI, rounds=1)
        # una sola ronda: un único pedido de permiso
        self.assertEqual(len(dev.enviados), 1)


class Botones(unittest.TestCase):
    """Reporte 0x08: el vector dorado es el mapa por defecto del programa oficial."""

    def _mapa_por_defecto(self):
        acciones = {1: 0x02, 2: 0x03, 3: 0x04, 6: 0x0D, 7: 0x06, 8: 0x05,
                    17: 0x09, 18: 0x0A}
        slots = [device.ButtonSlot(acciones.get(n, 0x01)) for n in range(1, 19)]
        return device.ButtonMap(profile=1, slots=slots)

    def test_vector_dorado(self):
        buf = self._mapa_por_defecto().build()
        self.assertEqual(len(buf), device.BUTTONS_LENGTH)
        self.assertEqual(buf[0], device.RID_BUTTONS)
        self.assertEqual(buf[1], 0x3B)
        self.assertEqual(buf[2], 1)                        # perfil
        self.assertEqual(buf[3:6], bytes((0x02, 0x00, 0x00)))   # clic izquierdo
        self.assertEqual(buf[3 + 3 * 16:3 + 3 * 18],       # ranuras 17 y 18
                         bytes((0x09, 0x00, 0x00, 0x0A, 0x00, 0x00)))
        self.assertEqual(buf[57], 0x00)
        self.assertEqual(buf[58], 0x3E)                    # checksum documentado
        self.assertEqual(sum(buf[3:57]) & 0xFF, 0x3E)

    def test_parse_y_ida_y_vuelta(self):
        # la lectura trae el checksum como u16 big-endian en 57
        crudo = bytearray(self._mapa_por_defecto().build())
        suma = device.checksum16(crudo, 3, 57)
        crudo[57], crudo[58] = suma >> 8, suma & 0xFF
        mapa = device.ButtonMap.parse(bytes(crudo))
        self.assertEqual(mapa.profile, 1)
        self.assertEqual(mapa.slots[0].action, 0x02)
        self.assertEqual(mapa.slots[17].action, 0x0A)
        nuevo = device.ButtonMap(profile=mapa.profile, slots=list(mapa.slots))
        self.assertEqual(nuevo.build(), self._mapa_por_defecto().build())

    def test_parse_checksum_invalido(self):
        crudo = bytearray(self._mapa_por_defecto().build())
        crudo[3] ^= 0xFF
        with self.assertRaises(device.ProtocolError):
            device.ButtonMap.parse(bytes(crudo))

    def test_descripciones(self):
        self.assertEqual(device.ButtonSlot(0x12, 0, 3).describe(), "Macro #3")
        self.assertEqual(device.ButtonSlot(0x11, 0x01, 0x06).describe(), "Ctrl + C")
        self.assertEqual(device.ButtonSlot(0x02).describe(), "Clic izquierdo")


class Macros(unittest.TestCase):
    def _macro(self, **kwargs):
        base = dict(id=2, macro_type=0x00, gun_rgb=(255, 0, 0), loop_times=3,
                    name="Auto", actions=[
                        device.MacroAction(0x04, True, 50),    # A presionada a los 50 ms
                        device.MacroAction(0x04, False, 50),   # A soltada a los 100 ms
                        device.MacroAction(0xF1, True, 3000),   # clic con demora extendida
                        device.MacroAction(0xF1, False, 0),
                    ])
        base.update(kwargs)
        return device.Macro(**base)

    def test_codificacion_de_2_bytes(self):
        self.assertEqual(device.MacroAction(0x04, True, 50).wire, bytes((0x05, 0x04)))
        self.assertEqual(device.MacroAction(0x04, False, 1270).wire, bytes((0x7F | 0x80, 0x04)))

    def test_codificacion_extendida(self):
        # 3000 ms = 15 bloques de 200 ms + resto 0
        self.assertEqual(device.MacroAction(0xF1, True, 3000).wire,
                         bytes((0x00, 0xF1, 15, 0x03)))
        # 2050 ms = 10 bloques + 50 ms
        self.assertEqual(device.MacroAction(0xF1, True, 2050).wire,
                         bytes((0x05, 0xF1, 10, 0x03)))
        with self.assertRaises(ValueError):
            device.MacroAction(0xF1, True, 51000)
        with self.assertRaises(ValueError):
            device.MacroAction(0xF1, True, 25)

    def test_cantidad_y_duracion(self):
        m = self._macro()
        # 3 acciones estándar + 1 extendida (que cuenta 2)
        self.assertEqual(m.action_count, 5)
        self.assertEqual(m.total_ms(), 3100)
        # 3 × 2 + 4 = 10 bytes de acciones
        self.assertEqual(len(m.action_pool()), 10)

    def test_paginas_de_escritura(self):
        paginas = self._macro().build_pages()
        self.assertEqual([len(p) for p in paginas], [64, 64, 64])
        for indice, pagina in enumerate(paginas):
            self.assertEqual(pagina[0], device.RID_MACRO)
            self.assertEqual(pagina[1], 0x40)
            self.assertEqual(pagina[2], 2)
            self.assertEqual(pagina[3], indice)
        primera = paginas[0]
        self.assertEqual(primera[device.MACRO_TYPE_OFFSET], 0x00)
        self.assertEqual(bytes(primera[4:7]), bytes((255, 0, 0)))
        self.assertEqual(primera[device.MACRO_LOOP_OFFSET], 3)
        self.assertEqual(primera[8:12], b"Auto")
        self.assertEqual(primera[device.MACRO_COUNT_OFFSET], 5)
        # las acciones de la escritura empiezan en el byte 30
        self.assertEqual(primera[30:34], bytes((0x05, 0x04, 0x85, 0x04)))
        suma = sum(paginas[0][4:]) + sum(paginas[1][4:]) + sum(paginas[2][4:9])
        self.assertEqual((paginas[2][10] << 8) | paginas[2][11], suma & 0xFFFF)

    def test_largo_maximo_de_acciones(self):
        largas = [device.MacroAction(0x04, True, 2000) for _ in range(26)]
        with self.assertRaises(ValueError):
            device.Macro(actions=largas).action_pool()

    def _lectura(self, macro):
        """Arma el reporte de 131 bytes que devuelve el mouse al leer una macro."""
        buf = bytearray(131)
        buf[0], buf[1], buf[2] = device.RID_MACRO, 0x40, macro.id
        buf[3] = macro.macro_type
        buf[4:7] = bytes(macro.gun_rgb)
        buf[7] = macro.loop_times
        buf[8:8 + 20] = macro.name.encode("utf-8")[:20].ljust(20, b"\x00")
        buf[28] = macro.action_count
        pool = macro.action_pool().ljust(device.MACRO_ACTION_BYTES, b"\x00")
        buf[29:129] = pool
        suma = device.checksum16(buf, 3, 129)
        buf[129], buf[130] = suma & 0xFF, suma >> 8     # little-endian
        return bytes(buf)

    def test_lectura(self):
        macro = device.Macro.parse(self._lectura(self._macro()))
        self.assertEqual(macro.id, 2)
        self.assertEqual(macro.name, "Auto")
        self.assertEqual(macro.loop_times, 3)
        self.assertEqual(macro.total_ms(), 3100)
        self.assertEqual([(a.code, a.down, a.delay_ms) for a in macro.actions],
                         [(0x04, True, 50), (0x04, False, 50),
                          (0xF1, True, 3000), (0xF1, False, 0)])

    def test_lectura_checksum_invalido(self):
        crudo = bytearray(self._lectura(self._macro()))
        crudo[129] ^= 0xFF
        with self.assertRaises(device.ProtocolError):
            device.Macro.parse(bytes(crudo))

    def test_matches(self):
        self.assertTrue(self._macro().matches(device.Macro.parse(self._lectura(self._macro()))))
        otra = self._macro(loop_times=9)
        self.assertFalse(self._macro().matches(otra))


class BotonesYMacrosMock(unittest.TestCase):
    """La lógica de escritura de botones y macros con un dispositivo simulado."""

    def setUp(self):
        self._tiempo = device.time
        device.time = type("FalsoTiempo", (), {"sleep": staticmethod(lambda s: None)})
        device.WRITE_GAP = 0

    def tearDown(self):
        device.time = self._tiempo
        device.WRITE_GAP = 0.05

    @staticmethod
    def _mouse(dev):
        m = device.X11Mouse.__new__(device.X11Mouse)
        m._cmd = dev
        m._ev = None
        m.device_id = None
        m.pid = 0xFA60
        m.trace = []
        return m

    def test_leer_botones(self):
        acciones = {1: 0x02, 2: 0x03, 3: 0x04, 6: 0x0D, 7: 0x06, 8: 0x05,
                    17: 0x09, 18: 0x0A}
        crudo = bytearray(device.ButtonMap(
            profile=1, slots=[device.ButtonSlot(acciones.get(n, 0x01))
                               for n in range(1, 19)]).build())
        crudo[1] = device.BUTTONS_LENGTH + 2          # el eco de una lectura concedida
        dev = FalsoDispositivo([bytes((0xA0, 1, 0, 0, 0, 0, 0, 0)), bytes(crudo)])
        mouse = self._mouse(dev)
        mapa = mouse.read_buttons()
        self.assertEqual(mapa.slots[7].action, 0x05)  # ranura 8 = atrás
        # pidió permiso declarando 0x3B y el id de perfil 1
        self.assertEqual(dev.enviados[0][:5], bytes((0xA0, 0x08, 0x3B, 0x00, 0x01)))

    def test_escribir_y_verificar_macro(self):
        macro = device.Macro(id=3, name="Combo", actions=[
            device.MacroAction(0x06, True, 100),
            device.MacroAction(0x06, False, 100),
        ])
        lectura = bytearray(131)
        lectura[0], lectura[1], lectura[2] = device.RID_MACRO, 0x40, 3
        lectura[3] = 0x00
        lectura[4:7] = bytes(macro.gun_rgb)
        lectura[7] = 1
        lectura[8:8 + 5] = b"Combo"
        lectura[28] = 2
        pool = macro.action_pool().ljust(device.MACRO_ACTION_BYTES, b"\x00")
        lectura[29:129] = pool
        suma = device.checksum16(lectura, 3, 129)
        lectura[129], lectura[130] = suma & 0xFF, suma >> 8
        lectura[1] = device.MACRO_LENGTH + 2

        dev = FalsoDispositivo([bytes((0xA0, 1, 0, 0, 0, 0, 0, 0)), bytes(lectura)])
        mouse = self._mouse(dev)
        guardada = mouse.write_macro(macro)
        # tres páginas de 64 bytes y el permiso con el id de la macro
        self.assertEqual([len(p) for p in dev.enviados[:3]], [64, 64, 64])
        self.assertEqual(dev.enviados[3][:5], bytes((0xA0, 0x09, 0x83, 0x00, 0x03)))
        self.assertTrue(macro.matches(guardada))

    def test_escribir_macro_que_el_mouse_cambia(self):
        macro = device.Macro(id=3, name="Combo", actions=[
            device.MacroAction(0x06, True, 100),
            device.MacroAction(0x06, False, 100),
        ])
        lectura = bytearray(131)
        lectura[0], lectura[1], lectura[2] = device.RID_MACRO, 0x40, 3
        lectura[28] = 2
        lectura[29] = 0x0A                                  # otra tecla adentro
        lectura[1] = device.MACRO_LENGTH + 2
        dev = FalsoDispositivo([bytes((0xA0, 1, 0, 0, 0, 0, 0, 0))] * 8 + [bytes(lectura)])
        mouse = self._mouse(dev)
        # las páginas se enviaron; la verificación no confirma pero no explota
        self.assertIsNone(mouse.write_macro(macro))
        self.assertEqual([len(p) for p in dev.enviados[:3]], [64, 64, 64])


class Bateria(unittest.TestCase):
    """La última batería que se vio queda recordada entre lecturas."""

    def _mouse(self, eventos):
        m = device.X11Mouse.__new__(device.X11Mouse)
        m._cmd = None
        m._ev = FalsaColeccion(eventos)
        m.device_id = None
        m.trace = []
        m.last_battery = None
        return m

    def test_recuerda_la_ultima_bateria(self):
        evento = bytes((0x03, 0x55, 0x40, 0x03, 0x64))   # cargando, 100 %
        mouse = self._mouse([evento])
        self.assertEqual(mouse.read_battery(), ("cargando", 100))
        self.assertEqual(mouse.read_battery(), ("cargando", 100))  # recordada

    def test_sin_bateria_conocida(self):
        mouse = self._mouse([])
        self.assertIsNone(mouse.read_battery())


class FalsaColeccion:
    """Colección de eventos que entrega unos reportes fijos y se vacía."""

    def __init__(self, eventos):
        self.eventos = list(eventos)

    def read(self, n):
        return self.eventos.pop(0) if self.eventos else b""


class FalsoDispositivo:
    """Responde feature reports fijos, en orden."""

    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.enviados = []

    def send_feature_report(self, data):
        self.enviados.append(bytes(data))

    def get_feature_report(self, rid, size):
        return self.respuestas.pop(0)


class FalsoSinDatos(FalsoDispositivo):
    """Como FalsoDispositivo, pero cuando se agota contesta vacío (el
    dongle sin datos del mouse detrás)."""

    def get_feature_report(self, rid, size):
        return self.respuestas.pop(0) if self.respuestas else b""


if __name__ == "__main__":
    unittest.main()
