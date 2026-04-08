"""
Panel de vista previa de archivos.

Tipos soportados y dependencias opcionales:
  Imagen       Pillow           pip install Pillow
  GIF animado  Pillow           (incluido)
  EXIF         Pillow           (incluido)
  PDF          PyMuPDF          pip install PyMuPDF
  PDF (texto)  pypdf            pip install pypdf
  Word         python-docx      pip install python-docx
  Excel        openpyxl         pip install openpyxl
  PowerPoint   python-pptx      pip install python-pptx
  Audio        mutagen          pip install mutagen
  Video        opencv-python    pip install opencv-python
  SQL / codigo sin dependencia extra
"""
from __future__ import annotations

import os
import shutil
import tempfile
from tkinter import ttk
from typing import Optional

import customtkinter as ctk

from config.palette import (ACCENT, ACCENT_TEXT, AUDIO, BG, BORDER, DANGER,
                             ELEVATED, INFO, MUTED, PANEL, PURPLE, SUCCESS,
                             TEXT, VIDEO, WARNING)
from core.models import FileItem

# ---------------------------------------------------------------------------
# Extensiones reconocidas
# ---------------------------------------------------------------------------
_IMG_EXTS   = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff', '.ico'}
_AUDIO_EXTS = {'.mp3', '.wav', '.flac', '.aac', '.ogg', '.m4a', '.wma', '.opus'}
_VIDEO_EXTS = {'.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm', '.m4v'}
_CODE_EXTS  = {'.py', '.js', '.ts', '.html', '.css', '.json', '.xml', '.yaml',
               '.yml', '.sh', '.bat', '.rb', '.java', '.c', '.cpp', '.h',
               '.rs', '.go', '.php', '.swift', '.kt', '.scala', '.sql'}
_TEXT_EXTS  = _CODE_EXTS | {'.txt', '.md', '.csv', '.log', '.ini', '.toml',
                             '.cfg', '.conf', '.env'}

# ---------------------------------------------------------------------------
# Badges por tipo (color_fondo, etiqueta)
# ---------------------------------------------------------------------------
_BADGE: dict[str, tuple[str, str]] = {
    'img':   (ACCENT,   'Imagen'),
    'pdf':   (DANGER,   'PDF'),
    'docx':  (INFO,     'Word'),
    'xlsx':  (SUCCESS,  'Excel'),
    'pptx':  (WARNING,  'PowerPoint'),
    'sql':   (PURPLE,   'SQL'),
    'audio': (AUDIO,    'Audio'),
    'video': (VIDEO,    'Video'),
    'code':  (MUTED,    'Codigo'),
    'text':  (MUTED,    'Texto'),
}


def _badge_key(ext: str) -> str:
    if ext in _IMG_EXTS:           return 'img'
    if ext == '.pdf':              return 'pdf'
    if ext in {'.docx', '.doc'}:   return 'docx'
    if ext in {'.xlsx', '.xls'}:   return 'xlsx'
    if ext in {'.pptx', '.ppt'}:   return 'pptx'
    if ext == '.sql':              return 'sql'
    if ext in _AUDIO_EXTS:         return 'audio'
    if ext in _VIDEO_EXTS:         return 'video'
    if ext in _CODE_EXTS:          return 'code'
    return 'text'


# ---------------------------------------------------------------------------
# Panel principal
# ---------------------------------------------------------------------------

