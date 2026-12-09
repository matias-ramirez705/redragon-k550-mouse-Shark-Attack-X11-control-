"""Tests del motor de perfiles por programa (arranca/cierra, cola, al cerrarse)."""
import unittest

from yama import appprofiles


class MotorBase(unittest.TestCase):
    def setUp(self):
        self.motor = appprofiles.MotorProgramas()
        self.motor.mapa({
            "juego.exe": {"perfil": "The Finals", "destino": 2},
            "steam.exe": {"perfil": "Steam", "destino": 1},
        })

    def evento_inicio(self, exe, activo=0):
        return self.motor.inicio(exe, activo)

    def test_inicio_del_primero_aplica(self):
        inst = self.evento_inicio("juego.exe", activo=0)
        self.assertEqual(inst, {"hacer": "aplicar", "exe": "juego.exe",
                                "perfil": "The Finals", "destino": 2})

    def test_segundo_se_encola(self):
        self.evento_inicio("juego.exe", activo=0)
        self.assertIsNone(self.evento_inicio("steam.exe"))
        self.assertIsNone(self.evento_inicio("steam.exe"))    # no se repite
        self.assertEqual(self.motor.cola, ["steam.exe"])
        self.assertEqual(self.motor.dueno, "juego.exe")

    def test_no_vigilado_se_ignora(self):
        self.assertIsNone(self.evento_inicio("bloc.exe"))
        self.assertIsNone(self.motor.fin("bloc.exe"))

    def test_cerrar_dueno_aplica_el_perfil_de_cierre(self):
        """Sin cola: se aplica el perfil elegido «al cerrarse» de ese programa."""
        self.motor.mapa({
            "juego.exe": {"perfil": "The Finals", "destino": 2,
                          "al_cerrar": "Trabajo", "al_cerrar_destino": 0},
            "steam.exe": {"perfil": "Steam", "destino": 1},
        })
        self.evento_inicio("juego.exe", activo=0)
        inst = self.motor.fin("juego.exe")
        self.assertEqual(inst, {"hacer": "aplicar", "exe": "juego.exe",
                                "perfil": "Trabajo", "destino": 0,
                                "motivo": "cierre"})
        self.assertIsNone(self.motor.dueno)

    def test_cerrar_dueno_sin_perfil_de_cierre_no_hace_nada(self):
        """«Al cerrarse: Nada»: el teclado se queda como está."""
        self.evento_inicio("juego.exe", activo=0)
        self.assertIsNone(self.motor.fin("juego.exe"))
        self.assertIsNone(self.motor.dueno)
        self.assertEqual(self.motor.cola, [])

    def test_la_cola_manda_antes_que_el_cierre(self):
        """Quedaba otro programa abierto: manda el suyo, no el de cierre."""
        self.motor.mapa({
            "juego.exe": {"perfil": "The Finals", "destino": 2,
                          "al_cerrar": "Trabajo", "al_cerrar_destino": 0},
            "steam.exe": {"perfil": "Steam", "destino": 1,
                          "al_cerrar": "Trabajo", "al_cerrar_destino": 0},
        })
        self.evento_inicio("juego.exe", activo=0)
        self.evento_inicio("steam.exe")
        inst = self.motor.fin("juego.exe")
        self.assertEqual(inst["hacer"], "siguiente")
        self.assertEqual(inst["perfil"], "Steam")
        self.assertEqual(self.motor.dueno, "steam.exe")
        inst = self.motor.fin("steam.exe")            # ya sin cola: el cierre
        self.assertEqual(inst["hacer"], "aplicar")
        self.assertEqual(inst["perfil"], "Trabajo")
        self.assertEqual(inst["motivo"], "cierre")

    def test_cerrar_uno_de_la_cola_no_hace_nada(self):
        self.evento_inicio("juego.exe", activo=0)
        self.evento_inicio("steam.exe")
        self.assertIsNone(self.motor.fin("steam.exe"))
        self.assertEqual(self.motor.dueno, "juego.exe")
        self.assertEqual(self.motor.cola, [])

    def test_reabrir_con_todo_cargado(self):
        """La segunda vez el «aplicar» sale igual: quien escribe decide que
        no hay nada que tocar (las escrituras son por diferencia)."""
        self.evento_inicio("juego.exe", activo=0)
        self.motor.fin("juego.exe")
        inst = self.evento_inicio("juego.exe", activo=1)
        self.assertEqual(inst["hacer"], "aplicar")

    def test_mapa_nuevo_saca_al_dueno(self):
        """El que manda deja de vigilarse (su perfil se desactivó): como si
        se cerrara, se aplica su perfil «al cerrarse»."""
        self.motor.mapa({
            "juego.exe": {"perfil": "The Finals", "destino": 2,
                          "al_cerrar": "Trabajo", "al_cerrar_destino": 0},
            "steam.exe": {"perfil": "Steam", "destino": 1},
        })
        self.evento_inicio("juego.exe", activo=0)
        self.evento_inicio("steam.exe")
        inst = self.motor.mapa({"steam.exe": {"perfil": "Steam", "destino": 1}})
        self.assertEqual(inst["hacer"], "aplicar")
        self.assertEqual(inst["perfil"], "Trabajo")
        self.assertEqual(inst["motivo"], "cierre")
        self.assertEqual(inst["exe"], "juego.exe")
        self.assertIsNone(self.motor.dueno)
        self.assertEqual(self.motor.cola, [])
        self.assertEqual(self.motor.vigilar(), {"steam.exe"})

    def test_mapa_saca_al_dueno_sin_cierre_no_hace_nada(self):
        self.evento_inicio("juego.exe", activo=0)
        self.assertIsNone(self.motor.mapa({}))
        self.assertIsNone(self.motor.dueno)

    def test_mapa_con_el_dueno_dentro_no_hace_nada(self):
        self.evento_inicio("juego.exe", activo=0)
        self.assertIsNone(self.motor.mapa({"juego.exe": {"perfil": "Juego", "destino": 1}}))
        self.assertEqual(self.motor.dueno, "juego.exe")    # sigue al mando

    def test_reset(self):
        self.evento_inicio("juego.exe", activo=0)
        self.motor.reset()
        self.assertIsNone(self.motor.dueno)
        self.assertEqual(self.motor.cola, [])


