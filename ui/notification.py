"""
Toast de notificacion interactivo (NotificationPreview).

Se muestra en la esquina inferior derecha cuando el app detecta archivos
antiguos en modo segundo plano. Permite revisar, eliminar, mover o ignorar
archivos sin abrir la ventana principal.

Solo se instancia desde app._bg_check() (modo background).
Para uso normal con ventana visible, los resultados se muestran directamente
en la pestana Ejecucion sin toast.
"""
from __future__ import annotations

import os
from datetime import datetime
from tkinter import filedialog, messagebox
from typing import Callable, List, Optional

import customtkinter as ctk

from config.constants import COMMON_PATHS_KEYS

def _ai_predict(filename: str, n: int = 5) -> list[str]:
    try:
        from ai.trainer import get_predictor
        return get_predictor().predict(filename, n)
    except Exception:
        return []

def _ai_retrain() -> None:
    try:
        from ai.trainer import maybe_retrain
        maybe_retrain()
    except Exception:
        pass
from config.palette import (
    ACCENT, ACCENT_HOVER, ACCENT_TEXT, BG, BORDER, DANGER, DANGER_HOVER,
    ELEVATED, MUTED, PANEL, SELECTION, TEXT, WHITE,
)
from core.file_manager import delete_item, move_item
from core.models import FileItem
from database.repository import add_ignored, load_config, log_action
from utils.formatters import format_bytes

_IMG_EXTS  = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff', '.ico'}
_TEXT_EXTS = {'.txt', '.py', '.js', '.ts', '.html', '.css', '.json', '.xml',
              '.yaml', '.yml', '.md', '.csv', '.log', '.ini', '.toml', '.sh', '.bat'}
_PDF_EXT   = '.pdf'

_WIDTH          = 460
_PREVIEW_HEIGHT = 108
_MAX_FILES      = 5


