"""Tests de las secciones de teclas (un color o degradado por sección)."""
import unittest

from yama import appprofiles, layout, secciones

WASD = [44, 64, 65, 66]
BASE = [
    {"nombre": "WASD", "efecto": "degradado", "color": [255, 0, 0],
     "color2": [0, 0, 255], "teclas": WASD},
    {"nombre": "Suelo", "efecto": "fijo", "color": [0, 255, 0],
     "teclas": [105, 106, 107, 108, 109, 110, 111, 113]},
    {"resto": True, "nombre": "Resto del teclado", "efecto": "apagado"},
]


class Sanitizar(unittest.TestCase):
    def test_nada_es_none(self):
        self.assertIsNone(secciones.sanitize(None))
        self.assertIsNone(secciones.sanitize([]))
        self.assertIsNone(secciones.sanitize("nada"))
        self.assertIsNone(secciones.sanitize([{}, {}]))     # sin teclas no vale

    def test_forma_y_orden(self):
        limpio = secciones.sanitize(BASE)
        self.assertEqual([s["nombre"] for s in limpio],
                         ["WASD", "Suelo", "Resto del teclado"])
        for sec in limpio:
            self.assertEqual(sorted(sec), ["color", "color2", "efecto", "nombre",
                                           "resto", "teclas"])
        self.assertTrue(limpio[-1]["resto"])
        self.assertEqual(limpio[-1]["teclas"], [])   # el resto se calcula solo

    def test_solapadas_la_primera_gana(self):
        solape = secciones.sanitize([
            {"nombre": "A", "efecto": "fijo", "color": [255, 0, 0], "teclas": [1, 2, 3]},
            {"nombre": "B", "efecto": "fijo", "color": [0, 255, 0], "teclas": [3, 4]}])
        self.assertEqual(solape[0]["teclas"], [1, 2, 3])
        self.assertEqual(solape[1]["teclas"], [4])

    def test_basura_no_rompe(self):
        limpio = secciones.sanitize([
            {"efecto": "no-existe", "teclas": [999, "x", 3],
             "color": "malo"}, 7, {"resto": 1}])
        self.assertEqual(limpio[0]["efecto"], "fijo")     # efecto desconocido -> Fijo
        self.assertEqual(limpio[0]["teclas"], [3])        # fuera de rango fuera
        self.assertEqual(limpio[0]["color"], (255, 0, 0))  # color roto -> por defecto
        self.assertTrue(limpio[-1]["resto"])

    def test_efectos_viejos_se_migran(self):
        """Las secciones guardadas con los efectos animados de antes se leen
        igual y se convierten a fijo (o degradado)."""
        limpio = secciones.sanitize([
            {"nombre": "A", "efecto": "respiracion", "color": [1, 2, 3], "teclas": [1]},
            {"nombre": "B", "efecto": "onda", "color": [4, 5, 6], "teclas": [2]},
            {"nombre": "C", "efecto": "arcoiris", "color": [9, 9, 9], "teclas": [3]},
            {"nombre": "D", "efecto": "visor", "color": [7, 7, 7], "teclas": [4]},
        ])
        self.assertEqual([s["efecto"] for s in limpio],
                         ["fijo", "fijo", "degradado", "fijo"])
        self.assertEqual(limpio[0]["color"], (1, 2, 3))

    def test_solo_un_resto_al_final(self):
        limpio = secciones.sanitize([
            {"resto": True, "efecto": "fijo"},
            {"nombre": "A", "efecto": "fijo", "teclas": [1]},
            {"resto": True, "efecto": "apagado"}])
        restos = [s for s in limpio if s["resto"]]
        self.assertEqual(len(restos), 1)
        self.assertIs(limpio[-1], restos[0])
        self.assertEqual(restos[0]["efecto"], "fijo")     # gana el primero


class Resto(unittest.TestCase):
    def test_el_resto_cubre_lo_que_sobra(self):
        con_resto = secciones.con_resto(secciones.sanitize(BASE))
        usadas = set(WASD) | {105, 106, 107, 108, 109, 110, 111, 113}
        self.assertEqual(con_resto[-1]["teclas"], sorted(set(layout.ALL_LEDS) - usadas))

    def test_sin_resto_se_agrega_apagado(self):
        con_resto = secciones.con_resto([{"nombre": "A", "efecto": "fijo",
                                          "teclas": [1, 2]}])
        self.assertTrue(con_resto[-1]["resto"])
        self.assertEqual(con_resto[-1]["efecto"], "apagado")
        self.assertEqual(con_resto[-1]["teclas"], sorted(set(layout.ALL_LEDS) - {1, 2}))


