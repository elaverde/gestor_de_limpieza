"""
Gestor de entrenamiento del predictor de destinos.

- Singleton: un unico FilePredictor compartido por toda la app.
- maybe_retrain(): llama al entrenamiento completo cada RETRAIN_EVERY
  movimientos; entre reentrenamientos actualiza solo la tabla de frecuencia.
- El entrenamiento pesado (RF) se ejecuta en un hilo daemon para no
  bloquear la interfaz.
"""
from __future__ import annotations

import threading
from typing import Optional

from ai.predictor import FilePredictor

RETRAIN_EVERY = 50   # cada cuantos movimientos se reentrena el modelo RF

_predictor: Optional[FilePredictor] = None
_lock = threading.Lock()


def get_predictor() -> FilePredictor:
    """Devuelve el predictor singleton, creandolo si no existe."""
    global _predictor
    if _predictor is None:
        with _lock:
            if _predictor is None:
                _predictor = FilePredictor()
    return _predictor


def maybe_retrain() -> None:
    """
    Llamar despues de cada movimiento registrado.
    - Siempre actualiza la tabla de frecuencia (rapido, en hilo).
    - Cada RETRAIN_EVERY movimientos entrena tambien el RandomForest.
    """
    threading.Thread(target=_retrain_worker, daemon=True).start()


def _retrain_worker() -> None:
    try:
        from database.repository import load_move_records, count_move_records

        records = load_move_records()
        count   = count_move_records()

        if not records:
            return

        # Reentrenar RF cuando se alcanza un multiplo exacto de RETRAIN_EVERY
        force_rf = (count % RETRAIN_EVERY == 0)
        get_predictor().train(records, force_rf=force_rf)

    except Exception:
        pass   # nunca crashear la UI por el modulo AI
