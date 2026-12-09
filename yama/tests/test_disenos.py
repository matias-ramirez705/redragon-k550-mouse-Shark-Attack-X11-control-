"""Tests de los diseños compartidos (disenos.json) y sus referencias."""
import tempfile
import unittest
from pathlib import Path

from yama import appprofiles, device, disenos, layout, theme
from yama.profiles import Perfiles

EFECTO = {"mode": 0x14, "brightness": 4, "speed": 3, "direction": 0,
          "random": 0, "color": [255, 0, 0]}


class ConCarpetaTemporal(unittest.TestCase):
    """Apunta APP_DIR a una carpeta temporal: nada toca al usuario."""

    def setUp(self):
        self._dir = tempfile.mkdtemp()
        self._appdir = theme.APP_DIR
        theme.APP_DIR = Path(self._dir)

    def tearDown(self):
        theme.APP_DIR = self._appdir


class Diseños(ConCarpetaTemporal):
    def test_guardar_leer_y_borrar(self):
        self.assertEqual(disenos.nombres(), [])
        disenos.guardar("Rojo", EFECTO, [[0, 255, 0]] * device.LED_COUNT, [])
        disenos.guardar("Azul", dict(EFECTO, brightness=2),
                        [[0, 0, 255]] * device.LED_COUNT, None)
        self.assertEqual(disenos.nombres(), ["Azul", "Rojo"])
        leido = disenos.leer("Rojo")
        self.assertEqual(leido["effect"]["mode"], 0x14)
        self.assertEqual(len(leido["colors"]), device.LED_COUNT)
        self.assertEqual(leido["colors"][0], [0, 255, 0])
        self.assertTrue(disenos.borrar("Rojo"))
        self.assertFalse(disenos.borrar("Rojo"))
        self.assertIsNone(disenos.leer("Rojo"))
        self.assertEqual(disenos.nombres(), ["Azul"])

    def test_leer_fallido_no_explota(self):
        self.assertIsNone(disenos.leer("no existe"))
        self.assertIsNone(disenos.leer(None))
        self.assertEqual(disenos.todos(), {})

    def test_to_editor_sanitiza(self):
        dis = disenos.to_design({"luces": EFECTO, "colores": [[5, 0, 0]] * device.LED_COUNT,
                                 "secciones": []})
        data = disenos.to_editor(dis)
        self.assertEqual(data["luces"]["mode"], 0x14)
        self.assertEqual(data["luces"]["color"], [255, 0, 0])
        self.assertEqual(data["colores"][0], (5, 0, 0))
        self.assertIsNone(data["secciones"])

    def test_to_editor_sin_colores_si_no_es_personalizado(self):
        dis = {"effect": dict(EFECTO, mode=0x05), "colors": [[9, 9, 9]] * device.LED_COUNT,
               "secciones": []}
        data = disenos.to_editor(dis)
        self.assertIsNone(data["colores"])      # Respiración no usa el mapa


class Resolver(ConCarpetaTemporal):
    REGLA = {"luces": dict(EFECTO, brightness=1), "colores": None,
             "secciones": None, "g": {"1": 2, "2": None}}

    def test_sin_diseño_queda_igual(self):
        self.assertEqual(disenos.resolver(self.REGLA), self.REGLA)

    def test_con_diseño_usa_su_contenido(self):
        disenos.guardar("Fiesta", dict(EFECTO, brightness=4, mode=0x05),
                        [[1, 2, 3]] * device.LED_COUNT, [])
        regla = {**self.REGLA, "diseno": "Fiesta"}
        resuelta = disenos.resolver(regla)
        self.assertEqual(resuelta["luces"]["brightness"], 4)
        self.assertEqual(resuelta["luces"]["mode"], 0x05)
        self.assertIsNone(resuelta["colores"])   # modo Respiración: sin mapa
        self.assertEqual(resuelta["g"], self.REGLA["g"])   # las G no se tocan

    def test_retoques_al_diseño_llegan_solos(self):
        disenos.guardar("Fiesta", EFECTO, [], None)
        regla = {**self.REGLA, "diseno": "Fiesta"}
        disenos.guardar("Fiesta", dict(EFECTO, brightness=0, color=[0, 255, 0]), [], None)
        self.assertEqual(disenos.resolver(regla)["luces"]["brightness"], 0)

    def test_diseño_borrado_usa_la_copia_guardada(self):
        disenos.guardar("Fiesta", EFECTO, [], None)
        regla = {**self.REGLA, "diseno": "Fiesta"}
        disenos.borrar("Fiesta")
        self.assertEqual(disenos.resolver(regla)["luces"]["brightness"], 1)


