from __future__ import annotations

import os
from pathlib import Path

from config.palette import ACCENT, DANGER, MUTED

# ---------------------------------------------------------------------------
# Base de datos
# ---------------------------------------------------------------------------
DB_NAME = os.environ.get('LIMPIEZA_DB', str(Path(__file__).parent.parent / 'download_manager.db'))

# ---------------------------------------------------------------------------
# Categorias de archivos
# ---------------------------------------------------------------------------
EXTENSION_MAP: dict[str, dict] = {
    'Musica': {
        'icon': '🎵',
        'extensions': ['.mp3', '.wav', '.flac', '.aac', '.ogg', '.m4a'],
    },
    'Video': {
        'icon': '🎬',
        'extensions': ['.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm'],
    },
    'Imagen': {
        'icon': '🖼',
        'extensions': ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.svg', '.webp', '.tiff'],
    },
    'Documento': {
        'icon': '📄',
        'extensions': ['.pdf', '.docx', '.doc', '.xlsx', '.xls', '.pptx', '.txt', '.rtf', '.odt'],
    },
    'Comprimido': {
        'icon': '📦',
        'extensions': ['.zip', '.rar', '.7z', '.tar', '.gz', '.bz2'],
    },
    'Codigo': {
        'icon': '💻',
        'extensions': ['.py', '.js', '.ts', '.html', '.css', '.json', '.xml', '.yaml', '.yml'],
    },
}

# ---------------------------------------------------------------------------
# Rutas comunes por defecto
# ---------------------------------------------------------------------------
COMMON_PATHS_KEYS: dict[str, str] = {
    'Descargas':  'path_downloads',
    'Musica':     'path_music',
    'Videos':     'path_videos',
    'Documentos': 'path_docs',
    'Imagenes':   'path_images',
}

def _win_known_folder(guid: str) -> str:
    """Obtiene la ruta real de una carpeta conocida de Windows via SHGetKnownFolderPath."""
    try:
        import ctypes
        import ctypes.wintypes
        SHGetKnownFolderPath = ctypes.windll.shell32.SHGetKnownFolderPath
        SHGetKnownFolderPath.argtypes = [
            ctypes.c_char_p, ctypes.wintypes.DWORD,
            ctypes.wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p),
        ]
        buf = ctypes.c_wchar_p()
        import comtypes
        clsid = comtypes.GUID(guid)
        if SHGetKnownFolderPath(bytes(clsid), 0, None, ctypes.byref(buf)) == 0:
            return buf.value or ''
    except Exception:
        pass
    return ''


def _known_folders() -> dict[str, str]:
    """Devuelve las rutas reales de las carpetas especiales del usuario."""
    # GUIDs de las carpetas conocidas de Windows
    _GUIDS = {
        'Descargas':  '{374DE290-123F-4565-9164-39C4925E467B}',
        'Musica':     '{4BD8D571-6D19-48D3-BE97-422220080E43}',
        'Videos':     '{18989B1D-99B5-455B-841C-AB7C74E4DDFC}',
        'Documentos': '{FDD39AD0-238F-46AF-ADB4-6C85480369C7}',
        'Imagenes':   '{33E28130-4E1E-4676-835A-98395C3BC3BB}',
    }
    result: dict[str, str] = {}
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r'SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders',
        )
        _REG = {
            'Descargas':  '{374DE290-123F-4565-9164-39C4925E467B}',
            'Musica':     'My Music',
            'Videos':     'My Video',
            'Documentos': 'Personal',
            'Imagenes':   'My Pictures',
        }
        for label, reg_name in _REG.items():
            try:
                val, _ = winreg.QueryValueEx(key, reg_name)
                expanded = os.path.expandvars(val)
                if expanded:
                    result[label] = expanded
            except Exception:
                pass
        winreg.CloseKey(key)
    except Exception:
        pass
    # Fallback para los que no se resolvieron
    _FALLBACK = {
        'Descargas':  'Downloads',
        'Musica':     'Music',
        'Videos':     'Videos',
        'Documentos': 'Documents',
        'Imagenes':   'Pictures',
    }
    for label, folder in _FALLBACK.items():
        if label not in result:
            result[label] = str(Path.home() / folder)
    return result


DEFAULT_COMMON_PATHS: dict[str, str] = _known_folders()

# ---------------------------------------------------------------------------
# Ventana
# ---------------------------------------------------------------------------
WINDOW_TITLE = 'Gestor de Limpieza'
WINDOW_SIZE  = '820x700'
MIN_WIDTH    = 700
MIN_HEIGHT   = 580

# ---------------------------------------------------------------------------
# Colores de acciones para el historial
# ---------------------------------------------------------------------------
ACTION_TAG_COLORS: dict[str, tuple[str, str]] = {
    'ELIMINADO':  (DANGER, DANGER),
    'IGNORADO':   (MUTED,  MUTED),
    'MOVIMIENTO': (ACCENT, ACCENT),
}
