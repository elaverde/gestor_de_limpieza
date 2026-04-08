"""
Predictor de destino de archivos.

Usa dos capas:
  1. Tabla de frecuencia por extension  (siempre disponible, sin dependencias)
  2. RandomForestClassifier de sklearn   (opcional, mas preciso con datos suficientes)

Caracteristicas del modelo:
  - extension del archivo  (label-encoded)
  - categoria              (derivada de EXTENSION_MAP, label-encoded)

Objetivo: directorio de destino (label-encoded).

El modelo se serializa en ai/model.pkl.
"""
from __future__ import annotations

import os
import pickle
from collections import Counter, defaultdict
from pathlib import Path
from typing import Optional

_MODEL_FILE      = Path(__file__).parent / 'model.pkl'
_MIN_RF_SAMPLES  = 20   # minimo de registros para entrenar RF


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ext(filename: str) -> str:
    return os.path.splitext(filename)[1].lower() or '.unknown'


def _category(ext: str) -> str:
    try:
        from config.constants import EXTENSION_MAP
        for cat, data in EXTENSION_MAP.items():
            if ext in data['extensions']:
                return cat
    except Exception:
        pass
    return 'Otro'


# ---------------------------------------------------------------------------
# Predictor
# ---------------------------------------------------------------------------

class FilePredictor:
    """Predice el directorio destino mas probable para un archivo dado."""

    def __init__(self) -> None:
        # Tabla de frecuencia: ext -> {dest_dir: count}
        self._freq: dict[str, Counter] = defaultdict(Counter)

        # Modelo sklearn (None si no entrenado o sin sklearn)
        self._model       = None
        self._le_ext      = None
        self._le_cat      = None
        self._le_dest     = None

        self._load()

    # ------------------------------------------------------------------
    # API publica
    # ------------------------------------------------------------------

    def train(self, records: list[tuple[str, str]], force_rf: bool = False) -> None:
        """
        Entrena con lista de (file_name, dest_dir).
        force_rf=True entrena el RandomForest aunque no se haya alcanzado el minimo.
        """
        # Reconstruir tabla de frecuencias
        self._freq = defaultdict(Counter)
        for fname, dest in records:
            self._freq[_ext(fname)][dest] += 1

        # Entrenar RF cada RETRAIN_EVERY movimientos (force_rf=True),
        # o la primera vez que se alcanzan los datos minimos
        if force_rf or (len(records) >= _MIN_RF_SAMPLES and self._model is None):
            self._train_rf(records)

        self._save()

    def predict(self, filename: str, n: int = 5) -> list[str]:
        """
        Devuelve hasta n directorios destino predichos para el archivo,
        filtrados a los que existen en disco.
        """
        ext = _ext(filename)

        # 1. Intentar con RF
        preds = self._predict_rf(ext, n)

        # 2. Completar con frecuencias si hacen falta
        if len(preds) < n:
            freq_preds = [
                dest for dest, _ in self._freq[ext].most_common(n + len(preds))
                if os.path.isdir(dest) and dest not in preds
            ]
            preds += freq_preds

        return preds[:n]

    # ------------------------------------------------------------------
    # RF interno
    # ------------------------------------------------------------------

    def _predict_rf(self, ext: str, n: int) -> list[str]:
        if self._model is None or self._le_dest is None:
            return []
        try:
            import numpy as np

            cat = _category(ext)
            ext_idx = (list(self._le_ext.classes_).index(ext)
                       if ext in self._le_ext.classes_ else 0)
            cat_idx = (list(self._le_cat.classes_).index(cat)
                       if cat in self._le_cat.classes_ else 0)

            proba   = self._model.predict_proba([[ext_idx, cat_idx]])[0]
            top_idx = proba.argsort()[::-1]

            results = []
            for i in top_idx:
                if len(results) >= n:
                    break
                dest = self._le_dest.classes_[i]
                if proba[i] > 0 and os.path.isdir(dest):
                    results.append(str(dest))
            return results
        except Exception:
            return []

    def _train_rf(self, records: list[tuple[str, str]]) -> None:
        try:
            import numpy as np
            from sklearn.ensemble import RandomForestClassifier
            from sklearn.preprocessing import LabelEncoder

            exts  = [_ext(f)        for f, _ in records]
            cats  = [_category(e)   for e in exts]
            dests = [d              for _, d in records]

            le_ext  = LabelEncoder().fit(exts)
            le_cat  = LabelEncoder().fit(cats)
            le_dest = LabelEncoder().fit(dests)

            X = np.column_stack([le_ext.transform(exts),
                                 le_cat.transform(cats)])
            y = le_dest.transform(dests)

            clf = RandomForestClassifier(
                n_estimators=100, random_state=42, n_jobs=-1
            )
            clf.fit(X, y)

            self._model   = clf
            self._le_ext  = le_ext
            self._le_cat  = le_cat
            self._le_dest = le_dest

        except ImportError:
            pass   # sklearn no instalado — se usa solo frecuencia

    # ------------------------------------------------------------------
    # Persistencia
    # ------------------------------------------------------------------

    def _save(self) -> None:
        try:
            with open(_MODEL_FILE, 'wb') as f:
                pickle.dump({
                    'freq':    {k: dict(v) for k, v in self._freq.items()},
                    'model':   self._model,
                    'le_ext':  self._le_ext,
                    'le_cat':  self._le_cat,
                    'le_dest': self._le_dest,
                }, f)
        except Exception:
            pass

    def _load(self) -> None:
        try:
            with open(_MODEL_FILE, 'rb') as f:
                data = pickle.load(f)
            self._freq    = defaultdict(Counter,
                {k: Counter(v) for k, v in data.get('freq', {}).items()})
            self._model   = data.get('model')
            self._le_ext  = data.get('le_ext')
            self._le_cat  = data.get('le_cat')
            self._le_dest = data.get('le_dest')
        except Exception:
            pass
