from __future__ import annotations

import math


def format_bytes(size: int) -> str:
    """Convierte bytes a formato legible (B, KB, MB, GB, TB)."""
    if size <= 0:
        return '0 B'
    units = ('B', 'KB', 'MB', 'GB', 'TB')
    i = min(int(math.floor(math.log(size, 1024))), len(units) - 1)
    value = round(size / math.pow(1024, i), 2)
    return f'{value} {units[i]}'


def size_str_to_bytes(size_str: str) -> float:
    """Convierte una cadena legible ('5.5 MB') a bytes para ordenar."""
    if not size_str or size_str == '0 B':
        return 0.0
    try:
        parts = size_str.split()
        if len(parts) != 2:
            return 0.0
        value, unit = float(parts[0]), parts[1]
        multipliers = {'B': 1, 'KB': 1024, 'MB': 1024**2, 'GB': 1024**3, 'TB': 1024**4}
        return value * multipliers.get(unit, 1)
    except (ValueError, KeyError):
        return 0.0
