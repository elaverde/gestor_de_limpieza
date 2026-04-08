"""
Carga temas desde config/themes.json (array de temas).

Cada tema debe tener:
  "name"    -> identificador legible
  "palette" -> dict con los colores de la paleta (leidos por palette.py)
  resto     -> configuracion de widgets CTk (pasada a set_default_color_theme)

Para agregar un nuevo tema basta con anadir un objeto al array en themes.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# En modo onefile (PyInstaller) los archivos escribibles deben ir junto al .exe,
# no en _MEIPASS que es de solo lectura.
if getattr(sys, 'frozen', False):
    _CONFIG_DIR = Path(sys.executable).parent / 'config'
else:
    _CONFIG_DIR = Path(__file__).parent

_THEMES_FILE   = (Path(sys._MEIPASS) / 'config' / 'themes.json'
                  if getattr(sys, 'frozen', False)
                  else _CONFIG_DIR / 'themes.json')
_CACHE_FILE    = _CONFIG_DIR / '.active_theme.json'
_PALETTE_FILE  = _CONFIG_DIR / '.active_palette.json'


def _load_all() -> list[dict]:
    with open(_THEMES_FILE, encoding='utf-8') as f:
        return json.load(f)


def get_theme_names() -> list[str]:
    """Devuelve los nombres de todos los temas disponibles."""
    return [t['name'] for t in _load_all()]


def activate_theme(name: str) -> str:
    """
    Busca el tema por nombre, escribe:
      - .active_theme.json  -> colores de widgets CTk
      - .active_palette.json -> colores de paleta para palette.py

    Returns:
        Ruta absoluta al archivo .active_theme.json.
    """
    themes = _load_all()
    theme  = next((t for t in themes if t['name'] == name), themes[0])

    # Paleta separada del resto
    palette  = theme.get('palette', {})
    ctk_data = {k: v for k, v in theme.items() if k not in ('name', 'palette')}

    with open(_CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(ctk_data, f, indent=2, ensure_ascii=False)

    with open(_PALETTE_FILE, 'w', encoding='utf-8') as f:
        json.dump(palette, f, indent=2, ensure_ascii=False)

    return str(_CACHE_FILE)