class PreviewPanel:
    """
    Panel de vista previa intercambiable.
    Uso:
        panel = PreviewPanel(frame)
        panel.show(item)   # mostrar archivo
        panel.clear()      # placeholder
        panel.on_resize()  # llamar cuando el contenedor cambia de tamano
    """

    def __init__(self, master: ctk.CTkFrame) -> None:
        self._outer        = master
        master.pack_propagate(False)
        self._current      : Optional[FileItem] = None
        self._preview_ref  = None          # evita GC de CTkImage
        self._pdf_doc      = None          # fitz.Document abierto
        self._pdf_page     = 0
        self._tmp_path     : Optional[str] = None   # copia temporal del archivo activo
        self._pdf_img_lbl  = None          # CTkLabel persistente para paginas PDF
        self._pdf_nav_lbl  = None
        self._pdf_prev_btn = None
        self._pdf_next_btn = None
        self._build(master)

    # ------------------------------------------------------------------
    # Construccion
    # ------------------------------------------------------------------

    def _build(self, master: ctk.CTkFrame) -> None:
        # Recuadro con borde que contiene el scroll del preview
        box = ctk.CTkFrame(master, corner_radius=2,
                           border_width=1, border_color=BORDER,
                           fg_color=PANEL)
        box.pack(fill='both', expand=True, padx=2, pady=(2, 0))

        self._scroll = ctk.CTkScrollableFrame(box, corner_radius=0, label_text='')
        self._scroll.pack(fill='both', expand=True)
        self._scroll.columnconfigure(0, weight=1)

        # Barra inferior: nombre + peso del archivo
        self._info_bar = ctk.CTkFrame(master, corner_radius=0,
                                      fg_color=ELEVATED, height=24)
        self._info_bar.pack(fill='x', padx=2, pady=(0, 2))
        self._info_bar.pack_propagate(False)

        self._placeholder()

    # ------------------------------------------------------------------
    # API publica
    # ------------------------------------------------------------------

    def show(self, item: FileItem) -> None:
        same = (self._current is not None and
                self._current.full_path == item.full_path)
        if not same:
            self._pdf_page = 0
        self._close_pdf()
        self._cleanup_tmp()
        self._current = item
        self._clear()

        _, ext = os.path.splitext(item.name)
        ext = ext.lower()

        # Copiar a temporal para no bloquear el archivo original
        tmp = self._make_tmp(item.full_path)

        # Barra inferior: nombre + peso
        for w in self._info_bar.winfo_children():
            w.destroy()
        name_display = item.name if len(item.name) <= 38 else item.name[:35] + '...'
        ctk.CTkLabel(
            self._info_bar, text=f'  {name_display}',
            font=ctk.CTkFont(family='Segoe UI', size=10),
            text_color=TEXT, anchor='w',
        ).pack(side='left', fill='x', expand=True)
        ctk.CTkLabel(
            self._info_bar, text=f'{item.size_formatted}  ',
            font=ctk.CTkFont(family='Segoe UI', size=10),
            text_color=MUTED, anchor='e',
        ).pack(side='right')

        if   ext in _IMG_EXTS:          self._prev_image(tmp)
        elif ext == '.pdf':             self._prev_pdf(tmp)
        elif ext == '.docx':            self._prev_docx(tmp)
        elif ext == '.doc':             self._note('Solo se soporta .docx\n(Word moderno)')
        elif ext == '.xlsx':            self._prev_xlsx(tmp)
        elif ext in {'.xls'}:           self._note('Solo se soporta .xlsx\n(openpyxl no lee .xls)')
        elif ext == '.pptx':            self._prev_pptx(tmp)
        elif ext == '.ppt':             self._note('Solo se soporta .pptx\n(PowerPoint moderno)')
        elif ext in _AUDIO_EXTS:        self._prev_audio(tmp)
        elif ext in _VIDEO_EXTS:        self._prev_video(tmp)
        elif ext in _TEXT_EXTS:         self._prev_text(tmp)
        else:                           self._note(f'Sin vista previa para *{ext or "sin extension"}')

    def clear(self) -> None:
        self._current = None
        self._pdf_page = 0
        self._close_pdf()
        self._cleanup_tmp()
        self._clear()
        for w in self._info_bar.winfo_children():
            w.destroy()
        self._placeholder()

    def release(self) -> None:
        """Libera todos los handles de archivo abiertos sin limpiar la UI."""
        self._close_pdf()
        self._cleanup_tmp()
        self._preview_ref = None

    def on_resize(self) -> None:
        if self._current:
            self.show(self._current)

    # ------------------------------------------------------------------
    # Utilidades internas
    # ------------------------------------------------------------------

    @property
    def _w(self) -> int:
        """Ancho disponible dentro del scroll."""
        return max(80, self._scroll.winfo_width() - 20)

    @property
    def _h(self) -> int:
        """Alto disponible: usa el frame exterior para heredar el alto real del contenedor."""
        info_bar_h = 28  # altura de la barra inferior
        return max(120, self._outer.winfo_height() - info_bar_h - 10)

    def _clear(self) -> None:
        for w in self._scroll.winfo_children():
            w.destroy()
        self._preview_ref  = None
        self._pdf_img_lbl  = None
        self._pdf_nav_lbl  = None
        self._pdf_prev_btn = None
        self._pdf_next_btn = None

    def _make_tmp(self, path: str) -> str:
        """Copia el archivo a un temporal y devuelve la ruta. El original queda libre."""
        _, ext = os.path.splitext(path)
        try:
            tmp_fd, tmp_path = tempfile.mkstemp(suffix=ext)
            os.close(tmp_fd)
            shutil.copy2(path, tmp_path)
            self._tmp_path = tmp_path
            return tmp_path
        except Exception:
            # Si la copia falla, usar el original (mejor que nada)
            return path

    def _cleanup_tmp(self) -> None:
        if self._tmp_path:
            try:
                if os.path.exists(self._tmp_path):
                    os.remove(self._tmp_path)
            except Exception:
                pass
            self._tmp_path = None

    def _close_pdf(self) -> None:
        if self._pdf_doc:
            try:
                self._pdf_doc.close()
            except Exception:
                pass
            self._pdf_doc = None

    def _placeholder(self) -> None:
        ctk.CTkLabel(
            self._scroll,
            text='Seleccione un archivo\npara ver la vista previa',
            font=ctk.CTkFont(family='Segoe UI', size=12),
            text_color=MUTED, justify='center',
        ).pack(expand=True, pady=40)

    def _build_badge(self, ext: str) -> None:
        key = _badge_key(ext)
        color, label = _BADGE[key]
        badge = ctk.CTkFrame(self._scroll, corner_radius=2,
                             fg_color=color, height=22)
        badge.pack(fill='x', padx=8, pady=(8, 0))
        badge.pack_propagate(False)
        ctk.CTkLabel(
            badge, text=f'  {label}  •  {ext or "sin extension"}',
            font=ctk.CTkFont(family='Segoe UI', size=10, weight='bold'),
            text_color=ACCENT_TEXT, anchor='w',
        ).pack(fill='x', padx=4)

    def _build_meta(self, item: FileItem) -> None:
        card = ctk.CTkFrame(self._scroll, corner_radius=0, fg_color=ELEVATED)
        card.pack(fill='x', padx=8, pady=(4, 8))
        card.columnconfigure(1, weight=1)
        for i, (lbl, val) in enumerate([
            ('Nombre',     item.name),
            ('Tipo',       item.category),
            ('Peso',       item.size_formatted),
            ('Modificado', item.date_str),
        ]):
            ctk.CTkLabel(card, text=f'{lbl}:',
                         font=ctk.CTkFont(family='Segoe UI', size=10),
                         text_color=MUTED, anchor='w', width=72,
                         ).grid(row=i, column=0, sticky='w', padx=(8, 4), pady=2)
            display = val if len(val) <= 28 else val[:25] + '...'
            ctk.CTkLabel(card, text=display,
                         font=ctk.CTkFont(family='Segoe UI', size=10),
                         text_color=TEXT, anchor='w',
                         ).grid(row=i, column=1, sticky='ew', padx=(0, 8), pady=2)
        ctk.CTkFrame(card, height=6, fg_color='transparent').grid(
            row=4, column=0, columnspan=2)

    def _note(self, text: str) -> None:
        ctk.CTkLabel(
            self._scroll, text=text,
            font=ctk.CTkFont(family='Segoe UI', size=10),
            text_color=MUTED, justify='center',
            wraplength=max(120, self._w - 32),
        ).pack(pady=16, padx=8)

    def _sep(self, label: str = '') -> None:
        f = ctk.CTkFrame(self._scroll, corner_radius=0,
                         fg_color=ELEVATED, height=20)
        f.pack(fill='x', padx=8, pady=(6, 0))
        f.pack_propagate(False)
        if label:
            ctk.CTkLabel(f, text=f'  {label}',
                         font=ctk.CTkFont(family='Segoe UI', size=9),
                         text_color=MUTED, anchor='w',
                         ).pack(fill='x', padx=4)

    def _info_card(self, rows: list[tuple[str, str]]) -> None:
        """Tarjeta de pares (etiqueta, valor) reutilizable."""
        card = ctk.CTkFrame(self._scroll, corner_radius=0, fg_color=ELEVATED)
        card.pack(fill='x', padx=8, pady=(4, 8))
        card.columnconfigure(1, weight=1)
        for i, (lbl, val) in enumerate(rows):
            ctk.CTkLabel(card, text=f'{lbl}:',
                         font=ctk.CTkFont(family='Segoe UI', size=10),
                         text_color=MUTED, anchor='w', width=84,
                         ).grid(row=i, column=0, sticky='w', padx=(8, 4), pady=2)
            display = val if len(str(val)) <= 30 else str(val)[:27] + '...'
            ctk.CTkLabel(card, text=str(display),
                         font=ctk.CTkFont(family='Segoe UI', size=10),
                         text_color=TEXT, anchor='w',
                         ).grid(row=i, column=1, sticky='ew', padx=(0, 8), pady=2)
        ctk.CTkFrame(card, height=4, fg_color='transparent').grid(
            row=len(rows), column=0, columnspan=2)

    def _textbox(self, height: int = 300, mono: bool = False) -> ctk.CTkTextbox:
        font = ctk.CTkFont(family='Consolas' if mono else 'Segoe UI', size=10)
        box  = ctk.CTkTextbox(
            self._scroll, height=height, corner_radius=0,
            font=font, wrap='word' if not mono else 'none',
        )
        box.pack(fill='x', padx=8, pady=(4, 8))
        return box

    def _treeview(self, cols: list[str], height: int) -> tuple[ctk.CTkFrame, ttk.Treeview]:
        frame = ctk.CTkFrame(self._scroll, corner_radius=0, fg_color='transparent')
        frame.pack(fill='x', padx=8, pady=(4, 8))
        tree = ttk.Treeview(frame, columns=cols, show='headings',
                            style='App.Treeview', height=height)
        sv = ctk.CTkScrollbar(frame, orientation='vertical',   command=tree.yview)
        sh = ctk.CTkScrollbar(frame, orientation='horizontal', command=tree.xview)
        tree.configure(yscrollcommand=sv.set, xscrollcommand=sh.set)
        sv.pack(side='right', fill='y')
        sh.pack(side='bottom', fill='x')
        tree.pack(side='left', fill='both', expand=True)
        return frame, tree

    # ------------------------------------------------------------------
    # Imagen
    # ------------------------------------------------------------------

    def _prev_image(self, path: str) -> None:
        try:
            from PIL import Image
            img = Image.open(path)
            img.load()   # fuerza lectura completa y libera el handle de archivo
            ow, oh = img.size
            fmt      = img.format or 'desconocido'
            mode     = img.mode
            n_frames = getattr(img, 'n_frames', 1)

            max_w = self._w
            max_h = self._h
            ratio = min(max_w / ow, max_h / oh)
            nw, nh = max(1, int(ow * ratio)), max(1, int(oh * ratio))

            # Convertir a RGB para display seguro (RGBA, P, etc.)
            display_img = img.convert('RGB')
            img.close()  # cerrar handle original tras conversion
            display_img = display_img.resize((nw, nh), Image.LANCZOS)

            ci = ctk.CTkImage(light_image=display_img, dark_image=display_img,
                              size=(nw, nh))
            self._preview_ref = ci
            ctk.CTkLabel(self._scroll, image=ci, text='').pack(pady=(4, 2))

            info = f'{ow} x {oh} px  •  {fmt}  •  {mode}'
            if n_frames > 1:
                info += f'  •  {n_frames} frames'
            ctk.CTkLabel(self._scroll, text=info,
                         font=ctk.CTkFont(family='Segoe UI', size=10),
                         text_color=MUTED).pack(pady=(0, 4))

            # EXIF
            self._show_exif(img)

        except ImportError:
            self._note('Instale Pillow:\npip install Pillow')
        except Exception as exc:
            self._note(f'Error al cargar imagen:\n{exc}')

    def _show_exif(self, img) -> None:
        try:
            from PIL.ExifTags import TAGS
            exif_raw = img._getexif()
            if not exif_raw:
                return
            want = {'DateTime', 'Make', 'Model', 'Software',
                    'ExifImageWidth', 'ExifImageHeight', 'Flash',
                    'FocalLength', 'ISOSpeedRatings'}
            rows = []
            for tag_id, value in exif_raw.items():
                tag = TAGS.get(tag_id, '')
                if tag in want and value:
                    rows.append((tag, str(value)[:40]))
            if rows:
                self._sep('EXIF')
                self._info_card(rows)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # PDF  (navegacion de paginas, sin parpadeo)
    # ------------------------------------------------------------------

    def _prev_pdf(self, path: str) -> None:
        try:
            import fitz
            fitz.TOOLS.mupdf_display_errors(False)
            self._pdf_doc = fitz.open(path)
            total = len(self._pdf_doc)

            nav = ctk.CTkFrame(self._scroll, corner_radius=0, fg_color=ELEVATED)
            nav.pack(fill='x', padx=8, pady=(0, 4))

            self._pdf_prev_btn = ctk.CTkButton(
                nav, text='<', width=32, height=24, corner_radius=2,
                fg_color=PANEL, hover_color=BORDER, text_color=TEXT,
                state='disabled', command=self._pdf_prev,
            )
            self._pdf_prev_btn.pack(side='left', padx=(6, 2), pady=4)

            self._pdf_nav_lbl = ctk.CTkLabel(
                nav, text=f'{self._pdf_page + 1} / {total}',
                font=ctk.CTkFont(family='Segoe UI', size=10),
                text_color=TEXT, width=60,
            )
            self._pdf_nav_lbl.pack(side='left', padx=4)

            self._pdf_next_btn = ctk.CTkButton(
                nav, text='>', width=32, height=24, corner_radius=2,
                fg_color=PANEL, hover_color=BORDER, text_color=TEXT,
                state='normal' if total > 1 else 'disabled',
                command=self._pdf_next,
            )
            self._pdf_next_btn.pack(side='left', padx=(2, 6), pady=4)

            ctk.CTkLabel(
                nav,
                text=f'{total} pagina{"s" if total != 1 else ""}',
                font=ctk.CTkFont(family='Segoe UI', size=9),
                text_color=MUTED,
            ).pack(side='right', padx=8)

            self._pdf_img_lbl = ctk.CTkLabel(self._scroll, text='')
            self._pdf_img_lbl.pack(pady=(2, 8))

            self._pdf_render()

        except ImportError:
            self._pdf_text_fallback(path)
        except Exception as exc:
            self._note(f'Error al abrir PDF:\n{exc}')

    def _pdf_render(self) -> None:
        if not self._pdf_doc or not self._pdf_img_lbl:
            return
        try:
            import fitz
            from PIL import Image
            total   = len(self._pdf_doc)
            page    = self._pdf_doc[self._pdf_page]
            max_w   = self._w
            max_h   = self._h
            scale   = min(max_w / max(page.rect.width, 1),
                          max_h / max(page.rect.height, 1), 2.0)
            pix     = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            img     = Image.frombytes('RGB', [pix.width, pix.height], pix.samples)
            ratio   = min(max_w / img.width, max_h / img.height)
            nw, nh  = max(1, int(img.width * ratio)), max(1, int(img.height * ratio))
            img     = img.resize((nw, nh), Image.LANCZOS)
            ci      = ctk.CTkImage(light_image=img, dark_image=img, size=(nw, nh))
            self._preview_ref = ci
            self._pdf_img_lbl.configure(image=ci)
            if self._pdf_nav_lbl:
                self._pdf_nav_lbl.configure(text=f'{self._pdf_page + 1} / {total}')
            if self._pdf_prev_btn:
                self._pdf_prev_btn.configure(
                    state='normal' if self._pdf_page > 0 else 'disabled')
            if self._pdf_next_btn:
                self._pdf_next_btn.configure(
                    state='normal' if self._pdf_page < total - 1 else 'disabled')
        except Exception as exc:
            self._note(f'Error al renderizar pagina:\n{exc}')

    def _pdf_prev(self) -> None:
        if self._pdf_doc and self._pdf_page > 0:
            self._pdf_page -= 1
            self._pdf_render()

    def _pdf_next(self) -> None:
        if self._pdf_doc and self._pdf_page < len(self._pdf_doc) - 1:
            self._pdf_page += 1
            self._pdf_render()

    def _pdf_text_fallback(self, path: str) -> None:
        try:
            from pypdf import PdfReader
            reader  = PdfReader(path)
            total   = len(reader.pages)
            lines   = []
            for i, page in enumerate(reader.pages[:5]):
                text = (page.extract_text() or '').strip()
                if text:
                    lines.append(f'--- Pagina {i + 1} ---')
                    lines.append(text[:600])
            content = '\n'.join(lines) or '(Sin texto extraible)'
            self._sep(f'Texto extraido  •  {total} paginas')
            box = self._textbox(height=300, mono=False)
            box.insert('end', content)
            box.configure(state='disabled')
        except ImportError:
            self._note(
                'Para vista previa de PDF instale:\n'
                '  pip install PyMuPDF\n\n'
                'O para extraer texto:\n'
                '  pip install pypdf'
            )
        except Exception as exc:
            self._note(f'Error al leer PDF:\n{exc}')

    # ------------------------------------------------------------------
    # Word (.docx)
    # ------------------------------------------------------------------

    def _prev_docx(self, path: str) -> None:
        try:
            from docx import Document
            import tkinter as tk
            doc    = Document(path)
            paras  = [p for p in doc.paragraphs if p.text.strip()]
            tables = doc.tables

            # Barra de stats
            stat = ctk.CTkFrame(self._scroll, corner_radius=2, fg_color=ELEVATED, height=24)
            stat.pack(fill='x', padx=8, pady=(6, 0))
            stat.pack_propagate(False)
            ctk.CTkLabel(stat,
                text=f'  Word  •  {len(paras)} párrafos  •  {len(tables)} tabla(s)',
                font=ctk.CTkFont(family='Segoe UI', size=9),
                text_color=MUTED, anchor='w',
            ).pack(fill='x', padx=6)

            # Hoja de papel
            paper = ctk.CTkFrame(self._scroll, corner_radius=4,
                                  fg_color='#1E2128', border_width=1,
                                  border_color=BORDER)
            paper.pack(fill='x', padx=8, pady=(4, 8))

            # CTkTextbox con tags de estilo sobre el widget tk.Text subyacente
            box = ctk.CTkTextbox(paper, wrap='word',
                                  font=ctk.CTkFont(family='Segoe UI', size=10),
                                  fg_color='transparent', corner_radius=0,
                                  activate_scrollbars=False)
            box.pack(fill='both', expand=True, padx=2, pady=2)
            t = box._textbox  # widget tk.Text subyacente
            t.configure(padx=16, pady=12)
            t.tag_configure('h1',   font=('Segoe UI', 15, 'bold'),   foreground=ACCENT)
            t.tag_configure('h2',   font=('Segoe UI', 12, 'bold'),   foreground=TEXT)
            t.tag_configure('h3',   font=('Segoe UI', 11, 'bold'),   foreground=MUTED)
            t.tag_configure('body', font=('Segoe UI', 10),           foreground=TEXT,
                            spacing1=2, spacing3=4)
            t.tag_configure('sep',  font=('Segoe UI', 1),
                            background=BORDER, spacing1=6, spacing3=6)

            for para in paras[:120]:
                text  = para.text.strip()
                style = para.style.name.lower()
                if 'heading 1' in style or 'title' in style:
                    t.insert('end', f'{text}\n', 'h1')
                elif 'heading 2' in style:
                    t.insert('end', f'{text}\n', 'h2')
                elif 'heading' in style:
                    t.insert('end', f'{text}\n', 'h3')
                else:
                    t.insert('end', f'{text}\n', 'body')

            box.configure(state='disabled')

            # Tablas
            for ti, tbl in enumerate(tables[:2]):
                self._sep(f'Tabla {ti + 1}  •  {len(tbl.rows)} filas')
                rows  = [[c.text for c in r.cells] for r in tbl.rows[:20]]
                if not rows:
                    continue
                cols  = [str(i) for i in range(len(rows[0]))]
                col_w = max(60, (self._w - 24) // max(len(cols), 1))
                _, tree = self._treeview(cols, min(len(rows), 7))
                for i, h in enumerate(rows[0]):
                    tree.heading(str(i), text=h or chr(65 + i))
                    tree.column(str(i), width=col_w, anchor='w')
                for row in rows[1:]:
                    tree.insert('', 'end', values=row[:len(cols)])

        except ImportError:
            self._note('Para previsualizar Word instale:\npip install python-docx')
        except Exception as exc:
            self._note(f'Error al leer Word:\n{exc}')

    # ------------------------------------------------------------------
    # Excel (.xlsx)
    # ------------------------------------------------------------------

    def _prev_xlsx(self, path: str) -> None:
        try:
            import openpyxl
            from tkinter import ttk
            wb     = openpyxl.load_workbook(path, read_only=True, data_only=True)
            sheets = wb.sheetnames
            ws     = wb.active

            # Barra de hojas
            sheet_bar = ctk.CTkFrame(self._scroll, corner_radius=2,
                                      fg_color=ELEVATED, height=24)
            sheet_bar.pack(fill='x', padx=8, pady=(6, 0))
            sheet_bar.pack_propagate(False)
            ctk.CTkLabel(sheet_bar,
                text=f'  Excel  •  Hojas: {", ".join(sheets[:5])}{"…" if len(sheets) > 5 else ""}',
                font=ctk.CTkFont(family='Segoe UI', size=9),
                text_color=MUTED, anchor='w',
            ).pack(fill='x', padx=6)

            rows = []
            for row in ws.iter_rows(max_row=53, values_only=True):
                rows.append(['' if v is None else str(v) for v in row])
                if len(rows) >= 53:
                    break
            wb.close()

            if not rows:
                self._note('Hoja activa vacía')
                return

            max_cols = min(len(rows[0]), 12)
            headers  = rows[0][:max_cols]
            data     = rows[1:52]

            # Ancho de columna basado en contenido (max 160px)
            col_widths = []
            for ci in range(max_cols):
                vals = [str(rows[r][ci]) for r in range(min(len(rows), 10))
                        if ci < len(rows[r])]
                col_widths.append(min(160, max(55, max((len(v) for v in vals), default=4) * 8)))

            # Estilo para la cabecera
            style_id = 'XlsHeader.Treeview'
            s = ttk.Style()
            s.configure(style_id, rowheight=22, font=('Segoe UI', 9))
            s.configure(f'{style_id}.Heading',
                        background=ACCENT, foreground='#1C1F26',
                        font=('Segoe UI', 9, 'bold'), relief='flat')
            s.map(f'{style_id}.Heading', background=[('active', ACCENT)])

            frame = ctk.CTkFrame(self._scroll, corner_radius=0, fg_color='transparent')
            frame.pack(fill='x', padx=8, pady=(4, 8))
            cols = [str(i) for i in range(max_cols)]
            tree = ttk.Treeview(frame, columns=cols, show='headings',
                                style=style_id, height=min(len(data), 20))
            sv = ctk.CTkScrollbar(frame, orientation='vertical',   command=tree.yview)
            sh = ctk.CTkScrollbar(frame, orientation='horizontal', command=tree.xview)
            tree.configure(yscrollcommand=sv.set, xscrollcommand=sh.set)
            sv.pack(side='right', fill='y')
            sh.pack(side='bottom', fill='x')
            tree.pack(side='left', fill='both', expand=True)

            for i, h in enumerate(headers):
                tree.heading(str(i), text=h or chr(65 + i))
                tree.column(str(i), width=col_widths[i], anchor='w', stretch=False)

            tree.tag_configure('even', background=BG)
            tree.tag_configure('odd',  background=ELEVATED)
            for i, row in enumerate(data):
                tree.insert('', 'end', values=row[:max_cols],
                            tags=('even' if i % 2 == 0 else 'odd',))

            ctk.CTkLabel(self._scroll,
                text=f'  {len(data)} filas  •  {max_cols} columnas',
                font=ctk.CTkFont(family='Segoe UI', size=9),
                text_color=MUTED, anchor='w',
            ).pack(fill='x', padx=10, pady=(0, 6))

        except ImportError:
            self._note('Para previsualizar Excel instale:\npip install openpyxl')
        except Exception as exc:
            self._note(f'Error al leer Excel:\n{exc}')

    # ------------------------------------------------------------------
    # PowerPoint (.pptx)
    # ------------------------------------------------------------------

    def _prev_pptx(self, path: str) -> None:
        try:
            from pptx import Presentation
            from pptx.util import Pt
            prs    = Presentation(path)
            slides = prs.slides

            # Barra de stats
            stat = ctk.CTkFrame(self._scroll, corner_radius=2, fg_color=ELEVATED, height=24)
            stat.pack(fill='x', padx=8, pady=(6, 0))
            stat.pack_propagate(False)
            ctk.CTkLabel(stat,
                text=f'  PowerPoint  •  {len(slides)} diapositiva(s)',
                font=ctk.CTkFont(family='Segoe UI', size=9),
                text_color=MUTED, anchor='w',
            ).pack(fill='x', padx=6)

            # Una tarjeta por diapositiva (max 12)
            for si, slide in enumerate(slides[:12]):
                # Extraer title y cuerpo
                title_text = ''
                body_lines: list[str] = []
                for shape in slide.shapes:
                    if not shape.has_text_frame:
                        continue
                    is_title = (shape.shape_type == 13 or
                                (hasattr(shape, 'placeholder_format') and
                                 shape.placeholder_format is not None and
                                 shape.placeholder_format.idx == 0))
                    for para in shape.text_frame.paragraphs:
                        t = para.text.strip()
                        if not t:
                            continue
                        if is_title and not title_text:
                            title_text = t
                        else:
                            lvl = getattr(para, 'level', 0)
                            body_lines.append(('  ' * lvl) + '• ' + t)

                # Tarjeta
                card = ctk.CTkFrame(self._scroll, corner_radius=4,
                                     fg_color=ELEVATED, border_width=1,
                                     border_color=BORDER)
                card.pack(fill='x', padx=8, pady=(6, 0))

                # Cabecera de tarjeta: número de diapositiva
                hdr = ctk.CTkFrame(card, corner_radius=0, fg_color=ACCENT, height=4)
                hdr.pack(fill='x')

                inner = ctk.CTkFrame(card, corner_radius=0, fg_color='transparent')
                inner.pack(fill='x', padx=12, pady=(8, 10))

                # Número
                ctk.CTkLabel(inner,
                    text=f'{si + 1}',
                    font=ctk.CTkFont(family='Segoe UI', size=9, weight='bold'),
                    text_color=ACCENT, anchor='w',
                ).pack(anchor='w')

                # Título
                if title_text:
                    ctk.CTkLabel(inner,
                        text=title_text,
                        font=ctk.CTkFont(family='Segoe UI', size=13, weight='bold'),
                        text_color=TEXT, anchor='w',
                        wraplength=max(200, self._w - 60),
                    ).pack(anchor='w', pady=(2, 4))

                # Bullets
                for line in body_lines[:10]:
                    ctk.CTkLabel(inner,
                        text=line,
                        font=ctk.CTkFont(family='Segoe UI', size=10),
                        text_color=MUTED, anchor='w',
                        wraplength=max(200, self._w - 60),
                    ).pack(anchor='w', pady=1)

                if not title_text and not body_lines:
                    ctk.CTkLabel(inner,
                        text='(diapositiva sin texto)',
                        font=ctk.CTkFont(family='Segoe UI', size=9),
                        text_color=MUTED, anchor='w',
                    ).pack(anchor='w')

            if len(slides) > 12:
                ctk.CTkLabel(self._scroll,
                    text=f'  … y {len(slides) - 12} diapositiva(s) más',
                    font=ctk.CTkFont(family='Segoe UI', size=9),
                    text_color=MUTED, anchor='w',
                ).pack(fill='x', padx=10, pady=(4, 8))

        except ImportError:
            self._note('Para previsualizar PowerPoint instale:\npip install python-pptx')
        except Exception as exc:
            self._note(f'Error al leer PowerPoint:\n{exc}')

    # ------------------------------------------------------------------
    # Audio
    # ------------------------------------------------------------------

    def _prev_audio(self, path: str) -> None:
        try:
            from mutagen import File as MutaFile
            audio = MutaFile(path, easy=True)

            rows: list[tuple[str, str]] = []

            # Duracion y datos tecnicos
            if audio and hasattr(audio, 'info'):
                info = audio.info
                secs = getattr(info, 'length', 0) or 0
                mins = int(secs // 60)
                s    = int(secs % 60)
                rows.append(('Duracion', f'{mins}:{s:02d}'))

                br = getattr(info, 'bitrate', 0)
                if br:
                    rows.append(('Bitrate', f'{br // 1000} kbps'))

                sr = getattr(info, 'sample_rate', 0)
                if sr:
                    rows.append(('Frec. muestreo', f'{sr:,} Hz'))

                ch = getattr(info, 'channels', 0)
                if ch:
                    rows.append(('Canales', 'Mono' if ch == 1 else 'Stereo' if ch == 2 else str(ch)))

            # Tags ID3/Vorbis/etc.
            if audio:
                for key, label in [('title',  'Titulo'),
                                    ('artist', 'Artista'),
                                    ('album',  'Album'),
                                    ('date',   'Ano'),
                                    ('genre',  'Genero')]:
                    val = audio.get(key)
                    if val:
                        rows.append((label, str(val[0])))

            if rows:
                self._sep('Metadatos de audio')
                self._info_card(rows)
            else:
                self._note('Sin metadatos disponibles')

            # Indicador visual decorativo
            ctk.CTkLabel(
                self._scroll,
                text='[ audio ]',
                font=ctk.CTkFont(family='Segoe UI', size=28),
                text_color=AUDIO,
            ).pack(pady=16)

        except ImportError:
            self._note(
                'Para metadatos de audio instale:\n'
                '  pip install mutagen\n\n'
                'Soporta MP3, FLAC, OGG, M4A, WAV, etc.'
            )
        except Exception as exc:
            self._note(f'Error al leer audio:\n{exc}')

    # ------------------------------------------------------------------
    # Video
    # ------------------------------------------------------------------

    def _prev_video(self, path: str) -> None:
        try:
            import cv2
            cap = cv2.VideoCapture(path)

            fps     = cap.get(cv2.CAP_PROP_FPS) or 0
            total_f = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            v_w     = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            v_h     = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            duration = total_f / fps if fps else 0

            ret, frame = cap.read()
            cap.release()

            # Miniatura del primer frame
            if ret:
                try:
                    from PIL import Image
                    rgb     = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    img     = Image.fromarray(rgb)
                    max_w = self._w
                    max_h = self._h
                    ratio = min(max_w / img.width, max_h / img.height)
                    nw    = max(1, int(img.width  * ratio))
                    nh    = max(1, int(img.height * ratio))
                    img     = img.resize((nw, nh), Image.LANCZOS)
                    ci      = ctk.CTkImage(light_image=img, dark_image=img, size=(nw, nh))
                    self._preview_ref = ci
                    ctk.CTkLabel(self._scroll, image=ci, text='').pack(pady=(4, 2))
                    ctk.CTkLabel(
                        self._scroll, text='Primer frame',
                        font=ctk.CTkFont(family='Segoe UI', size=9),
                        text_color=MUTED,
                    ).pack()
                except Exception:
                    pass

            # Informacion tecnica
            rows: list[tuple[str, str]] = []
            if duration:
                mins = int(duration // 60)
                secs = int(duration % 60)
                rows.append(('Duracion', f'{mins}:{secs:02d}'))
            if v_w and v_h:
                rows.append(('Resolucion', f'{v_w} x {v_h} px'))
            if fps:
                rows.append(('FPS', f'{fps:.2f}'))
            if total_f:
                rows.append(('Total frames', str(total_f)))

            if rows:
                self._sep('Informacion de video')
                self._info_card(rows)

        except ImportError:
            self._note(
                'Para previsualizar video instale:\n'
                '  pip install opencv-python\n\n'
                'Soporta MP4, MKV, AVI, MOV, etc.'
            )
        except Exception as exc:
            self._note(f'Error al leer video:\n{exc}')

    # ------------------------------------------------------------------
    # Texto / codigo / SQL
    # ------------------------------------------------------------------

    def _prev_text(self, path: str) -> None:
        try:
            with open(path, 'r', encoding='utf-8', errors='replace') as f:
                lines = f.readlines()
            content = ''.join(lines[:80])
            if len(lines) > 80:
                content += f'\n... ({len(lines) - 80} lineas mas)'
            box = self._textbox(height=320, mono=True)
            box.insert('end', content)
            box.configure(state='disabled')
        except Exception as exc:
            self._note(f'No se pudo leer el archivo:\n{exc}')
