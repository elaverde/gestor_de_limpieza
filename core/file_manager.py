"""
Operaciones de sistema de archivos: escaneo, eliminacion, movimiento y apertura.

API publica:
  scan_old_files(path, days)  escanea `path` recursivamente y devuelve
                               (lista FileItem, bytes_totales) con archivos
                               mas antiguos que `days` dias de gracia.
  delete_item(path)           mueve a papelera (send2trash) o elimina.
  move_item(src, dest_dir)    mueve src a dest_dir; resuelve colisiones.
  open_in_explorer(path)      abre el archivo/carpeta en el explorador OS.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from typing import List, Tuple

from config.constants import EXTENSION_MAP
from core.models import FileItem
from database.repository import load_ignored
from utils.formatters import format_bytes


# ---------------------------------------------------------------------------
# Clasificacion de archivos
# ---------------------------------------------------------------------------

def get_file_category(name: str, is_dir: bool) -> Tuple[str, str]:
    """Devuelve (icono, nombre_categoria) para un elemento."""
    if is_dir:
        return '📁', 'Directorio'

    _, ext = os.path.splitext(name)
    ext = ext.lower()
    for category, data in EXTENSION_MAP.items():
        if ext in data['extensions']:
            return data['icon'], category

    return '📄', 'Archivo'


def _dir_size(path: str) -> int:
    """Tamaño recursivo de un directorio en bytes."""
    total = 0
    try:
        for dirpath, _, filenames in os.walk(path):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                if not os.path.islink(fp):
                    try:
                        total += os.path.getsize(fp)
                    except OSError:
                        pass
    except OSError:
        pass
    return total


# ---------------------------------------------------------------------------
# Escaneo
# ---------------------------------------------------------------------------

def scan_old_files(path: str, grace_days: int) -> Tuple[List[FileItem], int]:
    """
    Busca elementos en `path` cuya fecha de modificacion supera `grace_days`.
    Excluye los elementos en la lista de ignorados.

    Returns:
        (items_ordenados_por_fecha, total_bytes)

    Raises:
        FileNotFoundError: si `path` no existe o no es directorio.
    """
    if not os.path.isdir(path):
        raise FileNotFoundError(f'Ruta no valida: {path}')

    ignored = {p for p, _ in load_ignored()}
    cutoff  = datetime.now() - timedelta(days=grace_days)
    items: List[FileItem] = []
    total_bytes = 0

    for entry in os.scandir(path):
        if entry.path in ignored:
            continue

        try:
            stats    = entry.stat()
            mod_time = datetime.fromtimestamp(stats.st_mtime)
        except OSError:
            continue

        if mod_time >= cutoff:
            continue

        is_dir = entry.is_dir()

        if is_dir:
            size = _dir_size(entry.path)
        elif entry.is_file():
            size = stats.st_size
        else:
            continue  # symlinks, sockets, etc.

        icon, category = get_file_category(entry.name, is_dir)

        items.append(FileItem(
            name=entry.name,
            full_path=entry.path,
            date_str=mod_time.strftime('%Y-%m-%d %H:%M'),
            size_bytes=size,
            size_formatted=format_bytes(size),
            timestamp=stats.st_mtime,
            category=f'{icon} {category}',
        ))
        total_bytes += size

    items.sort(key=lambda f: f.timestamp)
    return items, total_bytes


# ---------------------------------------------------------------------------
# Operaciones de archivo
# ---------------------------------------------------------------------------

def delete_item(path: str) -> None:
    """Elimina un archivo o directorio (recursivo)."""
    if os.path.isdir(path):
        shutil.rmtree(path)
    else:
        os.remove(path)


def move_item(path: str, dest_dir: str) -> str:
    """Mueve `path` a `dest_dir` y devuelve la nueva ruta.
    Si ya existe un archivo con ese nombre agrega _2, _3… para no sobreescribir."""
    base_dest = os.path.join(dest_dir, os.path.basename(path))
    dest = base_dest
    if os.path.exists(dest) and os.path.normcase(dest) != os.path.normcase(path):
        root, ext = os.path.splitext(base_dest)
        i = 2
        while os.path.exists(dest):
            dest = f'{root}_{i}{ext}'
            i += 1
    shutil.move(path, dest)
    return dest


def open_in_explorer(path: str) -> None:
    """Abre el elemento en el explorador de archivos del sistema."""
    if sys.platform == 'win32':
        os.startfile(path)
    elif sys.platform == 'darwin':
        subprocess.call(('open', path))
    else:
        subprocess.call(('xdg-open', path))
