"""
Pipeline de sugerencia de nombres para archivos.

Flujo:
  1. _extract_text()   — extrae texto nativo del archivo; para PDFs tambien
                         corre OCR (RapidOCR) sobre las primeras 2 paginas
                         para capturar texto de documentos escaneados.
  2. Reglas:
       - _detect_doc_type()  tipo de documento por palabras clave
       - _known_entity()     banco/EPS/entidad por regex
       - _tfidf_keywords()   keywords descriptivos adicionales
       - _extract_date()     fecha YYYY-MM del documento o del archivo
  3. Construccion del nombre:
       Tipo _ Entidad _ Keywords _ Fecha.ext

Log de trazas en %APPDATA%/Limpieza/renamer.log con:
  TEXTO_EXTRAIDO, NOMBRE_FINAL
"""
from __future__ import annotations

import logging
import os
import re
import unicodedata
from typing import List, Optional

# Singleton OCR (se carga una sola vez)
_ocr_engine = None

def _get_ocr():
    global _ocr_engine
    if _ocr_engine is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _ocr_engine = RapidOCR()
        except Exception:
            _ocr_engine = False
    return _ocr_engine if _ocr_engine else None

# ---------------------------------------------------------------------------
# Logger — escribe en %APPDATA%/Limpieza/renamer.log
# ---------------------------------------------------------------------------
def _get_logger() -> logging.Logger:
    logger = logging.getLogger("limpieza.renamer")
    if not logger.handlers:
        log_dir = os.path.join(
            os.environ.get("APPDATA", os.path.expanduser("~")), "Limpieza"
        )
        os.makedirs(log_dir, exist_ok=True)
        fh = logging.FileHandler(
            os.path.join(log_dir, "renamer.log"), encoding="utf-8"
        )
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(fh)
        logger.setLevel(logging.DEBUG)
    return logger

# ---------------------------------------------------------------------------
# Stopwords espanol + ingles
# ---------------------------------------------------------------------------
_STOPWORDS = {
    'de','la','el','en','y','a','los','del','se','las','un','por','con',
    'una','su','para','es','al','lo','como','más','pero','sus','le','ya',
    'o','este','si','porque','esta','entre','cuando','muy','sin','sobre',
    'también','me','hasta','hay','donde','quien','desde','todo','nos','durante',
    'todos','uno','les','ni','contra','otros','ese','eso','ante','ellos','e',
    'esto','antes','algunos','unos','otro','otras','otra','él','tanto','esa',
    'estos','mucho','quienes','nada','muchos','cual','sea','poco','ella',
    'estar','haber','estas','estaba','estamos','estaban','fue','han','sido',
    'the','of','and','to','in','is','for','on','that','with','this','are',
    'was','have','from','not','but','they','been','has','its','an','at',
    'http','www','com','net','org','pdf','doc','xlsx','jpg','png','nan',
    'none','true','false','null',
}

# Nombres geograficos que no deben aparecer como entidad ni keyword
_GEO_NAMES = {
    'municipio','alcaldia','gobernacion','departamento','distrito',
    'bogota','medellin','cali','barranquilla','cartagena','cucuta',
    'bucaramanga','pereira','manizales','ibague','villavicencio',
    'pasto','monteria','sincelejo','valledupar','neiva','armenia',
    'popayan','tunja','florencia','fusagasuga','soacha','bello',
    'envigado','itagui','soledad','buenaventura','palmira','chia',
    'zipaquira','facatativa','girardot','barrancabermeja','duitama',
    'sogamoso','espinal','dosquebradas','floridablanca','giron',
    'colombia','bogotá','medellín','cúcuta','peréira',
}

# Palabras de direcciones — si una entidad LOC contiene alguna, se descarta
_ADDRESS_WORDS = {
    'calle','carrera','avenida','transversal','diagonal','autopista',
    'cra','cll','av','tvn','dg','via','km','manzana','bloque','piso',
    'apartamento','apto','local','oficina','bodega','torre','barrio',
    'sector','urbanizacion','conjunto','vereda','municipio','departamento',
    'street','avenue','road','blvd','suite','floor','apt',
}

# Canales de pago — son medios, no entidades principales
_PAYMENT_CHANNELS = {'pse', 'nequi', 'daviplata', 'rappipay', 'bold', 'wompi',
                     'mercadopago', 'paypal', 'stripe', 'payoneer', 'wise'}

