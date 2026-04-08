"""
Paleta de colores del tema activo.

Los valores se leen de config/.active_palette.json, archivo que main.py
escribe al arrancar a partir de la seccion "palette" del tema activo en
config/themes.json.

Para anadir o cambiar un tema basta con editar themes.json.
No hay que tocar ningun archivo Python.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

if getattr(sys, 'frozen', False):
    _PALETTE_FILE = Path(sys.executable).parent / 'config' / '.active_palette.json'
else:
    _PALETTE_FILE = Path(__file__).parent / '.active_palette.json'

# Valores Andromeda como respaldo (primera ejecucion o archivo ausente)
_DEFAULTS: dict[str, str] = {
    'BG':           '#23262E',
    'PANEL':        '#1C1F26',
    'ELEVATED':     '#262A33',
    'BORDER':       '#313640',
    'SELECTION':    '#3D4351',
    'TEXT':         '#D5CED9',
    'MUTED':        '#5C6370',
    'ACCENT':       '#00E8C6',
    'ACCENT_HOVER': '#00C4A7',
    'ACCENT_TEXT':  '#1C1F26',
    'DANGER':       '#F92672',
    'DANGER_HOVER': '#D01F5E',
    'WARNING':      '#FFE66D',
    'SUCCESS':      '#89CA78',
    'PURPLE':       '#C74DED',
    'INFO':         '#4FC3F7',
    'AUDIO':        '#E040FB',
    'VIDEO':        '#FF6E40',
    'ERROR':        '#F07178',
    'WHITE':        '#FFFFFF',
    'DISABLED':     '#858585',
    'POSTPONED':       '#4A4A4A',
    'ROW_EVEN_LIGHT':  '#FFFFFF',
    'ROW_ODD_LIGHT':   '#F3F4F6',
}


def _load() -> dict[str, str]:
    try:
        data = json.loads(_PALETTE_FILE.read_text(encoding='utf-8'))
        return {**_DEFAULTS, **data}   # defaults cubren claves faltantes
    except Exception:
        return _DEFAULTS.copy()


_p = _load()

BG           = _p['BG']
PANEL        = _p['PANEL']
ELEVATED     = _p['ELEVATED']
BORDER       = _p['BORDER']
SELECTION    = _p['SELECTION']
TEXT         = _p['TEXT']
MUTED        = _p['MUTED']
ACCENT       = _p['ACCENT']
ACCENT_HOVER = _p['ACCENT_HOVER']
ACCENT_TEXT  = _p['ACCENT_TEXT']
DANGER       = _p['DANGER']
DANGER_HOVER = _p['DANGER_HOVER']
WARNING      = _p['WARNING']
SUCCESS      = _p['SUCCESS']
PURPLE       = _p['PURPLE']
INFO         = _p['INFO']
AUDIO        = _p['AUDIO']
VIDEO        = _p['VIDEO']
ERROR        = _p['ERROR']
WHITE        = _p['WHITE']
DISABLED     = _p['DISABLED']
POSTPONED      = _p['POSTPONED']
ROW_EVEN_LIGHT = _p['ROW_EVEN_LIGHT']
ROW_ODD_LIGHT  = _p['ROW_ODD_LIGHT']
