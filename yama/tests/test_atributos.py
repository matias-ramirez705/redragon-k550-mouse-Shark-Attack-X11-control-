"""Que nadie llame a un método propio que no existe (``self.algo``).

El error que cerraba el programa en Windows (``command=self._arranque_cambiado``
— el método se llama ``_arranque_cambiada``: una errata) no lo cazaban las
pruebas: esa casilla solo se construye en Windows (``if vigia.SOPORTADO``),
así que en Linux nunca se ejecutaba su línea. Estas pruebas no arrancan
nada: leen el código con ``ast`` y comprueban que cada ``self.algo`` que
se lee esté definido en la propia clase, en una clase madre nuestra, o que
sea de los de Tk/ttk y compañía (la lista congelada ``EXTERNOS``, como las
funciones de Windows de ``test_win32``).
"""
import ast
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parent.parent          # la carpeta yama/

# Métodos y atributos que ponen las clases de fuera (Tk, ttk, threading…):
# congelados tras revisarlos uno a uno en la documentación (los que de
# verdad existen). Si la prueba falla con un nombre que sí existe de
# verdad, compruébalo y agrégalo aquí.
EXTERNOS = frozenset({
    # tkinter.Misc / Wm (widgets y ventanas)
    "after", "after_cancel", "bind", "configure", "destroy", "focus_get",
    "focus_set", "option_add", "update_idletasks", "wait_window",
    "geometry", "grab_set", "resizable", "title", "transient",
    "winfo_height", "winfo_ismapped", "winfo_reqheight", "winfo_reqwidth",
    "winfo_toplevel", "winfo_width",
    # tkinter.Canvas (la vista del teclado)
    "coords", "create_rectangle", "create_text", "delete", "itemconfigure",
    # threading.Thread (los vigilantes)
    "ident", "is_alive",
})


def _clases_de(arbol):
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ClassDef):
            yield nodo


def _leidos_y_definidos(clase):
    """(definidos, [(atributo leído, línea)]) de una clase.

    Definido es un método de la clase o un ``self.X = …`` en cualquiera de
    sus métodos (también dentro de funciones anidadas y lambdas). Los
    atributos de clase (``X = …`` en el cuerpo de la clase, y los campos
    de los ``@dataclass``) también cuentan: leerlos con ``self.X`` es
    Python de siempre.
    """
    definidos, leidos = set(), []
    for nodo in ast.walk(clase):
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            definidos.add(nodo.name)
        elif (isinstance(nodo, ast.Attribute)
              and isinstance(nodo.value, ast.Name)
              and nodo.value.id == "self"):
            if isinstance(nodo.ctx, ast.Store):
                definidos.add(nodo.attr)
            elif isinstance(nodo.ctx, ast.Load):
                leidos.append((nodo.attr, nodo.lineno))
    for sentencia in clase.body:
        if isinstance(sentencia, ast.Assign):
            for destino in sentencia.targets:
                if isinstance(destino, ast.Name):
                    definidos.add(destino.id)
        elif (isinstance(sentencia, ast.AnnAssign)
                and isinstance(sentencia.target, ast.Name)):
            definidos.add(sentencia.target.id)
    return definidos, leidos


def _revisar_texto(texto, externos=EXTERNOS, globales=None):
    """[(clase, atributo, línea)] con ``self.X`` leído y nunca definido.

    Los gemelos de Windows/Linux (dos clases con el mismo nombre en el
    mismo archivo, como ``GanchoTeclado`` en vigia.py) comparten lo
    definido: uno no debe hacer fracasar al otro. ``globales`` es
    {nombre de clase → definidos} de TODOS los archivos, para las clases
    madres que viven en otro módulo (como ``SectionPicker``, que hereda
    de ``KeyboardView`` en lighting.py).
    """
    clases = list(_clases_de(ast.parse(texto)))
    por_nombre = {}                       # nombre → [(definidos, bases)]
    for c in clases:
        definidos, _ = _leidos_y_definidos(c)
        bases = [b.id for b in c.bases if isinstance(b, ast.Name)]
        por_nombre.setdefault(c.name, []).append((definidos, bases))
    # las clases madres de este archivo aportan lo suyo (unión cerrada)
    for _ in range(len(clases) + 1):
        cambio = False
        for registros in por_nombre.values():
            for definidos, bases in registros:
                for base in bases:
                    herencia = por_nombre.get(base)
                    if not herencia:
                        continue
                    todo = set()
                    for d, _ in herencia:
                        todo |= d
                    if not todo <= definidos:
                        definidos |= todo
                        cambio = True
        if not cambio:
            break
    errores = []
    for c in clases:
        definidos, leidos = _leidos_y_definidos(c)
        bases = [b.id for b in c.bases if isinstance(b, ast.Name)]
        permitidos = set(definidos) | set(externos)
        for base in bases:               # los gemelos ya heredaron lo suyo
            for d, _ in por_nombre.get(base, []):
                permitidos |= d
            if globales and base in globales:   # madre en otro módulo
                permitidos |= globales[base]
        for attr, linea in leidos:
            if attr not in permitidos:
                errores.append((c.name, attr, linea))
    return errores


def _errores_del_proyecto():
    # primera vuelta: qué define cada clase, por nombre, en todos lados
    globales = {}
    for py in BASE.glob("*.py"):
        for c in _clases_de(ast.parse(py.read_text(encoding="utf-8"))):
            definidos, _ = _leidos_y_definidos(c)
            globales.setdefault(c.name, set()).update(definidos)
    # segunda vuelta: la revisión de verdad
    fallos = []
    for py in sorted(BASE.glob("*.py")):
        for clase, attr, linea in _revisar_texto(py.read_text(encoding="utf-8"),
                                                 globales=globales):
            fallos.append((f"yama/{py.name}", clase, attr, linea))
    return fallos


def test_los_self_apuntan_a_algo_definido():
    fallos = _errores_del_proyecto()
    assert not fallos, (
        "self.X leído pero nunca definido (erratas como «_arranque_cambiado» "
        "en vez de «_arranque_cambiada»):\n    "
        + "\n    ".join(
            f"{archivo}:{linea}: {clase} lee self.{attr}"
            for archivo, clase, attr, linea in sorted(fallos))
        + "\n\nSi el nombre sí existe (lo pone Tk/ttk u otra clase de "
          "fuera), está en la lista EXTERNOS de este archivo: revísalo y "
          "agrégalo.")


def test_el_detector_encuentra_las_erratas():
    texto = """
class Madre:
    def __init__(self):
        self._lista = []
        self.contador = 0

    def metodo(self):
        return self._lista + self.contador


class Hija(Madre):
    def leer(self):
        return self._lista          # de la madre: bien


class Rota:
    def __init__(self):
        self._total = 0

    def sumar(self, n):
        self._total += n
        return self._totla + self._total + self.arranque_cambiado
"""
    fallos = _revisar_texto(texto, externos=set())
    assert sorted((c, a) for c, a, _ in fallos) == [
        ("Rota", "_totla"), ("Rota", "arranque_cambiado")], fallos


def test_se_revisa_alguna_cosa():
    # que el escaneo no haya quedado vacío por un cambio de nombres
    clases = sum(sum(1 for _ in _clases_de(ast.parse(py.read_text(encoding="utf-8"))))
                 for py in BASE.glob("*.py"))
    assert clases > 20, clases