# Tipos de documento — orden de prioridad
_DOC_TYPES = [
    # Financieros
    'comprobante','extracto','estado de cuenta','certificado bancario',
    'certificado de saldo','certificado tributario','declaracion de renta',
    'pago de credito','pago credito','credito','prestamo',
    'factura','recibo','transferencia','consignacion','pago','cobro',
    # Salud
    'certificado medico','certificado de salud','historia clinica',
    'incapacidad','formula medica','resultado','examen','orden medica',
    # Laborales / educativos
    'contrato','certificado laboral','certificado de ingresos',
    'desprendible','colilla de pago','liquidacion','carta laboral',
    'diploma','acta de grado','certificado de estudios','carnet',
    # Gobierno / legal
    'certificado','constancia','acta','resolucion','notificacion',
    'paz y salvo','poder','escritura','promesa de compraventa',
    # Seguros / vehiculos
    'poliza','soat','certificado de tradicion','matricula',
    # Servicios publicos
    'factura de energia','factura de agua','factura de gas',
    'factura de internet','factura de telefono',
    # Genericos
    'contrato','acuerdo','convenio','carta','oficio','memorando',
    'informe','reporte','resumen','solicitud','cotizacion',
    'presupuesto','orden','pedido','nota',
    'invoice','receipt','statement','report','contract','certificate',
]

# Entidades conocidas — (patron_regex, nombre_normalizado)
_KNOWN_ENTITIES: List[tuple] = [
    # ── Bancos Colombia ──────────────────────────────────────────────
    (r'bancolombia',              'Bancolombia'),
    (r'davivienda',               'Davivienda'),
    (r'banco\s*de\s*bogot',       'BancoBogota'),
    (r'banco\s*de\s*occidente',   'BancoOccidente'),
    (r'banco\s*popular',          'BancoPopular'),
    (r'banco\s*agrario',          'BancoAgrario'),
    (r'banco\s*caja\s*social|bcsc','BCSC'),
    (r'banco\s*falabella',        'BancoFalabella'),
    (r'banco\s*pichincha',        'Pichincha'),
    (r'bbva',                     'BBVA'),
    (r'colpatria',                'Colpatria'),
    (r'itau',                     'Itau'),
    (r'scotiabank',               'Scotiabank'),
    (r'gnb\s*sudameris',          'GNBSudameris'),
    (r'citibank',                 'Citibank'),
    (r'av\s*villas',              'AVVillas'),
    (r'coopcentral',              'Coopcentral'),
    (r'american\s*express|amex',  'Amex'),
    (r'visa\b',                   'Visa'),
    (r'mastercard',               'Mastercard'),
    # ── Fintech / pagos digitales ─────────────────────────────────────
    (r'nequi',                    'Nequi'),
    (r'daviplata',                'Daviplata'),
    (r'nubank|nu\b',              'Nu'),
    (r'rappipay',                 'RappiPay'),
    (r'bold\b',                   'Bold'),
    (r'wompi',                    'Wompi'),
    (r'pse\b',                    'PSE'),
    (r'paypal',                   'PayPal'),
    (r'stripe',                   'Stripe'),
    (r'mercado\s*pago',           'MercadoPago'),
    (r'payoneer',                 'Payoneer'),
    (r'transferwise|wise\b',      'Wise'),
    # ── Salud Colombia ────────────────────────────────────────────────
    (r'nueva\s*eps',              'NuevaEPS'),
    (r'sanitas',                  'Sanitas'),
    (r'sura\s*eps|eps\s*sura',    'SuraEPS'),
    (r'compensar',                'Compensar'),
    (r'coosalud',                 'Coosalud'),
    (r'salud\s*total',            'SaludTotal'),
    (r'famisanar',                'Famisanar'),
    (r'medimas',                  'Medimas'),
    (r'mutual\s*ser',             'MutualSer'),
    (r'clinica|hospital|centro\s*medico', 'CentroMedico'),
    # ── Pensiones / cesantias ─────────────────────────────────────────
    (r'colpensiones',             'Colpensiones'),
    (r'porvenir',                 'Porvenir'),
    (r'proteccion\b',             'Proteccion'),
    (r'colfondos',                'Colfondos'),
    (r'skandia',                  'Skandia'),
    (r'old\s*mutual',             'OldMutual'),
    # ── Gobierno Colombia ─────────────────────────────────────────────
    (r'dian\b',                   'DIAN'),
    (r'ugpp\b',                   'UGPP'),
    (r'supersalud',               'Supersalud'),
    (r'superfinanciera',          'Superfinanciera'),
    (r'runt\b',                   'RUNT'),
    (r'registraduria',            'Registraduria'),
    (r'alcaldia',                 'Alcaldia'),
    (r'gobernacion',              'Gobernacion'),
    (r'notaria',                  'Notaria'),
    # ── Seguros ───────────────────────────────────────────────────────
    (r'sura\s*seguro|seguros\s*sura', 'SuraSeguros'),
    (r'axa\s*colpatria',          'AXAColpatria'),
    (r'liberty\s*seguro',         'Liberty'),
    (r'mapfre',                   'Mapfre'),
    (r'bolivar\s*seguro',         'BolivarSeguros'),
    (r'\bsoat\b',                 'SOAT'),
    # ── Servicios publicos ────────────────────────────────────────────
    (r'enel|codensa',             'Codensa'),
    (r'epm\b',                    'EPM'),
    (r'emcali',                   'Emcali'),
    (r'acueducto',                'Acueducto'),
    (r'gas\s*natural|gases\s*del', 'GasNatural'),
    (r'claro\b',                  'Claro'),
    (r'movistar',                 'Movistar'),
    (r'tigo\b',                   'Tigo'),
    (r'etb\b',                    'ETB'),
    (r'une\b',                    'UNE'),
    (r'directv',                  'DirecTV'),
    # ── Educacion ─────────────────────────────────────────────────────
    (r'uniandes',                 'Uniandes'),
    (r'nacional\s*de\s*colombia', 'UNAL'),
    (r'javeriana',                'Javeriana'),
    (r'uninorte',                 'Uninorte'),
    (r'eafit',                    'EAFIT'),
    (r'icetex',                   'ICETEX'),
    (r'sena\b',                   'SENA'),
    # ── Tech / plataformas globales ───────────────────────────────────
    (r'amazon',                   'Amazon'),
    (r'google',                   'Google'),
    (r'microsoft',                'Microsoft'),
    (r'apple',                    'Apple'),
    (r'netflix',                  'Netflix'),
    (r'spotify',                  'Spotify'),
    (r'uber\b',                   'Uber'),
    (r'airbnb',                   'Airbnb'),
]


