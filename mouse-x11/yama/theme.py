"""Colores de la interfaz y utilidades compartidas entre pestañas."""
import json
import os
import subprocess
import sys
from pathlib import Path

BG, PANEL, FG, MUTED, ACCENT = "#1e1f22", "#2b2d31", "#e6e6e6", "#a0a0a0", "#c62828"
FIELD = "#3a3c42"
APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "yama-control"
# La raíz del repositorio (donde vive el icono.ico que se puede cambiar).
REPO_DIR = Path(__file__).resolve().parent.parent
ICONO = REPO_DIR / "icono.ico"

AJUSTES_FILE = APP_DIR / "ajustes.json"


def cargar_ajustes() -> dict:
    """Ajustes de la ventana: {"bandeja": True, "arranque": False}."""
    try:
        data = json.loads(AJUSTES_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


def guardar_ajustes(ajustes: dict):
    APP_DIR.mkdir(parents=True, exist_ok=True)
    AJUSTES_FILE.write_text(json.dumps(ajustes, indent=1, ensure_ascii=False),
                            encoding="utf-8")


def abrir_carpeta(path) -> str | None:
    """Abre una carpeta en el explorador de archivos del sistema.

    Devuelve None si todo fue bien; si no, un mensaje de error para mostrar
    (la carpeta existe pero el explorador no arrancó).
    """
    path = Path(path)
    try:
        if sys.platform == "win32":
            os.startfile(str(path))          # solo existe en Windows
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return None
    except OSError as e:
        return str(e)


def hex_color(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb)


def parse_hex(text: str):
    """'#ff8000' o 'ff8000' → (255, 128, 0); None si no es válido."""
    text = text.strip().lstrip("#")
    if len(text) != 6:
        return None
    try:
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def text_color(rgb) -> str:
    r, g, b = rgb
    return "#000000" if (r * 299 + g * 587 + b * 114) / 1000 > 140 else "#ffffff"
