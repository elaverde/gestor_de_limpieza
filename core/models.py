from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class FileAction(str, Enum):
    DELETE      = 'ELIMINADO'
    MOVE_CUSTOM = 'MOVIMIENTO'
    MOVE_COMMON = 'MOVIMIENTO'
    IGNORE      = 'IGNORADO'


@dataclass
class FileItem:
    name:           str
    full_path:      str
    date_str:       str
    size_bytes:     int
    size_formatted: str
    timestamp:      float
    category:       str