def _clean_token(token: str) -> str:
    nfkd  = unicodedata.normalize('NFKD', token)
    ascii_ = nfkd.encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-zA-Z0-9]', '', ascii_)


def _is_address(text: str) -> bool:
    """Devuelve True si el texto parece una direccion postal."""
    low = text.lower()
    # Contiene numero + palabra de calle
    has_number = bool(re.search(r'\d', text))
    has_street = any(w in low for w in _ADDRESS_WORDS)
    # O es muy corto y solo tiene numeros/letras tipicas de direccion
    looks_like_num = bool(re.fullmatch(r'[\w\s#\-\.]{1,12}', text) and has_number)
    return (has_number and has_street) or (looks_like_num and has_street)


# ---------------------------------------------------------------------------
# Extraccion de texto
# ---------------------------------------------------------------------------

def _extract_text(path: str, max_chars: int = 2000) -> str:
    _, ext = os.path.splitext(path)
    ext = ext.lower()
    parts: list[str] = []
    try:
        if ext == '.pdf':
            import fitz
            doc = fitz.open(path)
            try:
                for page in doc[:2]:
                    blocks = page.get_text("blocks")
                    blocks.sort(key=lambda b: (round(b[1] / 20), b[0]))
                    for b in blocks:
                        line = b[4].strip()
                        if line:
                            parts.append(line)
                    if sum(len(p) for p in parts) >= max_chars:
                        break

                # OCR solo si el texto nativo es escaso (PDF escaneado)
                native_len = sum(len(p) for p in parts)
                if native_len < 200:
                    ocr = _get_ocr()
                    if ocr:
                        import numpy as np
                        for page in doc[:2]:
                            pix = page.get_pixmap(dpi=150, alpha=False)
                            img = np.frombuffer(
                                pix.samples, dtype=np.uint8
                            ).reshape(pix.height, pix.width, 3)
                            result, _ = ocr(img)
                            if result:
                                parts.append(' '.join(r[1] for r in result))
                            if sum(len(p) for p in parts) >= max_chars:
                                break
            finally:
                doc.close()
        elif ext in {'.docx', '.doc'}:
            from docx import Document
            import gc as _gc
            _doc = Document(path)
            for para in _doc.paragraphs:
                parts.append(para.text)
                if sum(len(p) for p in parts) >= max_chars:
                    break
            del _doc; _gc.collect()
        elif ext in {'.xlsx', '.xls'}:
            import openpyxl
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            for i, row in enumerate(wb.active.iter_rows(values_only=True)):
                parts.append(' '.join(str(c) for c in row if c is not None))
                if i > 30 or sum(len(p) for p in parts) >= max_chars:
                    break
            wb.close()
        elif ext in {'.txt', '.md', '.csv', '.log'}:
            with open(path, encoding='utf-8', errors='ignore') as f:
                parts.append(f.read(max_chars))
        elif ext in {'.jpg', '.jpeg', '.png', '.tiff'}:
            from PIL import Image
            from PIL.ExifTags import TAGS
            img = Image.open(path)
            exif = img._getexif() or {}
            img.close()
            for tag_id, val in exif.items():
                if TAGS.get(tag_id, '') in ('ImageDescription', 'XPComment', 'XPTitle'):
                    parts.append(str(val))
            if not parts:
                parts.append(os.path.splitext(os.path.basename(path))[0])
    except Exception:
        parts = [os.path.splitext(os.path.basename(path))[0]]
    result = '\n'.join(parts)[:max_chars]
    _get_logger().debug(
        "TEXTO_EXTRAIDO archivo=%r chars=%d\n%s\n%s",
        os.path.basename(path), len(result), "-" * 60, result
    )
    return result


