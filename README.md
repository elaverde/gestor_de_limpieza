<div align="center">

<img src="assets/logo.svg" alt="Limpieza logo" width="80"/>

# Gestor de Limpieza

**Aplicacion de escritorio Windows para detectar, previsualizar y organizar archivos antiguos.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows)](https://www.microsoft.com/windows)
[![UI](https://img.shields.io/badge/UI-CustomTkinter-green)](https://github.com/TomSchimansky/CustomTkinter)
[![IA Local](https://img.shields.io/badge/IA-100%25%20Local-orange)](ai/renamer.py)

<img src="assets/icon_preview.png" alt="App icon" width="64"/>

</div>

---

## Capturas

### Vista principal

![Vista principal](assets/app.png)

### Configuracion

![Configuracion](assets/app_config.png)

---

## Que hace

| # | Funcion | Descripcion |
|---|---|---|
| 1 | **Escaneo** | Detecta archivos/carpetas con fecha de modificacion mayor a N dias de gracia |
| 2 | **Tabla interactiva** | Muestra tipo, nombre, fecha, peso y antiguedad — ordenable por columna |
| 3 | **Preview lateral** | Visualiza PDF, imagen, Word, Excel, PowerPoint y texto sin abrir programas |
| 4 | **Nombre automatico** | Al mover un archivo sugiere un nombre descriptivo basado en su contenido |
| 5 | **Modo bandeja** | Corre en segundo plano, chequea cada 6 horas y notifica si hay archivos viejos |

---

## Arquitectura

<details>
<summary>Ver estructura de carpetas</summary>

```
Limpieza/
├── main.py                     Punto de entrada; activa tema y arranca la app
│
├── config/
│   ├── constants.py            Constantes globales (rutas, tamanios, EXTENSION_MAP)
│   ├── palette.py              Colores de la UI (fuente unica de verdad)
│   ├── theme_loader.py         Lee themes.json y genera .active_theme.json para CTk
│   └── themes.json             Array de temas visuales
│
├── core/
│   ├── models.py               Dataclasses: FileItem
│   └── file_manager.py         scan_old_files(), delete_item(), move_item()
│
├── database/
│   └── repository.py           SQLite: config, history, ignored_files
│
├── utils/
│   └── formatters.py           format_bytes(), size_str_to_bytes()
│
├── ai/
│   ├── renamer.py              Pipeline de sugerencia de nombres (reglas, sin LLM)
│   ├── llm_renamer.py          Infraestructura Qwen GGUF (no se usa en naming)
│   ├── trainer.py              Predictor de carpeta destino (TF-IDF + cosine)
│   └── predictor.py            Logica del predictor; entrena con historial de la BD
│
└── ui/
    ├── app.py                  Ventana principal; pestanas, escaneo, bandeja, cierre
    ├── styles.py               Estilos TTK con paleta Andromeda
    ├── notification.py         Toast interactivo (solo modo segundo plano)
    ├── preview_panel.py        Preview: PDF, imagen, Word, Excel, PPT, texto, video
    ├── move_result_dialog.py   Modal post-movimiento con sugerencia automatica
    └── tabs/
        ├── execution_tab.py    Tabla de archivos + preview lateral
        ├── config_tab.py       Ruta, dias, rutas comunes, tema, ignorados, modelos IA
        └── history_tab.py      Historial de acciones con filtro
```

</details>

---

## Pipeline de sugerencia de nombres

> 100% local — sin modelo descargado, sin internet, sin LLM.

```
suggest_name(path)
│
├── _extract_text(path)
│   ├── PDF nativo       → PyMuPDF, primeras 2 paginas
│   ├── PDF escaneado    → RapidOCR a 150 DPI (solo si texto < 200 chars)
│   ├── Word (.docx)     → python-docx, primeros 2000 chars
│   ├── Excel (.xlsx)    → openpyxl, primeras 30 filas
│   ├── Texto/CSV/MD     → lectura directa
│   └── Imagen           → metadatos EXIF
│
├── _detect_doc_type(text)   → comprobante, factura, contrato, etc.
├── _known_entity(text)      → bancos, EPS, servicios, fintech, tech...
├── _tfidf_keywords(text)    → hasta 2 keywords descriptivos
└── _extract_date(text)      → fecha YYYY-MM del documento o del archivo

Resultado: Tipo_Entidad_Keywords_Fecha.ext
```

**Para mejorar sugerencias** edita en [ai/renamer.py](ai/renamer.py):

| Variable | Que agregar |
|---|---|
| `_DOC_TYPES` | Nuevos tipos de documento que aparezcan en el texto |
| `_KNOWN_ENTITIES` | Empresas/entidades como `(regex, "NombreNormalizado")` |
| `_GENERIC_WORDS` | Palabras que NO deben aparecer en el nombre |
| `_GEO_NAMES` | Nombres geograficos a excluir |

Log de trazas: `%APPDATA%/Limpieza/renamer.log`

---

## Preview soportados

| Extension | Renderer |
|---|---|
| `.pdf` | PyMuPDF — primera pagina como imagen |
| `.jpg .jpeg .png .gif .bmp .tiff .webp` | Pillow |
| `.mp4 .avi .mov .mkv .wmv` | PyMuPDF (primer frame) o icono |
| `.docx .doc` | python-docx — papel simulado con estilos |
| `.xlsx .xls` | openpyxl — Treeview con encabezados coloreados |
| `.pptx .ppt` | python-pptx — tarjetas de diapositiva |
| `.txt .md .csv .log .py .js .json .xml` | texto monospace |
| Resto | icono de categoria + metadatos |

---

## Base de datos

SQLite en `download_manager.db` (se crea automaticamente):

| Tabla | Contenido |
|---|---|
| `config` | `download_path`, `grace_days`, `theme_name`, `ai_model_id` |
| `history` | Timestamp, accion (MOVIMIENTO/ELIMINADO/IGNORADO), nombre, destino |
| `ignored_files` | Rutas excluidas del escaneo |

El historial de MOVIMIENTO entrena el predictor de carpeta destino ([ai/trainer.py](ai/trainer.py)).

---

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### Dependencias clave

| Paquete | Uso |
|---|---|
| `customtkinter` | UI principal |
| `PyMuPDF` | Preview PDF + extraccion de texto |
| `Pillow` | Preview de imagenes |
| `rapidocr-onnxruntime` | OCR para PDFs escaneados |
| `python-docx` | Preview y extraccion Word |
| `openpyxl` | Preview y extraccion Excel |
| `python-pptx` | Preview PowerPoint |
| `pystray` | Icono en bandeja del sistema |
| `scikit-learn` | Predictor TF-IDF de carpeta destino |
| `llama-cpp-python` | Infraestructura GGUF (no se usa en naming actualmente) |

---

## Generar ejecutable

```bash
python build.py          # build normal
python build.py --clean  # limpia dist/ y build/ antes
```

Salida: `dist/Limpieza.exe` (~200-400 MB con modelos ONNX embebidos).

### Modo segundo plano

```bash
Limpieza.exe --background
```

Inicia minimizado en bandeja sin mostrar ventana. El inicio automatico con Windows se configura desde **Configuracion > Iniciar con Windows**.

### Problemas comunes del build

| Error | Causa | Solucion |
|---|---|---|
| `ModuleNotFoundError: rapidocr_onnxruntime` | No instalado | `pip install rapidocr-onnxruntime` |
| `Failed to execute script main` | Ruta incorrecta en `.spec` | Actualizar `datas` con la ruta real |
| OCR no funciona en .exe | Modelos ONNX no embebidos | Verificar `collect_data_files('rapidocr_onnxruntime')` |
| Icono de bandeja no aparece | `pystray._win32` no incluido | Verificar `hiddenimports` en `.spec` |

> Si compilas en otra maquina, actualiza las rutas en `datas` con:
> ```bash
> python -c "import customtkinter; print(customtkinter.__file__)"
> ```

---

## Agregar un nuevo tema

1. Abrir [config/themes.json](config/themes.json) y agregar un objeto con el mismo esquema que `"Andromeda"`
2. En [config/palette.py](config/palette.py) actualizar las constantes para los widgets hardcodeados (TTK Treeview, Listbox, Menu)
3. Seleccionar el tema en **Configuracion** y reiniciar

---

## Decisiones de diseno

<details>
<summary>Ver decisiones tecnicas relevantes</summary>

- **Sin LLM en naming**: Las reglas (`_KNOWN_ENTITIES`, `_DOC_TYPES`, TF-IDF) producen resultados deterministas e instantaneos. Para reactivar el LLM, editar `suggest_name()` en [ai/renamer.py](ai/renamer.py).

- **OCR condicional**: RapidOCR solo corre si el texto nativo del PDF es menor a 200 chars. Evita gastar 1-3s en PDFs que ya tienen texto extraible.

- **Notificaciones solo en background**: `NotificationPreview` se llama exclusivamente desde `_bg_check()` para no molestar en cada inicio normal.

- **Cierre limpio**: `_quit_app()` llama a `unload_model()` + `gc.collect()` antes de destruir la ventana para evitar freeze al cerrar.

- **Sugerencia en hilo de fondo**: `_run_ai_suggest()` en [ui/move_result_dialog.py](ui/move_result_dialog.py) corre `suggest_name()` en un `threading.Thread` daemon para no bloquear la UI.

</details>
