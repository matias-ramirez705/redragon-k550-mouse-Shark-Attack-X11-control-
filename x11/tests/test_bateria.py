"""La espera activa de la batería del mouse (worker del R1 en Linux).

El mouse manda su reporte de batería (`03 55 40 01 <porcentaje>`) por la
colección de eventos en cuanto se establece la comunicación: el programa
la espera de forma activa al abrir (drenando los eventos con reintentos)
en vez de esperar a su próximo aviso espontáneo.
"""
import unittest

from x11 import device


class BateriaActiva(unittest.TestCase):

    def test_wait_battery_espera_el_evento(self):
        evento = device.parse_event(bytes([0x03, 0x55, 0x40, 0x01, 0x64]))
        drenadas = []

        def read_events():
            drenadas.append(1)
            if len(drenadas) < 3:               # dos drenadas vacías...
                return []
            mouse.last_battery = ("normal", 100)   # ...y a la tercera llega
            return [evento]

        mouse = object.__new__(device.X11Mouse)
        mouse._ev = object()                    # distinto de None: hay colección
        mouse.last_battery = None
        mouse.device_id = None
        mouse.read_events = read_events

        self.assertEqual(mouse.wait_battery(timeout=1.0, step=0.01), ("normal", 100))
        self.assertEqual(len(drenadas), 3)

    def test_wait_battery_se_rinde(self):
        mouse = object.__new__(device.X11Mouse)
        mouse._ev = None                        # sin colección de eventos
        self.assertEqual(mouse.read_events(), [])
        self.assertIsNone(mouse.wait_battery(timeout=0.05, step=0.02))


if __name__ == "__main__":
    unittest.main()