# ---------------------------------------------------------------------------
# Deteccion de tipo de documento
# ---------------------------------------------------------------------------

def _detect_doc_type(text: str) -> Optional[str]:
    first = text[:600].lower()
    for doc_type in _DOC_TYPES:
        if doc_type in first:
            return doc_type.capitalize()
    return None


def _known_entity(text: str) -> Optional[str]:
    """Busca bancos, fintech y entidades conocidas en el texto.
    Devuelve la que aparece MAS TEMPRANO. Los canales de pago (PSE, Nequi…)
    solo se usan si no hay ninguna entidad real."""
    low = text.lower()
    best_pos      = len(low) + 1
    best_name     = None
    fallback_pos  = len(low) + 1
    fallback_name = None
    for pattern, name in _KNOWN_ENTITIES:
        m = re.search(pattern, low)
        if not m:
            continue
        is_channel = name.lower() in _PAYMENT_CHANNELS
        if is_channel:
            if m.start() < fallback_pos:
                fallback_pos  = m.start()
                fallback_name = name
        else:
            if m.start() < best_pos:
                best_pos  = m.start()
                best_name = name
    return best_name or fallback_name


# ---------------------------------------------------------------------------
# Entidades spaCy (sin direcciones)
# ---------------------------------------------------------------------------

_nlp = None

def _get_nlp():
    global _nlp
    if _nlp is None:
        try:
            import spacy
            _nlp = spacy.load('es_core_news_sm')
        except Exception:
            _nlp = False
    return _nlp if _nlp else None


def _spacy_entities(text: str) -> dict:
    """Devuelve {'orgs': [...], 'persons': [...]} separados."""
    nlp = _get_nlp()
    result = {'orgs': [], 'persons': []}
    if not nlp:
        return result
    try:
        doc = nlp(text[:1500])
        for ent in doc.ents:
            raw = ent.text.strip()
            if _is_address(raw):
                continue
            # Descartar codigos de referencia/transaccion (contienen 4+ digitos seguidos)
            if re.search(r'\d{4}', raw):
                continue
            clean = _clean_token(raw)
            low   = clean.lower()
            if len(clean) < 3 or low in _STOPWORDS or low in _GEO_NAMES:
                continue
            if ent.label_ == 'ORG' and clean not in result['orgs']:
                result['orgs'].append(clean)
            elif ent.label_ in ('PER', 'PERSON') and clean not in result['persons']:
                result['persons'].append(clean)
    except Exception:
        pass
    return result


# ---------------------------------------------------------------------------
# Keywords TF-IDF simple
# ---------------------------------------------------------------------------

