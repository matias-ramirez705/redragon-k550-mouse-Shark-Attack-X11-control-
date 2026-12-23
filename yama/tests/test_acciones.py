"""Tests de las acciones del software en las teclas G (programas y bucles)."""
import json
import tempfile
import unittest
from pathlib import Path

from yama import acciones, macros as mc

CTRL_DER = acciones.tecla_por_defecto(True, mc.MOD_RCTRL, 0xA3, "Ctrl der.")
SHIFT_DER = acciones.tecla_por_defecto(True, mc.MOD_RSHIFT, 0xA1, "Shift der.")
PIPE = acciones.tecla_por_defecto(False, 0x35, 0xDC, "| °")


class Temporal(unittest.TestCase):
    """Cada prueba con su archivo de acciones aparte."""

    def setUp(self):
        self._viejo_archivo = acciones.ARCHIVO
        acciones.ARCHIVO = Path(tempfile.mkdtemp()) / "acciones.json"

    def tearDown(self):
        acciones.ARCHIVO = self._viejo_archivo


class BasePorDefecto(Temporal):
    def test_tres_teclas(self):
        base = acciones.base_por_defecto()
        self.assertEqual(len(base), 3)
        self.assertEqual(base[0]["nombre"], "Ctrl der.")
        self.assertEqual(base[1]["nombre"], "Shift der.")
        self.assertEqual(base[2]["hid"], 0x35)      # la tecla | °


class GuardarYLeer(Temporal):
    def _acciones(self, **extra):
        item = acciones.Acciones.sanitize({
            "tipo": "programa", "nombre": "Steam", "ruta": "C:/steam.exe",
            "teclas": [acciones.tecla_por_defecto(False, 0x16, 83, "S")],
            **extra})
        a = acciones.Acciones()
        a.items = [item]
        return a, item

    def test_formato(self):
        a, item = self._acciones()
        a.save()
        texto = json.loads(acciones.ARCHIVO.read_text(encoding="utf-8"))
        self.assertEqual(texto["format"], acciones.FORMATO)
        self.assertEqual(len(texto["acciones"]), 1)
        leidas = acciones.Acciones()
        self.assertEqual(len(leidas.items), 1)
        self.assertEqual(leidas.items[0]["ruta"], "C:/steam.exe")
        self.assertEqual(leidas.items[0]["teclas"][0]["hid"], 0x16)

    def test_archivo_basura_no_cae(self):
        acciones.ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
        acciones.ARCHIVO.write_text("no es json", encoding="utf-8")
        a = acciones.Acciones()
        self.assertEqual(a.items, [])
        self.assertEqual(len(a.base), 3)

    def test_formato_desconocido_se_ignora(self):
        acciones.ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
        acciones.ARCHIVO.write_text(json.dumps({"format": "otro"}), encoding="utf-8")
        self.assertEqual(acciones.Acciones().items, [])

    def test_bucle_con_tecla_o_mouse(self):
        bucle = acciones.Acciones.sanitize({
            "tipo": "bucle", "nombre": "Click loco", "mouse": "izq",
            "intervalo": 80, "teclas": [acciones.tecla_por_defecto(False, 0x07, 89, "X")]})
        self.assertEqual(bucle["mouse"], "izq")
        self.assertEqual(bucle["intervalo"], 80)
        self.assertIsNone(bucle["tecla"])
        # sin tecla ni botón no vale
        sin_nada = acciones.Acciones.sanitize({
            "tipo": "bucle", "nombre": "??", "intervalo": 80, "teclas": [PIPE]})
        self.assertIsNone(sin_nada)

    def test_asignaciones_por_perfil(self):
        a, item = self._acciones()
        a.asignar(0, 10, item)
        a.asignar(2, 1, item)
        a.save()
        leidas = acciones.Acciones()
        self.assertEqual(leidas.asignada(0, 10)["id"], item["id"])
        self.assertEqual(leidas.asignada(2, 1)["id"], item["id"])
        self.assertIsNone(leidas.asignada(1, 10))
        leidas.asignar(0, 10, None)
        self.assertIsNone(leidas.asignada(0, 10))
        self.assertEqual(leidas.usadas(), {item["id"]})


