"""
Motor LLM local para sugerencia de nombres de archivos.

Modelos disponibles (Qwen 2.5 Instruct, formato GGUF Q4_K_M):
  - qwen2.5-0.5b  ~397 MB  ultraligero  (por defecto)
  - qwen2.5-1.5b  ~1.0 GB  rapido
  - qwen2.5-3b    ~1.9 GB  balance
  - qwen2.5-7b    ~4.7 GB  mejor calidad

El modelo activo se lee de la BD (clave 'ai_model_id').
Los archivos .gguf se descargan en %APPDATA%/Limpieza/models/.

API publica:
  AVAILABLE_MODELS      lista de dicts con metadatos de cada modelo
  DEFAULT_MODEL_ID      id del modelo por defecto ('qwen2.5-0.5b')
  get_active_model()    devuelve el dict del modelo activo
  model_path(id?)       ruta al .gguf del modelo indicado (o activo)
  is_downloaded(id?)    True si el .gguf existe y tiene tamaño valido
  download_model(cb,id) descarga el modelo con callback de progreso
  suggest_name_llm()    infiere nombre completo del documento, retorna str
  unload_model()        libera el modelo de RAM (llamar al cerrar la app)
"""
from __future__ import annotations

import os
import re
import threading
from typing import Callable, Optional

AVAILABLE_MODELS = [
    {
        "id":           "qwen2.5-0.5b",
        "name":         "Qwen 2.5 · 0.5B",
        "description":  "Ultraligero — menos de 500 MB",
        "filename":     "Qwen2.5-0.5B-Instruct-Q4_K_M.gguf",
        "url": (
            "https://huggingface.co/bartowski/Qwen2.5-0.5B-Instruct-GGUF"
            "/resolve/main/Qwen2.5-0.5B-Instruct-Q4_K_M.gguf"
        ),
        "size_approx":  397_000_000,
        "size_label":   "~397 MB",
    },
    {
        "id":           "qwen2.5-1.5b",
        "name":         "Qwen 2.5 · 1.5B",
        "description":  "Rapido, consumo bajo",
        "filename":     "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
        "url": (
            "https://huggingface.co/bartowski/Qwen2.5-1.5B-Instruct-GGUF"
            "/resolve/main/Qwen2.5-1.5B-Instruct-Q4_K_M.gguf"
        ),
        "size_approx":  1_000_000_000,
        "size_label":   "~1.0 GB",
    },
    {
        "id":           "qwen2.5-3b",
        "name":         "Qwen 2.5 · 3B",
        "description":  "Balance velocidad / calidad",
        "filename":     "Qwen2.5-3B-Instruct-Q4_K_M.gguf",
        "url": (
            "https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF"
            "/resolve/main/Qwen2.5-3B-Instruct-Q4_K_M.gguf"
        ),
        "size_approx":  1_900_000_000,
        "size_label":   "~1.9 GB",
    },
    {
        "id":           "qwen2.5-7b",
        "name":         "Qwen 2.5 · 7B",
        "description":  "Recomendado — mejor calidad",
        "filename":     "Qwen2.5-7B-Instruct-Q4_K_M.gguf",
        "url": (
            "https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF"
            "/resolve/main/Qwen2.5-7B-Instruct-Q4_K_M.gguf"
        ),
        "size_approx":  4_700_000_000,
        "size_label":   "~4.7 GB",
    },
]
DEFAULT_MODEL_ID = "qwen2.5-0.5b"


def get_active_model() -> dict:
    """Devuelve el dict del modelo activo segun config (o el default)."""
    try:
        from database.repository import load_config
        model_id = load_config("ai_model_id", DEFAULT_MODEL_ID)
    except Exception:
        model_id = DEFAULT_MODEL_ID
    for m in AVAILABLE_MODELS:
        if m["id"] == model_id:
            return m
    return next(m for m in AVAILABLE_MODELS if m["id"] == DEFAULT_MODEL_ID)


MODEL_SIZE_APPROX: int = 4_700_000_000  # valor de referencia para move_result_dialog


# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------

def models_dir() -> str:
    base = os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")),
        "Limpieza", "models",
    )
    os.makedirs(base, exist_ok=True)
    return base


def model_path(model_id: str = "") -> str:
    info = get_active_model() if not model_id else next(
        (m for m in AVAILABLE_MODELS if m["id"] == model_id), get_active_model()
    )
    return os.path.join(models_dir(), info["filename"])