_GENERIC_WORDS = {
    # Ingles generico
    'your','page','make','this','that','with','from','have','been',
    'will','would','could','should','also','then','than','when',
    'tipo','dato','item','list','file','name','date','time','user',
    # Español generico
    'para','como','todo','toda','todos','aqui','alli','otro','otra',
    'total','valor','monto','numero','cuenta','codigo','referencia',
    'fecha','firma','sello','señor','señora','ciudad','pais',
    # Encabezados de secciones / etiquetas de formulario
    'datos','dato','cliente','usuario','titular','beneficiario',
    'resumen','descripcion','informacion','detalle','detalles',
    'transaccion','operacion','servicio','servicios','producto',
    'pago','pagado','hora','minuto','segundo','valor','monto','total',
    'comercio','comercial','costo','cobro','cargo','cuota','saldo',
    'aprobado','exitoso','exitosa','realizado','realizada','generado',
    'direccion','telefono','celular','email','correo','identificacion',
    'estado','municipio','ciudad','pais','region','localidad',
    'nombre','apellido','cedula','nit','rut','documento',
    'autorizacion','aprobada','aprobado','rechazada','pendiente',
    # Vocabulario formularios DIAN / tributarios
    'actividad','economica','declaracion','impuesto','renta','iva',
    'retencion','patrimonio','ingresos','egresos','gastos','costos',
    'casilla','periodo','gravable','contribuyente','nit','rut',
    'formulario','instructivo','diligenciamiento','liquidacion',
    'sancion','intereses','anticipo','saldo','pagar','favor',
    'brutos','netos','exentos','gravados','descuentos','deducciones',
    'concepto','descripcion','observaciones','notas','subtotal',
}

def _tfidf_keywords(text: str, n: int = 3,
                    boost: Optional[set] = None) -> List[str]:
    tokens = re.findall(r'[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]{4,}', text)
    freq: dict[str, int] = {}
    for t in tokens:
        tl = t.lower()
        if tl in _STOPWORDS or tl in _GENERIC_WORDS or tl in _GEO_NAMES:
            continue
        # Ignorar palabras que sean solo consonantes o sin vocales (codigos)
        if not re.search(r'[aeiouáéíóúü]', tl):
            continue
        score = 2 if (boost and tl in boost) else 1
        freq[tl] = freq.get(tl, 0) + score
    return sorted(freq, key=lambda w: freq[w], reverse=True)[:n]


# ---------------------------------------------------------------------------
# Fecha
# ---------------------------------------------------------------------------

_MONTHS_ES = {
    'enero':'01','febrero':'02','marzo':'03','abril':'04',
    'mayo':'05','junio':'06','julio':'07','agosto':'08',
    'septiembre':'09','octubre':'10','noviembre':'11','diciembre':'12',
    'ene':'01','feb':'02','mar':'03','abr':'04','may':'05','jun':'06',
    'jul':'07','ago':'08','sep':'09','oct':'10','nov':'11','dic':'12',
}

def _extract_date(text: str) -> Optional[str]:
    # YYYY-MM-DD o YYYY/MM/DD
    m = re.search(r'\b(20[12]\d)[/-](\d{1,2})[/-]\d{1,2}', text)
    if m:
        return f'{m.group(1)}-{int(m.group(2)):02d}'
    # DD/MM/YYYY o MM/DD/YYYY — si el segundo numero >12 es dia, el primero es mes
    m = re.search(r'\b(\d{1,2})[/-](\d{1,2})[/-](20[12]\d)\b', text)
    if m:
        d1, d2 = int(m.group(1)), int(m.group(2))
        month = d1 if d2 > 12 else d2
        return f'{m.group(3)}-{month:02d}'
    # "15 de marzo de 2024" o "marzo 2024"
    low = text.lower()
    for mes, num in _MONTHS_ES.items():
        m = re.search(rf'\b(\d{{1,2}})\s+de\s+{mes}\s+de\s+(20[12]\d)\b', low)
        if m:
            return f'{m.group(2)}-{num}'
        m = re.search(rf'\b{mes}\s+(20[12]\d)\b', low)
        if m:
            return f'{m.group(1)}-{num}'
    # Solo año
    m = re.search(r'\b(20[12]\d)\b', text)
    return m.group(1) if m else None