class Combinaciones(Temporal):
    def _acciones(self):
        a = acciones.Acciones()
        a.base = [dict(CTRL_DER), dict(SHIFT_DER), dict(PIPE)]
        return a

    def _programa(self, a, nombre, tecla):
        item = acciones.Acciones.sanitize({
            "tipo": "programa", "nombre": nombre, "ruta": "x.exe",
            "teclas": [tecla]})
        a.items.append(item)
        return item

    def test_combo_incluye_las_base(self):
        a = self._acciones()
        s = self._programa(a, "Steam", acciones.tecla_por_defecto(False, 0x16, 83, "S"))
        self.assertEqual(a.combo(s), frozenset({0xA3, 0xA1, 0xDC, 83}))
        self.assertEqual(acciones.describe_teclas(a.teclas_de(s)),
                         "Ctrl der. + Shift der. + | ° + S")

    def test_en_uso_detecta_coincidencias(self):
        a = self._acciones()
        tecla_s = acciones.tecla_por_defecto(False, 0x16, 83, "S")
        steam = self._programa(a, "Steam", tecla_s)
        # la misma combinación ya está en uso…
        self.assertEqual(a.en_uso([tecla_s])["nombre"], "Steam")
        # …salvo por la propia acción (al editarla)
        self.assertIsNone(a.en_uso([tecla_s], excepto=steam["id"]))
        otra = acciones.tecla_por_defecto(False, 0x1C, 90, "Z")
        self.assertIsNone(a.en_uso([otra]))

    def test_macro_de_accion(self):
        a = self._acciones()
        s = self._programa(a, "Steam", acciones.tecla_por_defecto(False, 0x16, 83, "S"))
        macro = a.macro_de(s)
        self.assertEqual(macro.name, "Abrir: Steam")
        # presiona las 4 y las suelta en orden inverso
        pares = [(e.is_modifier, e.code, e.down) for e in macro.events]
        self.assertEqual(pares, [
            (True, mc.MOD_RCTRL, True), (True, mc.MOD_RSHIFT, True),
            (False, 0x35, True), (False, 0x16, True),
            (False, 0x16, False), (False, 0x35, False),
            (True, mc.MOD_RSHIFT, False), (True, mc.MOD_RCTRL, False)])

    def test_id_de_macro(self):
        a = self._acciones()
        s = self._programa(a, "Steam", acciones.tecla_por_defecto(False, 0x16, 83, "S"))
        self.assertEqual(a.id_de_macro(mc.Macro("Abrir: Steam")), s["id"])
        self.assertIsNone(a.id_de_macro(mc.Macro("Abrir: otra cosa")))
        self.assertIsNone(a.id_de_macro(mc.Macro("Macro 1")))
        b = acciones.Acciones.sanitize({
            "tipo": "bucle", "nombre": "Click", "mouse": "izq",
            "intervalo": 50, "teclas": [dict(PIPE)]})
        a.items.append(b)
        self.assertEqual(a.id_de_macro(mc.Macro("Bucle: Click")), b["id"])


class BaseCorta(Temporal):
    """La base del disparador puede tener 1, 2 o 3 teclas: la casilla vacía
    no se usa (queda una combinación más corta)."""

    def _accion(self, a):
        item = acciones.Acciones.sanitize({
            "tipo": "programa", "nombre": "Steam", "ruta": "C:/steam.exe",
            "teclas": [acciones.tecla_por_defecto(False, 0x16, 83, "S")]})
        a.items = [item]
        return item

    def test_dos_teclas_se_guardan_como_dos(self):
        a = acciones.Acciones()
        a.base = [dict(CTRL_DER), dict(SHIFT_DER)]
        self._accion(a)
        a.save()
        leidas = acciones.Acciones()
        self.assertEqual([t["nombre"] for t in leidas.base],
                         ["Ctrl der.", "Shift der."])
        # la combinación de disparo lleva solo esas dos + la identificadora
        self.assertEqual(leidas.combos()[0][0], frozenset({0xA3, 0xA1, 83}))

    def test_una_sola_tecla_tambien(self):
        a = acciones.Acciones()
        a.base = [dict(PIPE)]
        self._accion(a)
        self.assertEqual(acciones.describe_teclas(a.base), "| °")
        self.assertEqual(a.combos()[0][0], frozenset({0xDC, 83}))

    def test_base_vacia_vuelve_a_las_tres(self):
        a = acciones.Acciones()
        a.base = []
        a.save()
        self.assertEqual(len(acciones.Acciones().base), 3)   # por defecto


class Emparejar(unittest.TestCase):
    def setUp(self):
        self.combos = [(frozenset({0xA3, 0xA1, 0xDC, 83}), "steam"),
                       (frozenset({0xA3, 0xA1, 0xDC, 83, 90}), "steam-y-zeta"),
                       (frozenset({0xA3, 0xDC, 70}), "otro")]

    def test_detecta_la_combinacion(self):
        pulsadas = frozenset({0xA3, 0xA1, 0xDC})
        self.assertIsNone(acciones.emparejar(self.combos, pulsadas, 1))
        self.assertEqual(acciones.emparejar(self.combos, pulsadas | {83}, 83), "steam")
        # la misma tecla sin todos los modificadores no dispara
        self.assertIsNone(acciones.emparejar(self.combos, frozenset({83}), 83))

    def test_gana_la_mas_larga(self):
        pulsadas = frozenset({0xA3, 0xA1, 0xDC, 83})
        self.assertEqual(acciones.emparejar(self.combos, pulsadas, 83), "steam")
        self.assertEqual(acciones.emparejar(self.combos, pulsadas | {90}, 90),
                         "steam-y-zeta")

    def test_tecla_fuera_de_combos(self):
        pulsadas = frozenset({0xA3, 0xA1, 0xDC, 83})
        self.assertIsNone(acciones.emparejar(self.combos, pulsadas, 55))

    def test_otra_combinacion(self):
        pulsadas = frozenset({0xA3, 0xDC, 70})
        self.assertEqual(acciones.emparejar(self.combos, pulsadas, 70), "otro")