class SanitizarPerfil(unittest.TestCase):
    def test_forma(self):
        limpio = appprofiles.sanitizar_perfil({
            "luces": {"mode": 20, "brightness": 9, "speed": -1, "direction": 0,
                      "random": 0, "color": [999, 0, 0]},
            "colores": [[1, 2, 3], ["x"]],
            "secciones": None, "g": {"1": 4, "2": None, "3": "accion:x"},
            "diseno": "  Mi diseño ", "programa": "JUEGO.EXE ", "destino": 2,
            "al_cerrar": "  Trabajo "})
        self.assertEqual(limpio["luces"]["brightness"], 9)
        self.assertEqual(limpio["luces"]["color"], [255, 0, 0])
        self.assertEqual(limpio["colores"][0], [1, 2, 3])
        self.assertEqual(limpio["g"]["1"], 4)
        self.assertIsNone(limpio["g"]["2"])
        self.assertIsNone(limpio["g"]["3"])       # una acción no es una macro
        self.assertEqual(limpio["diseno"], "Mi diseño")
        self.assertEqual(limpio["programa"], "juego.exe")
        self.assertEqual(limpio["destino"], 2)
        self.assertEqual(limpio["al_cerrar"], "Trabajo")

    def test_colores_vacios_y_destino_raro(self):
        limpio = appprofiles.sanitizar_perfil({})
        self.assertIsNone(limpio["colores"])
        self.assertIsNone(limpio["diseno"])
        self.assertIsNone(limpio["programa"])
        self.assertIsNone(limpio["destino"])
        self.assertIsNone(limpio["al_cerrar"])
        limpio = appprofiles.sanitizar_perfil({"destino": "P2", "al_cerrar": "  "})
        self.assertIsNone(limpio["destino"])
        self.assertIsNone(limpio["al_cerrar"])

    def test_el_estado_activo(self):
        """Un perfil desactivado existe igual, pero su programa no lo aplica."""
        self.assertIs(appprofiles.sanitizar_perfil({})["activo"], True)
        self.assertIs(appprofiles.sanitizar_perfil({"activo": False})["activo"], False)
        self.assertIs(appprofiles.sanitizar_perfil({"activo": 0})["activo"], False)
        self.assertIs(appprofiles.sanitizar_perfil({"activo": "x"})["activo"], True)


class RunningExes(unittest.TestCase):
    def test_parsea_tasklist(self):
        salida = ('"app.exe","1234","Console","1","1 234 K"\r\n'
                  '"python.exe","99","Console","1","5 004 K"\r\n'
                  '"sinexe","1","Console","1","4 K"\r\n'
                  '"raro.dll","1","Console","1","4 K"\r\n')
        original = appprofiles.subprocess.run

        def falso(cmd, **kw):
            class R:
                stdout = salida
            return R()
        appprofiles.subprocess.run = falso
        try:
            if appprofiles.sys.platform == "win32":
                import unittest.mock as mock
                with mock.patch("subprocess.run", falso):
                    nombres = appprofiles.running_exes()
            else:
                nombres = appprofiles.running_exes()
        finally:
            appprofiles.subprocess.run = original
        self.assertIn("app.exe", nombres)
        self.assertIn("python.exe", nombres)
        self.assertIn("sinexe.exe", nombres)      # sin .exe se completa
        self.assertNotIn("raro.dll", nombres)     # con punto raro no se ofrece


if __name__ == "__main__":
    unittest.main()
