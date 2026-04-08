"""
Punto de entrada de la aplicacion.

Secuencia de arranque:
  1. Leer el tema guardado en la BD (sqlite3 puro, sin imports de la app).
  2. Escribir .active_palette.json y .active_theme.json desde themes.json.
  3. Importar la app (palette.py lee .active_palette.json al importarse).
  4. Arrancar la ventana principal.
"""
import json
import os
import sqlite3
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Bootstrap: escribir archivos de tema ANTES de importar nada de la app
# ---------------------------------------------------------------------------
# En modo frozen (PyInstaller) __file__ apunta al .exe; los datos estan
# en el mismo directorio que el ejecutable.
if getattr(sys, 'frozen', False):
    # onefile: archivos de solo lectura en _MEIPASS, datos escritibles junto al .exe
    _meipass = Path(sys._MEIPASS)
    _base    = Path(sys.executable).parent
    os.environ.setdefault('LIMPIEZA_THEMES', str(_meipass / 'config' / 'themes.json'))
else:
    _base    = Path(__file__).parent

# Fijar ruta absoluta de la BD ANTES de importar constants.py
_db = _base / 'download_manager.db'
os.environ['LIMPIEZA_DB'] = str(_db)
_themes = Path(os.environ.get('LIMPIEZA_THEMES', str(_base / 'config' / 'themes.json')))

# Leer nombre del tema activo desde la BD (sin usar database.repository)
_theme_name = 'Andromeda'
try:
    _conn = sqlite3.connect(str(_db))
    _row  = _conn.execute(
        "SELECT value FROM config WHERE key='theme_name'"
    ).fetchone()
    if _row:
        _theme_name = _row[0]
    _conn.close()
except Exception:
    pass

# Localizar el tema y escribir los dos archivos de cache
_all_themes = json.loads(_themes.read_text(encoding='utf-8'))
_theme      = next((t for t in _all_themes if t['name'] == _theme_name),
                   _all_themes[0])

(_base / 'config').mkdir(parents=True, exist_ok=True)
(_base / 'config' / '.active_palette.json').write_text(
    json.dumps(_theme.get('palette', {}), indent=2, ensure_ascii=False),
    encoding='utf-8',
)
(_base / 'config' / '.active_theme.json').write_text(
    json.dumps(
        {k: v for k, v in _theme.items() if k not in ('name', 'palette')},
        indent=2, ensure_ascii=False,
    ),
    encoding='utf-8',
)

# ---------------------------------------------------------------------------
# Con los archivos listos, ya es seguro importar la app
# ---------------------------------------------------------------------------
from ui.app import DownloadManagerApp  # noqa: E402

if __name__ == '__main__':
    start_hidden = '--background' in sys.argv
    app = DownloadManagerApp(start_hidden=start_hidden)
    app.mainloop()