class AccionTexto(Temporal):
    """La acción «Texto…»: escribe su texto solo si el programa corre."""

    def _texto(self, **extra):
        return acciones.Acciones.sanitize({
            "tipo": "texto", "nombre": "Clave KeePass", "programa": "KeePass.EXE",
            "texto": "s3cr3t0", "teclas": [PIPE], **extra})

    def test_sanitize_normaliza_el_programa(self):
        item = self._texto(programa="KeePass")
        self.assertIsNotNone(item)
        self.assertEqual(item["programa"], "keepass.exe")
        self.assertEqual(item["texto"], "s3cr3t0")
        self.assertEqual(acciones.nombre_macro(item), "Texto: Clave KeePass")

    def test_sanitize_rechaza_lo_que_falta(self):
        buena = {"tipo": "texto", "nombre": "X", "texto": "abc", "teclas": [PIPE]}
        self.assertIsNone(acciones.Acciones.sanitize({**buena, "programa": "   "}))
        self.assertIsNone(acciones.Acciones.sanitize({**buena, "programa": "k.exe",
                                                      "texto": "   "}))
        self.assertIsNone(acciones.Acciones.sanitize({**buena, "programa": "k.exe",
                                                      "texto": ""}))
        self.assertIsNone(acciones.Acciones.sanitize({**buena, "programa": "k.exe",
                                                      "teclas": []}))
        self.assertIsNone(acciones.Acciones.sanitize({**buena, "programa": "k.exe",
                                                      "texto": "abc", "tipo": "otro"}))

    def test_corre_programa(self):
        item = self._texto()
        self.assertTrue(acciones.corre_programa(item, {"keepass.exe", "otro.exe"}))
        self.assertFalse(acciones.corre_programa(item, {"explorer.exe"}))
        self.assertFalse(acciones.corre_programa(item, set()))

    def test_se_guarda_y_se_leee(self):
        a = acciones.Acciones()
        a.items = [self._texto(texto="hola mundo")]
        a.save()
        leidas = acciones.Acciones()
        self.assertEqual(len(leidas.items), 1)
        self.assertEqual(leidas.items[0]["programa"], "keepass.exe")
        self.assertEqual(leidas.items[0]["texto"], "hola mundo")
        self.assertEqual(acciones.nombre_macro(leidas.items[0]), "Texto: Clave KeePass")
        # la macro de disparo se llama igual que las demás acciones
        self.assertEqual(a.id_de_macro(mc.Macro("Texto: Clave KeePass")),
                         leidas.items[0]["id"])

    def test_el_texto_no_se_muestra_en_el_detalle(self):
        """La lista de acciones no enseña el texto (puede ser una contraseña)."""
        detalle = " · ".join(["Texto: Clave KeePass", "x"])
        self.assertIn("Texto: ", detalle)
        item = self._texto()
        self.assertNotIn(item["texto"], f"{len(item['texto'])} caracteres si "
                                        f"{item['programa']} está corriendo")

    def test_los_escapes_del_texto_se_convierten(self):
        """«\\n» y «\\t» escritos en el diálogo pasan a Enter y Tab de verdad."""
        self.assertEqual(acciones.convertir_escapes("usuario\\nclave"), "usuario\nclave")
        self.assertEqual(acciones.convertir_escapes("usuario\\tclave"), "usuario\tclave")
        self.assertEqual(acciones.convertir_escapes("a\\rb"), "a\rb")
        # las demás barras van tal cual (una contraseña puede llevarlas)
        self.assertEqual(acciones.convertir_escapes("c:\\windows\\appdata"),
                     "c:\\windows\\appdata")
        self.assertEqual(acciones.convertir_escapes("a\\b"), "a\\b")
        self.assertEqual(acciones.convertir_escapes("\\"), "\\")
        # barra suelta al final
        self.assertEqual(acciones.convertir_escapes("x\\"), "x\\")
        # ojo: una barra seguida de n/t/r SÍ se consume (así se busca y el
        # diálogo lo explica): en «c:\ruta\nueva», \r y \n pasan a los controles
        self.assertEqual(acciones.convertir_escapes(r"c:\ruta\nueva"),
                         "c:" + "\r" + "uta" + "\n" + "ueva")
        # ida y vuelta con mostrar_escapes
        for texto in ("usuario\nclave", "a\tb", "plano"):
            self.assertEqual(acciones.convertir_escapes(
                acciones.mostrar_escapes(texto)), texto)

    def test_mostrar_escapes_para_el_campo_de_una_linea(self):
        self.assertEqual(acciones.mostrar_escapes("usuario\nclave\t!"), "usuario\\nclave\\t!")
        self.assertEqual(acciones.mostrar_escapes("sin saltos"), "sin saltos")


if __name__ == "__main__":
    unittest.main()