# ---------------------------------------------------------------------------
# API publica
# ---------------------------------------------------------------------------

def _date_from_file(path: str) -> Optional[str]:
    """Fecha de modificacion del archivo como ultimo recurso."""
    try:
        from datetime import datetime
        ts = os.path.getmtime(path)
        d  = datetime.fromtimestamp(ts)
        return f'{d.year}-{d.month:02d}'
    except Exception:
        return None


def _extract_title(path: str, text: str) -> Optional[str]:
    """
    Extrae el titulo real del documento:
    - PDF: metadato 'title' del PDF
    - Word: core_properties.title
    - Texto/CSV: primera linea no vacia y significativa
    Devuelve None si no encuentra nada util.
    """
    _, ext = os.path.splitext(path)
    ext = ext.lower()

    try:
        if ext == '.pdf':
            import fitz
            doc = fitz.open(path)
            try:
                title = (doc.metadata or {}).get('title', '').strip()
            finally:
                doc.close()
            if title and len(title) > 3 and title.lower() not in _STOPWORDS:
                return title

        elif ext in {'.docx', '.doc'}:
            from docx import Document
            props = Document(path).core_properties
            title = (props.title or '').strip()
            if title and len(title) > 3:
                return title
    except Exception:
        pass

    # Fallback: primera linea con contenido real del texto extraido
    for line in text.splitlines():
        line = line.strip()
        # Debe tener al menos 4 chars, no ser solo numeros, no ser una direccion
        if (len(line) >= 4 and not line.isdigit()
                and not _is_address(line)
                and len(line) <= 80):
            words = re.findall(r'[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]{3,}', line)
            meaningful = [w for w in words if w.lower() not in _STOPWORDS
                          and w.lower() not in _GENERIC_WORDS]
            if len(meaningful) >= 2:
                # Tomar las primeras 3 palabras significativas como titulo
                return ' '.join(meaningful[:3])
    return None




def suggest_name(path: str, dest_folder: Optional[str] = None) -> str:
    """
    Sugiere un nombre para `path` usando reglas sobre el texto extraido.
    dest_folder: pista de contexto (no usada actualmente).
    """
    _, ext = os.path.splitext(path)
    text   = _extract_text(path)
    _log   = _get_logger()

    doc_type  = _detect_doc_type(text)
    known_ent = _known_entity(text)
    date      = _extract_date(text) or _extract_date(os.path.basename(path)) or _date_from_file(path)
    keywords  = _tfidf_keywords(text, n=6)

    fname_words = {w.lower() for w in re.findall(r'[a-zA-Z]{4,}',
                   os.path.splitext(os.path.basename(path))[0])}

    seen: set[str] = set()

    def _add(token: str) -> Optional[str]:
        """Convierte un token en segmentos Titulo_separados. None si vacio/ya visto."""
        parts: list[str] = []
        for w in token.strip().split():
            clean = _clean_token(w)
            if not clean or len(clean) < 2:
                continue
            if re.search(r'\d{4}', clean):
                continue
            low = clean.lower()
            if low in seen or low in _STOPWORDS or low in _GENERIC_WORDS:
                continue
            seen.add(low)
            parts.append(clean.capitalize())
        return '_'.join(parts) if parts else None

    segments: list[str] = []

    # 1. Tipo de documento
    if doc_type:
        v = _add(doc_type)
        if v:
            segments.append(v)

    # 2. Entidad conocida
    if known_ent:
        v = _add(known_ent.replace('_', ' '))
        if v:
            segments.append(v)

    # 3. Keywords descriptivos (max 2) cuando no hay tipo o para enriquecer
    kw_added = 0
    for kw in keywords:
        if kw_added >= 2:
            break
        if kw.lower() in fname_words:
            continue
        v = _add(kw)
        if v:
            segments.append(v)
            kw_added += 1

    # 4. Fecha siempre al final
    if date:
        segments.append(date)

    if not segments:
        base = re.sub(r'[^a-zA-Z0-9_\-]', '_',
                      os.path.splitext(os.path.basename(path))[0])
        segments = [base or 'Archivo']

    nombre_final = '_'.join(segments) + ext
    _log.debug(
        "NOMBRE_FINAL archivo=%r → %r  [tipo=%r entidad=%r fecha=%r]",
        os.path.basename(path), nombre_final,
        doc_type, known_ent, date,
    )
    return nombre_final