class ReglasYPerfiles(ConCarpetaTemporal):
    def test_sanitize_conserva_la_referencia(self):
        regla = {"exe": "JUEGO.EXE", "diseno": "  Fiesta ", "luces": EFECTO,
                 "colores": None, "g": {"1": 0}}
        limpia = appprofiles.sanitizar_perfil(regla)
        self.assertEqual(limpia["diseno"], "Fiesta")
        self.assertIsNone(appprofiles.sanitizar_perfil({"luces": EFECTO})["diseno"])
        self.assertIsNone(appprofiles.sanitizar_perfil(
            {"diseno": "   ", "luces": EFECTO})["diseno"])

    def test_perfil_conserva_diseño_y_programa(self):
        data = {"luces": EFECTO, "colores": None, "secciones": None,
                "g": {"1": None}, "diseno": "Fiesta", "programa": "  JUEGO.EXE "}
        limpio = Perfiles.sanitize(data)
        self.assertEqual(limpio["diseno"], "Fiesta")
        self.assertEqual(limpio["programa"], "juego.exe")
        self.assertNotIn("exe", limpio)
        self.assertIsNone(Perfiles.sanitize({"luces": EFECTO})["programa"])

    def test_perfiles_viejos_siguen_cargando(self):
        import json
        theme.APP_DIR.mkdir(parents=True, exist_ok=True)
        (theme.APP_DIR / "perfiles.json").write_text(json.dumps({
            "format": "yama-control/perfiles/1",
            "perfiles": {"Viejo": {"luces": EFECTO, "colores": None,
                                   "g": {"1": 0}}}}), encoding="utf-8")
        perfiles = Perfiles()
        self.assertIn("Viejo", perfiles.nombres())
        self.assertIsNone(perfiles.get("Viejo")["diseno"])


class Grupos(ConCarpetaTemporal):
    def setUp(self):
        super().setUp()
        self._grupos = dict(layout.GROUPS)

    def tearDown(self):
        layout.GROUPS.clear()
        layout.GROUPS.update(self._grupos)
        super().tearDown()

    def test_guardar_y_recargar_un_grupo(self):
        layout.guardar_grupo("Multimedia", [130, 131, 999, "x", 130])
        self.assertEqual(layout.GROUPS["Multimedia"], [130, 131])
        layout.GROUPS.pop("Multimedia")            # como si el programa se cierra
        self.assertNotIn("Multimedia", layout.GROUPS)
        layout.cargar_grupos_extra()
        self.assertEqual(layout.GROUPS["Multimedia"], [130, 131])

    def test_grupo_vacio_no_se_guarda(self):
        layout.guardar_grupo("Nada", ["x", []])
        self.assertNotIn("Nada", layout.GROUPS)
        layout.cargar_grupos_extra()
        self.assertNotIn("Nada", layout.GROUPS)

    def test_archivo_basura_no_cae(self):
        layout.EXTRA_GROUPS_FILE.parent.mkdir(parents=True, exist_ok=True)
        layout.EXTRA_GROUPS_FILE.write_text("{no es json", encoding="utf-8")
        layout.cargar_grupos_extra()               # no explota, no agrega nada


if __name__ == "__main__":
    unittest.main()