def is_downloaded(model_id: str = "") -> bool:
    p = model_path(model_id)
    return os.path.exists(p) and os.path.getsize(p) > 100_000_000


# ---------------------------------------------------------------------------
# Descarga
# ---------------------------------------------------------------------------

def download_model(
    progress_cb: Optional[Callable[[int, int], None]] = None,
    model_id: str = "",
) -> bool:
    """
    Descarga el modelo activo (o el indicado por model_id) desde HuggingFace.
    progress_cb(bytes_descargados, total_bytes) se llama cada chunk.
    Devuelve True si la descarga fue exitosa.
    """
    import urllib.request
    info = get_active_model() if not model_id else next(
        (m for m in AVAILABLE_MODELS if m["id"] == model_id), get_active_model()
    )
    tmp = model_path(model_id) + ".tmp"
    try:
        req = urllib.request.Request(
            info["url"], headers={"User-Agent": "Limpieza/1.0"}
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length", info["size_approx"]))
            done = 0
            with open(tmp, "wb") as f:
                while True:
                    chunk = resp.read(131_072)  # 128 KB por chunk
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if progress_cb:
                        progress_cb(done, total)
        os.replace(tmp, model_path(model_id))
        return True
    except Exception:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        return False


# ---------------------------------------------------------------------------
# Carga del modelo (singleton, thread-safe)
# ---------------------------------------------------------------------------

_llm = None
_llm_path = ""   # path del modelo actualmente cargado
_llm_lock = threading.Lock()


def _get_llm():
    global _llm, _llm_path
    active_path = model_path()
    with _llm_lock:
        if _llm is not None and _llm_path != active_path:
            # El usuario cambió de modelo — descargar el anterior
            _llm = None
            _llm_path = ""
        if _llm is None:
            try:
                from llama_cpp import Llama
                _llm = Llama(
                    model_path=active_path,
                    n_ctx=4096,
                    n_threads=max(4, (os.cpu_count() or 4) - 1),
                    n_gpu_layers=0,
                    verbose=False,
                )
                _llm_path = active_path
            except Exception:
                _llm = False
    return _llm if _llm else None


def unload_model() -> None:
    """Libera el modelo de memoria (util al cerrar la app o cambiar modelo)."""
    global _llm, _llm_path
    import gc
    with _llm_lock:
        _llm = None
        _llm_path = ""
    gc.collect()


# ---------------------------------------------------------------------------
# Inferencia
# ---------------------------------------------------------------------------
# El LLM genera el nombre completo del archivo directamente.

_SYSTEM = (
    "Eres un clasificador de documentos en espanol. "
    "Analiza el contenido y responde UNICAMENTE con un JSON en una sola linea:\n"
    '{"nombre": "Tipo_Entidad_YYYY-MM"}\n\n'
    "Reglas para 'nombre':\n"
    "- 2 a 5 palabras separadas por guion bajo (_)\n"
    "- Describe el tipo de documento y la entidad o empresa principal\n"
    "- Incluye la fecha en formato YYYY-MM si aparece en el documento\n"
    "- Cada palabra con inicial Mayuscula (ej: Factura, Bancolombia)\n"
    "- NUNCA nombres de personas ni apellidos\n"
    "- NUNCA nombres de ciudades, municipios ni paises\n"
    "- NUNCA articulos (el, la, los, las, un, una, de, del)\n"
    "- Solo el JSON, sin texto adicional antes ni despues"
)

_EXAMPLES = [
    (
        "Extracto de cuenta No. 123-456789\nPeriodo: enero 2026\n"
        "Saldo inicial: $1.200.000\nTransferencia recibida: $500.000\n"
        "Banco: Bancolombia",
        '{"nombre": "Extracto_Bancolombia_2026-01"}'
    ),
    (
        "Comprobante Pago exitoso\nDescripcion: PAGO DE PRESTAMO\n"
        "Banco acreedor: BBVA\nValor: $1.239.150\nProducto origen: Ahorros",
        '{"nombre": "Comprobante_Prestamo_BBVA"}'
    ),
    (
        "TRABAJO DE GRADO\nFacultad de Ingenieria de Sistemas\n"
        "Titulo: Analisis de algoritmos de aprendizaje automatico\n"
        "Universidad Nacional de Colombia",
        '{"nombre": "Trabajo_Grado_Ingenieria_UNAL"}'
    ),
    (
        "CONTRATO DE ARRENDAMIENTO\nEl arrendador cede el uso del inmueble\n"
        "Canon mensual: $1.500.000\nDuracion: 12 meses",
        '{"nombre": "Contrato_Arrendamiento"}'
    ),
]

# Terminos geograficos — se filtran del output del LLM
_GEO_TERMS = {
    'municipio', 'alcaldia', 'gobernacion', 'departamento', 'distrito',
    'bogota', 'medellin', 'cali', 'barranquilla', 'cartagena', 'cucuta',
    'bucaramanga', 'pereira', 'manizales', 'ibague', 'santamarta',
    'villavicencio', 'pasto', 'monteria', 'sincelejo', 'valledupar',
    'neiva', 'armenia', 'popayan', 'tunja', 'florencia', 'quibdo',
    'fusagasuga', 'soacha', 'bello', 'envigado', 'itagui', 'soledad',
    'buenaventura', 'palmira', 'floridablanca', 'giron', 'piedecuesta',
    'dosquebradas', 'duitama', 'sogamoso', 'zipaquira', 'facatativa',
    'chia', 'cajica', 'espinal', 'girardot', 'barrancabermeja',
    'colombia', 'mexico', 'america', 'europa',
}

# Etiquetas de seccion genericas — se filtran del campo "tipo"
_SECTION_WORDS = {
    'datos', 'dato', 'cliente', 'usuario', 'titular', 'beneficiario',
    'resumen', 'detalle', 'detalles', 'transaccion', 'operacion',
    'direccion', 'telefono', 'celular', 'email', 'correo',
    'estado', 'nombre', 'apellido', 'cedula', 'nit', 'rut',
    'autorizacion', 'aprobada', 'aprobado', 'rechazada', 'pendiente',
    'del', 'los', 'las', 'valor', 'numero',
}


def _clean_field(text: str, filter_sections: bool = True) -> list[str]:
    """Normaliza a ASCII, extrae palabras y filtra terminos no deseados."""
    import unicodedata
    nfkd   = unicodedata.normalize('NFKD', text)
    ascii_ = nfkd.encode('ascii', 'ignore').decode('ascii')
    words  = re.findall(r'[a-zA-Z]{3,}', ascii_)
    result = []
    for w in words:
        low = w.lower()
        if low in _GEO_TERMS:
            continue
        if filter_sections and low in _SECTION_WORDS:
            continue
        result.append(w.capitalize())
    return result


def suggest_name_llm(
    path: str,
    text: str,
    dest_folder: str = "",
) -> Optional[str]:
    """
    Devuelve el nombre sugerido completo (sin extension), p.ej. "Factura_Claro_2026-03",
    o None si el LLM no esta disponible o no produce un resultado valido.
    """
    import json as _json
    llm = _get_llm()
    if not llm:
        return None

    snippet = text[:1200].strip()
    try:
        messages = [{"role": "system", "content": _SYSTEM}]
        for ex_user, ex_assistant in _EXAMPLES:
            messages.append({"role": "user",      "content": f"Documento:\n{ex_user}"})
            messages.append({"role": "assistant", "content": ex_assistant})
        messages.append({"role": "user", "content": f"Documento:\n{snippet}"})

        resp = llm.create_chat_completion(
            messages=messages,
            max_tokens=60,
            temperature=0.1,
        )
        raw = resp["choices"][0]["message"]["content"].strip()

        # Extraer JSON aunque haya texto extra alrededor
        m = re.search(r'\{[^}]+\}', raw, re.DOTALL)
        if not m:
            return None
        data = _json.loads(m.group())

        nombre = data.get("nombre", "").strip()
        if not nombre:
            return None

        # Limpiar: preservar partes de fecha, filtrar geo/seccion del resto
        parts = nombre.split('_')
        clean_parts: list[str] = []
        for part in parts:
            # Conservar patrones de fecha tal cual (YYYY o YYYY-MM)
            if re.fullmatch(r'20[12]\d(?:-\d{2})?', part):
                clean_parts.append(part)
                continue
            words = _clean_field(part, filter_sections=True)
            clean_parts.extend(words)

        if not clean_parts:
            return None
        return '_'.join(clean_parts[:5])

    except Exception:
        pass
    return None
