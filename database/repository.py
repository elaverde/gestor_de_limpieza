"""
Capa de acceso a datos sobre SQLite (download_manager.db).

Tablas:
  config    clave/valor: download_path, grace_days, theme_name, ai_model_id
  history   registro de acciones (fecha, tipo, nombre, origen, destino)
  ignored   rutas excluidas del escaneo
  moves     historial de movimientos para el predictor de destino (trainer)

API publica:
  init_db()                    crea tablas si no existen
  load_config(key, default)    lee un valor de config
  save_config(key, value)      guarda un valor de config
  log_action(...)              registra una accion en history
  get_history(limit)           devuelve ultimas N acciones
  add_ignored(path)            agrega ruta a ignorados
  get_ignored()                devuelve set de rutas ignoradas
  load_move_records()          pares (nombre, destino) para entrenar predictor
  count_move_records()         cantidad total de movimientos registrados
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Generator, List, Optional, Tuple

from config.constants import DB_NAME


@contextmanager
def _connection() -> Generator[sqlite3.Connection, None, None]:
    """Context manager que abre, hace commit y cierra la conexion."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Inicializacion
# ---------------------------------------------------------------------------

def init_db() -> None:
    """Crea las tablas si no existen."""
    with _connection() as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS config (
                key   TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE TABLE IF NOT EXISTS ignored_files (
                path       TEXT PRIMARY KEY,
                added_date TEXT
            );

            CREATE TABLE IF NOT EXISTS history (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                action    TEXT NOT NULL,
                file_name TEXT NOT NULL,
                details   TEXT DEFAULT ""
            );
        ''')


# ---------------------------------------------------------------------------
# Configuracion
# ---------------------------------------------------------------------------

def save_config(key: str, value: str) -> None:
    with _connection() as conn:
        conn.execute(
            'INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)',
            (key, value),
        )


def load_config(key: str, default: Optional[str] = None) -> Optional[str]:
    with _connection() as conn:
        row = conn.execute(
            'SELECT value FROM config WHERE key = ?', (key,)
        ).fetchone()
    return row['value'] if row else default


# ---------------------------------------------------------------------------
# Archivos ignorados
# ---------------------------------------------------------------------------

def add_ignored(path: str) -> None:
    with _connection() as conn:
        conn.execute(
            'INSERT OR REPLACE INTO ignored_files (path, added_date) VALUES (?, ?)',
            (path, datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
        )


def remove_ignored(path: str) -> None:
    with _connection() as conn:
        conn.execute('DELETE FROM ignored_files WHERE path = ?', (path,))


def load_ignored() -> List[Tuple[str, str]]:
    with _connection() as conn:
        rows = conn.execute(
            'SELECT path, added_date FROM ignored_files ORDER BY added_date DESC'
        ).fetchall()
    return [(r['path'], r['added_date']) for r in rows]


# ---------------------------------------------------------------------------
# Historial
# ---------------------------------------------------------------------------

def log_action(action: str, file_name: str, details: str = '') -> None:
    with _connection() as conn:
        conn.execute(
            'INSERT INTO history (timestamp, action, file_name, details) VALUES (?, ?, ?, ?)',
            (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), action, file_name, details),
        )


def load_history() -> List[Tuple[str, str, str, str]]:
    with _connection() as conn:
        rows = conn.execute(
            'SELECT timestamp, action, file_name, details FROM history ORDER BY id DESC'
        ).fetchall()
    return [(r['timestamp'], r['action'], r['file_name'], r['details']) for r in rows]


def clear_history() -> None:
    with _connection() as conn:
        conn.execute('DELETE FROM history')


def load_move_records() -> list[tuple[str, str]]:
    """
    Devuelve (file_name, dest_dir) para todos los MOVIMIENTO registrados.
    dest_dir es el directorio destino (dirname del details guardado).
    """
    import os
    with _connection() as conn:
        rows = conn.execute(
            "SELECT file_name, details FROM history "
            "WHERE action='MOVIMIENTO' AND details != '' ORDER BY id"
        ).fetchall()
    result = []
    for r in rows:
        dest_dir = os.path.dirname(r['details'])
        if dest_dir:
            result.append((r['file_name'], dest_dir))
    return result


def count_move_records() -> int:
    """Cuenta el total de movimientos registrados."""
    with _connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM history WHERE action='MOVIMIENTO'"
        ).fetchone()
    return row[0] if row else 0