class Render(unittest.TestCase):
    def test_snapshot_cubre_todo_y_es_estable(self):
        secs = secciones.sanitize(BASE)
        snap = secciones.snapshot(secs)
        self.assertEqual(len(snap), secciones.LED_COUNT)
        self.assertEqual(snap, secciones.snapshot(secs))          # determinista
        # el tiempo ya no cambia nada: la luz es estática
        self.assertEqual(snap, secciones.renderizar(1.2, secs))

    def test_fijo_y_degradado(self):
        secs = secciones.sanitize(BASE)
        snap = secciones.snapshot(secs)
        # Suelo (fijo verde): sus teclas verdes
        self.assertEqual(snap[105], (0, 255, 0))
        # WASD (degradado rojo→azul de izquierda a derecha): extremos
        self.assertEqual(snap[64], (255, 0, 0))      # A, la más a la izquierda
        self.assertEqual(snap[66], (0, 0, 255))       # D, la más a la derecha
        self.assertNotEqual(snap[44], snap[66])      # W, en medio del degradado
        # el Resto está apagado
        self.assertEqual(snap[0], (0, 0, 0))

    def test_sin_secciones_devuelve_none(self):
        self.assertIsNone(secciones.renderizar(0.0, None))
        self.assertIsNone(secciones.snapshot([]))

    def test_brillo_apaga(self):
        secs = secciones.sanitize([{"nombre": "A", "efecto": "fijo",
                                    "color": [200, 200, 200], "teclas": [1, 2]}])
        claro = secciones.snapshot(secs, brillo=4)
        oscuro = secciones.snapshot(secs, brillo=1)
        self.assertEqual(claro[1], (200, 200, 200))
        self.assertEqual(oscuro[1], (50, 50, 50))

    def test_describe(self):
        secs = secciones.sanitize(BASE)
        self.assertEqual(secciones.describe(secs[0]), "WASD — Degradado")
        self.assertEqual(secciones.describe(secs[1]), "Suelo — Fijo")
        self.assertEqual(secciones.describe(secs[-1]), "Resto del teclado — Apagado")

    def test_seccion_multimedia_con_leds_sin_tecla(self):
        """Una sección con LEDs sin tecla dibujada convive con el Resto."""
        from yama import device
        ocultos = sorted(set(range(device.LED_COUNT)) - set(layout.ALL_LEDS))
        multimedia = {"nombre": "Multimedia", "efecto": "fijo", "color": [255, 255, 255],
                      "teclas": ocultos}
        secs = secciones.sanitize(list(BASE) + [multimedia])
        self.assertEqual([s["nombre"] for s in secs],
                         ["WASD", "Suelo", "Multimedia", "Resto del teclado"])
        snap = secciones.snapshot(secs)
        self.assertEqual(snap[ocultos[0]], (255, 255, 255))
        self.assertEqual(snap[ocultos[-1]], (255, 255, 255))


class DegradadoEntre(unittest.TestCase):
    """El degradado entre 2 o más secciones elegidas (una mezcla por sección)."""

    def test_tres_secciones_un_paso_cada_una(self):
        nuevas = secciones.degradado_entre(
            [{"nombre": "A", "teclas": [1], "color": (9, 9, 9)},
             {"nombre": "B", "teclas": [2], "color": (9, 9, 9)},
             {"nombre": "C", "teclas": [3], "color": (9, 9, 9)}],
            (0, 0, 0), (90, 0, 0))
        self.assertEqual([s["color"] for s in nuevas],
                         [(0, 0, 0), (45, 0, 0), (90, 0, 0)])
        self.assertEqual([s["teclas"] for s in nuevas], [[1], [2], [3]])

    def test_son_copias_el_original_queda_igual(self):
        original = {"nombre": "A", "teclas": [1], "color": (9, 9, 9)}
        nuevas = secciones.degradado_entre([original, dict(original)],
                                           (0, 0, 0), (1, 1, 1))
        self.assertIsNot(nuevas[0], original)
        self.assertEqual(original["color"], (9, 9, 9))

    def test_menos_de_dos_no_hay_degradado(self):
        self.assertIsNone(secciones.degradado_entre([{"nombre": "A"}],
                                                    (0, 0, 0), (0, 0, 0)))
        self.assertIsNone(secciones.degradado_entre(None, (0, 0, 0), (0, 0, 0)))
        self.assertIsNone(secciones.degradado_entre([], (0, 0, 0), (0, 0, 0)))

    def test_colores_rotos_se_arreglan(self):
        nuevas = secciones.degradado_entre([{"nombre": "A"}, {"nombre": "B"}],
                                           "malo", None)
        self.assertEqual(nuevas[0]["color"], secciones.COLOR_DEFECTO)
        self.assertEqual(nuevas[1]["color"], secciones.COLOR2_DEFECTO)


class Persistencia(unittest.TestCase):
    """Las secciones viajan dentro de los perfiles."""

    def test_perfil_con_nombre(self):
        limpio = appprofiles.sanitizar_perfil({
            "programa": "JUEGO.EXE", "destino": 2,
            "luces": {"mode": 20, "brightness": 4, "speed": 3, "direction": 0,
                      "random": 0, "color": [255, 0, 0]},
            "colores": None,
            "secciones": BASE,
            "g": {}})
        self.assertEqual(limpio["secciones"][0]["nombre"], "WASD")
        self.assertEqual(limpio["secciones"][-1]["resto"], True)
        self.assertEqual(limpio["programa"], "juego.exe")
        self.assertEqual(limpio["destino"], 2)

    def test_perfil_roto_no_arrasta(self):
        roto = appprofiles.sanitizar_perfil({"programa": "x.exe", "secciones": "???"})
        self.assertIsNone(roto["secciones"])
        self.assertIsNone(appprofiles.sanitizar_perfil(
            {"secciones": [{"teclas": []}]})["secciones"])

    def test_destino_fuera_de_rango(self):
        limpio = appprofiles.sanitizar_perfil({"programa": "a.exe", "destino": 9})
        self.assertEqual(limpio["destino"], 2)


if __name__ == "__main__":
    unittest.main()