class NotificationPreview:
    """
    Toast de notificacion interactivo con:
    - Lista de archivos clickeables
    - Vista previa del archivo seleccionado (imagen, PDF, texto, metadata)
    - Acciones directas: Eliminar, Mover a destino, Ignorar
    - Boton de cierre estetico (x) con hover
    - Fade-in al aparecer
    """

    def __init__(
        self,
        parent: ctk.CTk,
        items: List[FileItem],
        grace_days: int,
        on_review: Callable[[], None],
        on_dismiss: Callable[[], None],
        on_files_changed: Callable[[], None] = lambda: None,
    ) -> None:
        self._parent           = parent
        self._items            = list(items)
        self._grace_days       = grace_days
        self._on_review        = on_review
        self._on_dismiss       = on_dismiss
        self._on_files_changed = on_files_changed

        self._selected: Optional[FileItem] = None
        self._file_rows: dict[str, ctk.CTkFrame] = {}
        self._preview_ref = None
        self._ai_dest_map: dict[str, str] = {}   # label -> ruta (predicciones IA)

        self._win = ctk.CTkToplevel(parent)
        self._win.title('')
        self._win.resizable(False, False)
        self._win.overrideredirect(True)
        self._win.attributes('-topmost', True)
        self._win.attributes('-alpha', 0.0)

        self._build()

        self._win.update_idletasks()
        h = self._win.winfo_reqheight()
        sw = parent.winfo_screenwidth()
        sh = parent.winfo_screenheight()
        self._win.geometry(f'{_WIDTH}x{h}+{sw - _WIDTH - 24}+{sh - h - 60}')

        self._fade_in()

    # ------------------------------------------------------------------
    # Construccion de UI
    # ------------------------------------------------------------------

    def _build(self) -> None:
        outer = ctk.CTkFrame(self._win, corner_radius=0,
                             border_width=1, border_color=BORDER, fg_color=BG)
        outer.pack(fill='both', expand=True)

        self._build_header(outer)
        self._build_summary(outer)
        ctk.CTkFrame(outer, height=1, fg_color=BORDER).pack(fill='x')
        self._build_file_list(outer)
        ctk.CTkFrame(outer, height=1, fg_color=BORDER).pack(fill='x')
        self._build_preview_area(outer)
        ctk.CTkFrame(outer, height=1, fg_color=BORDER).pack(fill='x')
        self._build_action_bar(outer)

    def _build_header(self, parent: ctk.CTkFrame) -> None:
        header = ctk.CTkFrame(parent, corner_radius=0, fg_color=ACCENT)
        header.pack(fill='x')

        ctk.CTkLabel(
            header,
            text='  Archivos listos para limpiar',
            font=ctk.CTkFont(family='Segoe UI', size=12, weight='bold'),
            text_color=ACCENT_TEXT,
            anchor='w',
        ).pack(side='left', padx=6, pady=7)

        # Boton cerrar estetico
        ctk.CTkButton(
            header,
            text='✕',
            width=32, height=32,
            corner_radius=0,
            fg_color='transparent',
            hover_color=ACCENT_HOVER,
            text_color=ACCENT_TEXT,
            font=ctk.CTkFont(family='Segoe UI', size=14, weight='bold'),
            command=self._dismiss,
        ).pack(side='right', padx=2, pady=2)

        ctk.CTkButton(
            header,
            text='Ver todo →',
            width=80, height=24,
            corner_radius=2,
            fg_color=PANEL,
            hover_color=BORDER,
            text_color=TEXT,
            font=ctk.CTkFont(family='Segoe UI', size=10),
            command=self._review,
        ).pack(side='right', padx=(0, 4), pady=4)

    def _build_summary(self, parent: ctk.CTkFrame) -> None:
        total = format_bytes(sum(i.size_bytes for i in self._items))
        self._summary_label = ctk.CTkLabel(
            parent,
            text=f'  {len(self._items)} elementos  •  {total} liberable  •  >{self._grace_days} dias sin usar',
            font=ctk.CTkFont(family='Segoe UI', size=10),
            text_color=MUTED,
            anchor='w',
        )
        self._summary_label.pack(fill='x', padx=4, pady=(4, 4))

    def _build_file_list(self, parent: ctk.CTkFrame) -> None:
        container = ctk.CTkFrame(parent, fg_color='transparent')
        container.pack(fill='x', padx=6, pady=4)

        for item in self._items[:_MAX_FILES]:
            row = self._build_file_row(container, item)
            self._file_rows[item.full_path] = row

        extra = len(self._items) - _MAX_FILES
        if extra > 0:
            ctk.CTkLabel(
                container,
                text=f'  … y {extra} elemento(s) mas',
                font=ctk.CTkFont(family='Segoe UI', size=10, slant='italic'),
                text_color=MUTED,
                anchor='w',
            ).pack(fill='x', padx=4, pady=(2, 0))

    def _build_file_row(self, parent: ctk.CTkFrame, item: FileItem) -> ctk.CTkFrame:
        row = ctk.CTkFrame(parent, fg_color=ELEVATED, corner_radius=2)
        row.pack(fill='x', pady=2)
        row.columnconfigure(1, weight=1)

        icon = item.category.split()[0] if item.category else '📄'
        age  = _time_ago(item.timestamp)

        lbl_icon = ctk.CTkLabel(row, text=icon, font=ctk.CTkFont(size=14), width=26)
        lbl_icon.grid(row=0, column=0, rowspan=2, padx=(6, 4), sticky='ns', pady=3)

        name_disp = item.name if len(item.name) <= 36 else item.name[:33] + '…'
        lbl_name = ctk.CTkLabel(row, text=name_disp,
                                font=ctk.CTkFont(family='Segoe UI', size=11),
                                text_color=TEXT, anchor='w')
        lbl_name.grid(row=0, column=1, sticky='ew', padx=(0, 6))

        lbl_meta = ctk.CTkLabel(row, text=f'{age}  •  {item.size_formatted}',
                                font=ctk.CTkFont(family='Segoe UI', size=9),
                                text_color=MUTED, anchor='w')
        lbl_meta.grid(row=1, column=1, sticky='ew', padx=(0, 6), pady=(0, 3))

        # Solo click — sin hover
        for w in (row, lbl_icon, lbl_name, lbl_meta):
            w.bind('<Button-1>', lambda _e, i=item: self._select(i))
            w.configure(cursor='hand2')

        return row

    def _build_preview_area(self, parent: ctk.CTkFrame) -> None:
        container = ctk.CTkFrame(parent, fg_color=PANEL, height=_PREVIEW_HEIGHT)
        container.pack(fill='x')
        container.pack_propagate(False)

        # Widgets persistentes — se actualizan con configure() para evitar parpadeo.
        # Dos labels para el thumbnail: uno para imagenes CTkImage, otro para emoji/icono.
        # Se alternan con place/place_forget para evitar el error "image doesn't exist"
        # que ocurre al asignar image=None a un CTkLabel que ya tuvo una CTkImage.
        self._prev_thumb_img = ctk.CTkLabel(container, text='', width=88, height=88)
        self._prev_thumb_ico = ctk.CTkLabel(container, text='', width=88, height=88,
                                            font=ctk.CTkFont(size=30))
        # Inicialmente mostramos el icono (placeholder vacio)
        self._prev_thumb_ico.place(x=6, y=10)

        self._prev_info = ctk.CTkLabel(
            container,
            text='Selecciona un archivo\npara ver la vista previa',
            font=ctk.CTkFont(family='Segoe UI', size=10),
            text_color=MUTED,
            width=_WIDTH - 116, height=92,
            anchor='nw', justify='left',
            wraplength=_WIDTH - 120,
        )
        self._prev_info.place(x=100, y=8)

    def _build_action_bar(self, parent: ctk.CTkFrame) -> None:
        bar = ctk.CTkFrame(parent, fg_color='transparent')
        bar.pack(fill='x', padx=8, pady=(6, 8))

        self._btn_delete = ctk.CTkButton(
            bar, text='Eliminar',
            fg_color=ELEVATED, hover_color=DANGER, text_color=DANGER,
            width=80, height=28, corner_radius=2,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            state='disabled',
            command=self._action_delete,
        )
        self._btn_delete.pack(side='left', padx=(0, 4))

        self._common_opts_base = ['Mover a…'] + list(COMMON_PATHS_KEYS.keys()) + ['Otra carpeta…']
        self._move_var = ctk.StringVar(value=self._common_opts_base[0])
        self._btn_move = ctk.CTkOptionMenu(
            bar,
            values=self._common_opts_base,
            variable=self._move_var,
            command=self._action_move,
            width=138, height=28,
            fg_color=ELEVATED,
            button_color=ACCENT,
            button_hover_color=ACCENT_HOVER,
            text_color=TEXT,
            state='disabled',
        )
        self._btn_move.pack(side='left', padx=4)

        self._btn_ignore = ctk.CTkButton(
            bar, text='Ignorar',
            fg_color=ELEVATED, hover_color=SELECTION, text_color=TEXT,
            width=68, height=28, corner_radius=2,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            state='disabled',
            command=self._action_ignore,
        )
        self._btn_ignore.pack(side='left', padx=4)

        ctk.CTkButton(
            bar, text='Posponer',
            fg_color=ELEVATED, hover_color=SELECTION, text_color=TEXT,
            height=28, corner_radius=2,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            command=self._dismiss,
        ).pack(side='right')

    # ------------------------------------------------------------------
    # Seleccion y preview
    # ------------------------------------------------------------------

    def _refresh_move_combo(self, item: FileItem) -> None:
        """Prepone las predicciones IA al combo de mover."""
        predictions = _ai_predict(item.name, n=5)
        self._ai_dest_map = {}
        ai_labels: list[str] = []
        for dest in predictions:
            label = f'[IA] {os.path.basename(dest)}'
            base_label, idx = label, 1
            while label in self._ai_dest_map:
                label = f'{base_label} ({idx})'
                idx += 1
            self._ai_dest_map[label] = dest
            ai_labels.append(label)

        opts = ['Mover a…'] + ai_labels + list(COMMON_PATHS_KEYS.keys()) + ['Otra carpeta…']
        self._btn_move.configure(values=opts)
        self._move_var.set('Mover a…')

    def _select(self, item: FileItem) -> None:
        if self._selected:
            prev = self._file_rows.get(self._selected.full_path)
            if prev:
                prev.configure(fg_color=ELEVATED)

        self._selected = item
        row = self._file_rows.get(item.full_path)
        if row:
            row.configure(fg_color=SELECTION)

        self._show_preview(item)
        self._set_actions(True)
        self._refresh_move_combo(item)

    def _show_preview(self, item: FileItem) -> None:
        """
        Actualiza el preview con configure() sobre widgets persistentes.
        No destruye ni crea nada — elimina el parpadeo completamente.
        """
        self._preview_ref = None
        _, ext = os.path.splitext(item.name)
        ext = ext.lower()

        thumb_img  = None
        thumb_icon = ''
        info_text  = ''
        info_color = TEXT
        info_font  = ctk.CTkFont(family='Segoe UI', size=10)

        if ext in _IMG_EXTS:
            try:
                from PIL import Image as _PIL
                img = _PIL.open(item.full_path)
                orig_w, orig_h = img.size
                img.thumbnail((86, 86), _PIL.LANCZOS)
                thumb_img = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
                self._preview_ref = thumb_img
                info_text = f'{item.name}\n{orig_w} × {orig_h} px\n{item.size_formatted}'
            except Exception:
                thumb_icon = '🖼'
                info_text  = f'{item.name}\n{item.size_formatted}'

        elif ext == _PDF_EXT:
            try:
                import fitz
                from PIL import Image as _PIL
                doc   = fitz.open(item.full_path)
                pages = len(doc)
                pix   = doc[0].get_pixmap(matrix=fitz.Matrix(0.6, 0.6), alpha=False)
                img   = _PIL.frombytes('RGB', [pix.width, pix.height], pix.samples)
                doc.close()
                img.thumbnail((86, 86), _PIL.LANCZOS)
                thumb_img = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
                self._preview_ref = thumb_img
                info_text = f'{item.name}\n{pages} pagina(s)\n{item.size_formatted}'
            except Exception:
                thumb_icon = '📄'
                info_text  = f'{item.name}\n{item.size_formatted}'

        elif ext in _TEXT_EXTS:
            try:
                with open(item.full_path, 'r', encoding='utf-8', errors='replace') as f:
                    snippet = ''.join(f.readlines()[:4]).strip()
                thumb_icon = '📝'
                info_text  = f'{item.name}  ({item.size_formatted})\n{snippet[:200] or "(vacio)"}'
                info_font  = ctk.CTkFont(family='Consolas', size=9)
                info_color = MUTED
            except Exception:
                thumb_icon = '📝'
                info_text  = f'{item.name}\n{item.size_formatted}'

        else:
            thumb_icon = item.category.split()[0] if item.category else '📄'
            info_text  = f'{item.name}\n{item.category}\n{item.size_formatted}\n{item.date_str}'

        # Alternar entre label de imagen y label de icono (evita image=None en CTkLabel)
        if thumb_img:
            self._prev_thumb_ico.place_forget()
            self._prev_thumb_img.configure(image=thumb_img, text='')
            self._prev_thumb_img.place(x=6, y=10)
        else:
            self._prev_thumb_img.place_forget()
            self._prev_thumb_ico.configure(text=thumb_icon,
                                           font=ctk.CTkFont(size=30))
            self._prev_thumb_ico.place(x=6, y=10)

        self._prev_info.configure(text=info_text, text_color=info_color,
                                  font=info_font)

    def _set_actions(self, enabled: bool) -> None:
        state = 'normal' if enabled else 'disabled'
        self._btn_delete.configure(state=state)
        self._btn_move.configure(state=state)
        self._btn_ignore.configure(state=state)

    # ------------------------------------------------------------------
    # Acciones de archivo
    # ------------------------------------------------------------------

    def _action_delete(self) -> None:
        if not self._selected:
            return
        item = self._selected
        try:
            delete_item(item.full_path)
            log_action('ELIMINADO', item.name, item.full_path)
            self._remove(item)
            self._on_files_changed()
        except Exception as exc:
            messagebox.showerror('Error al eliminar', str(exc), parent=self._parent)

    def _action_move(self, choice: str) -> None:
        if not self._selected or choice == 'Mover a…':
            return

        self._move_var.set('Mover a…')

        if choice == 'Otra carpeta…':
            dest = filedialog.askdirectory(title='Seleccione carpeta de destino',
                                           parent=self._parent)
            if not dest:
                return
        elif choice in self._ai_dest_map:
            dest = self._ai_dest_map[choice]
        else:
            from config.constants import DEFAULT_COMMON_PATHS
            key  = COMMON_PATHS_KEYS.get(choice, '')
            dest = load_config(key, '') or DEFAULT_COMMON_PATHS.get(choice, '')
            if not dest or not os.path.isdir(dest):
                messagebox.showerror(
                    'Ruta no valida',
                    f'La ruta "{choice}" no esta configurada.\nVerifica la pestana Configuracion.',
                    parent=self._parent,
                )
                return

        item = self._selected
        if not messagebox.askokcancel(
            'Confirmar movimiento',
            f'Archivo:\n  {item.name}\n\nDestino:\n  {dest}',
            parent=self._parent,
        ):
            return

        try:
            new_path = move_item(item.full_path, dest)
            log_action('MOVIMIENTO', item.name, new_path)
            _ai_retrain()
            self._remove(item)
            self._on_files_changed()
        except Exception as exc:
            messagebox.showerror('Error al mover', str(exc), parent=self._parent)

    def _action_ignore(self) -> None:
        if not self._selected:
            return
        item = self._selected
        add_ignored(item.full_path)
        log_action('IGNORADO', item.name, item.full_path)
        self._remove(item)
        self._on_files_changed()

    def _remove(self, item: FileItem) -> None:
        row = self._file_rows.pop(item.full_path, None)
        if row:
            row.destroy()
        self._items = [i for i in self._items if i.full_path != item.full_path]
        self._selected = None
        self._set_actions(False)
        self._move_var.set('Mover a…')

        # Actualizar resumen
        total = format_bytes(sum(i.size_bytes for i in self._items))
        self._summary_label.configure(
            text=f'  {len(self._items)} elementos  •  {total} liberable  •  >{self._grace_days} dias sin usar'
        )

        # Restaurar placeholder del preview
        self._prev_thumb_img.place_forget()
        self._prev_thumb_ico.configure(text='')
        self._prev_thumb_ico.place(x=6, y=10)
        self._prev_info.configure(
            text='Selecciona un archivo\npara ver la vista previa',
            text_color=MUTED,
            font=ctk.CTkFont(family='Segoe UI', size=10),
        )

        if not self._items:
            self._win.after(200, lambda: (self._win.destroy(), self._on_dismiss()))

    # ------------------------------------------------------------------
    # Animacion
    # ------------------------------------------------------------------

    def _fade_in(self, alpha: float = 0.0) -> None:
        try:
            if alpha >= 1.0:
                self._win.attributes('-alpha', 1.0)
                return
            self._win.attributes('-alpha', alpha)
            self._win.after(18, self._fade_in, round(alpha + 0.08, 2))
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Acciones de ventana
    # ------------------------------------------------------------------

    def _review(self) -> None:
        self._win.destroy()
        self._parent.lift()
        self._parent.focus_force()
        self._on_review()

    def _dismiss(self) -> None:
        self._win.destroy()
        self._on_dismiss()


# ---------------------------------------------------------------------------
# Utilidad de tiempo
# ---------------------------------------------------------------------------

def _time_ago(timestamp: float) -> str:
    days = (datetime.now() - datetime.fromtimestamp(timestamp)).days
    if days < 1:   return 'hoy'
    if days == 1:  return 'ayer'
    if days < 30:  return f'{days} dias'
    if days < 365:
        m = days // 30
        return f'{m} mes{"es" if m > 1 else ""}'
    y = days // 365
    return f'{y} ano{"s" if y > 1 else ""}'
