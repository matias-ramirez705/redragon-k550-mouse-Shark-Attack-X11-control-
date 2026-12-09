import json
import tempfile
import unittest
from pathlib import Path

from yama import device, layout
from yama import effects
from yama.effects import CUSTOM, EFFECTS, Preview


class PreviewTest(unittest.TestCase):
    def test_every_effect_renders_valid_colors(self):
        custom = [(10, 20, 30)] * device.LED_COUNT
        for eff in EFFECTS:
            preview = Preview()
            for t in (0.0, 0.7, 3.1, 9.4):
                for random_on in (False, True):
                    frame = preview.frame(t, eff.code, (255, 0, 0), random_on, 3, 0, 4, custom)
                    self.assertEqual(len(frame), len(layout.KEYS), eff.name)
                    for rgb in frame:
                        self.assertTrue(all(0 <= v <= 255 for v in rgb), (eff.name, rgb))

    def test_brightness_zero_is_dark(self):
        frame = Preview().frame(1.0, 0x06, (255, 255, 255), False, 3, 0, 0, None)
        self.assertTrue(all(rgb == (0, 0, 0) for rgb in frame))

    def test_custom_uses_painted_colors(self):
        custom = [(0, 0, 0)] * device.LED_COUNT
        custom[0] = (1, 2, 3)  # Esc
        frame = Preview().frame(0, CUSTOM, (0, 0, 0), False, 3, 0, 4, custom)
        self.assertEqual(frame[0], (1, 2, 3))


class NamesTest(unittest.TestCase):
    """Los nombres ajustables de efectos (efectos.json)."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.path = self.dir / "efectos.json"

    def tearDown(self):
        effects.apply_names({})      # deja la lista como vino de fábrica

    def test_guardar_renombrar_y_restaurar(self):
        effects.save_override(0x06, "Siempre encendido", path=self.path)
        self.assertEqual(effects.load_overrides(path=self.path)[0x06], "Siempre encendido")
        self.assertEqual(effects.BY_CODE[0x06].name, "Siempre encendido")
        self.assertIn("Siempre encendido", effects.BY_NAME)
        self.assertNotIn("Fijo", effects.BY_NAME)
        effects.remove_override(0x06, path=self.path)
        self.assertEqual(effects.BY_CODE[0x06].name, "Fijo")
        self.assertEqual(effects.load_overrides(path=self.path), {})

    def test_agregar_y_quitar_un_efecto_nuevo(self):
        effects.save_override(0x15, "Efecto raro", path=self.path)
        self.assertEqual(effects.BY_CODE[0x15].name, "Efecto raro")
        self.assertIn("Efecto raro", effects.BY_NAME)
        self.assertIn(0x15, [e.code for e in effects.EFFECTS])
        effects.reset_overrides(path=self.path)
        self.assertNotIn(0x15, effects.BY_CODE)
        self.assertNotIn("Efecto raro", effects.BY_NAME)

    def test_archivo_roto_o_ausente(self):
        self.assertEqual(effects.load_overrides(path=self.dir / "no-hay.json"), {})
        roto = self.dir / "roto.json"
        roto.write_text("{esto no es json", encoding="utf-8")
        self.assertEqual(effects.load_overrides(path=roto), {})
        raro = self.dir / "raro.json"
        raro.write_text(json.dumps({"zz": "x", "0x0D": "  ", "0x0C": "Arcoíris vertical"}),
                        encoding="utf-8")
        self.assertEqual(effects.load_overrides(path=raro), {0x0C: "Arcoíris vertical"})

    def test_nombres_de_fabrica(self):
        self.assertEqual(effects.factory_name(0x06), "Fijo")
        self.assertEqual(effects.factory_name(0x0D), "Onda senoidal")
        self.assertEqual(effects.factory_name(0xEE), "Efecto 0xEE")


class GroupsTest(unittest.TestCase):
    def test_groups_only_use_real_leds(self):
        real = set(layout.ALL_LEDS)
        for name, leds in layout.GROUPS.items():
            self.assertTrue(set(leds) <= real, name)


if __name__ == "__main__":
    unittest.main()
