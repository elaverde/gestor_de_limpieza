"""
Dialogo post-movimiento: muestra preview + permite renombrar archivos movidos.
Soporta uno o varios archivos.
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk
from typing import List, Tuple

import customtkinter as ctk

from config.palette import (ACCENT, BORDER, DANGER, ELEVATED, MUTED,
                             PANEL, SUCCESS, TEXT)
from core.models import FileItem
from utils.formatters import format_bytes


def _unique_path(path: str, exclude: str = '') -> str:
    """
    Si `path` ya existe (y no es `exclude`), agrega _2, _3… hasta encontrar
    un nombre libre. Devuelve el path definitivo.
    """
    if not os.path.exists(path) or os.path.normcase(path) == os.path.normcase(exclude):
        return path
    base, ext = os.path.splitext(path)
    i = 2
    while True:
        candidate = f'{base}_{i}{ext}'
        if not os.path.exists(candidate):
            return candidate
        i += 1


class MoveResultDialog(ctk.CTkToplevel):
    """
    Modal que aparece tras mover archivos.
    - Lista de archivos movidos con campo editable de nombre
    - Preview del archivo seleccionado en la lista
    - Boton 'Renombrar' aplica los cambios de nombre
    """

    def __init__(self, parent: tk.Widget, moved: List[Tuple[str, str]],
                 dest_folder: str = '',
                 on_rename=None) -> None:
        """
        moved: lista de (ruta_nueva, nombre_original)
        dest_folder: nombre de la carpeta destino (pista de contexto para la IA)
        on_rename: callback opcional (old_path, new_path) llamado tras cada renombrado
        """
        super().__init__(parent)
        self._moved        = moved
        self._dest_folder  = dest_folder
        self._on_rename    = on_rename
        self._entries      : List[ctk.StringVar] = []
        self._selected_idx = 0
        self._ai_suggestion = ''
        self._ai_thread    = None   # hilo de sugerencia en curso

        self.title('Renombrar' if dest_folder == '' and on_rename else 'Archivos movidos')
        self.resizable(True, True)
        self.grab_set()
        self.lift()
        self.focus_force()

        w, h = 900, 580
        self.geometry(f'{w}x{h}')
        self.minsize(640, 400)

        self._build()
        self._select(0)

        self.update_idletasks()
        px = parent.winfo_rootx() + (parent.winfo_width()  - w) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f'+{max(0,px)}+{max(0,py)}')

    # ------------------------------------------------------------------
    # Construccion
    # ------------------------------------------------------------------

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # Header
        hdr = ctk.CTkFrame(self, corner_radius=0, fg_color=PANEL, height=36)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        ctk.CTkLabel(
            hdr,
            text=f'  {len(self._moved)} archivo(s) movido(s) — puedes renombrarlos antes de cerrar',
            font=ctk.CTkFont(family='Segoe UI', size=11),
            text_color=MUTED, anchor='w',
        ).pack(fill='x', padx=8, pady=8)

        # Cuerpo
        body = ctk.CTkFrame(self, corner_radius=0, fg_color='transparent')
        body.pack(fill='both', expand=True)

        body.columnconfigure(0, weight=0, minsize=180)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        if len(self._moved) > 1:
            self._build_list(body)
        else:
            self._build_info_panel(body)
        self._build_preview_area(body, col=1)

        # Footer con campo de nombre y botones
        self._build_footer()
        self._build_ctx_menu()

    def _build_list(self, parent) -> None:
        frame = ctk.CTkFrame(parent, corner_radius=0, fg_color=ELEVATED)
        frame.grid(row=0, column=0, sticky='nsew')
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            frame, text='  Archivos movidos', anchor='w',
            font=ctk.CTkFont(family='Segoe UI', size=10, weight='bold'),
            text_color=MUTED,
        ).pack(fill='x', pady=(6, 2), padx=6)

        self._listbox = tk.Listbox(
            frame,
            bg=ELEVATED, fg=TEXT, selectbackground=ACCENT,
            selectforeground='#1C1F26',
            relief='flat', bd=0, highlightthickness=0,
            activestyle='none',
            font=('Segoe UI', 10),
        )
        self._listbox.pack(fill='both', expand=True, padx=4, pady=(0, 4))

        for new_path, _ in self._moved:
            self._listbox.insert('end', os.path.basename(new_path))

        self._listbox.bind('<<ListboxSelect>>', self._on_list_select)
        self._listbox.bind('<Button-3>', self._on_list_rightclick)

    def _build_info_panel(self, parent) -> None:
        """Panel izquierdo para un solo archivo: nombre, tamaño, tipo."""
        frame = ctk.CTkFrame(parent, corner_radius=0, fg_color=ELEVATED)
        frame.grid(row=0, column=0, sticky='nsew')

        ctk.CTkLabel(
            frame, text='  Archivo', anchor='w',
            font=ctk.CTkFont(family='Segoe UI', size=10, weight='bold'),
            text_color=MUTED,
        ).pack(fill='x', pady=(8, 4), padx=6)

        new_path, orig_name = self._moved[0]
        basename = os.path.basename(new_path)
        _, ext   = os.path.splitext(basename)

        # Nombre
        ctk.CTkLabel(
            frame, text=basename, anchor='w', wraplength=210,
            font=ctk.CTkFont(family='Segoe UI', size=10),
            text_color=TEXT,
        ).pack(fill='x', padx=10, pady=(0, 2))

        # Extension / tipo
        ctk.CTkLabel(
            frame, text=ext.upper().lstrip('.') or '—', anchor='w',
            font=ctk.CTkFont(family='Segoe UI', size=9),
            text_color=MUTED,
        ).pack(fill='x', padx=10, pady=(0, 2))

        # Tamaño
        try:
            size_text = format_bytes(os.path.getsize(new_path))
        except Exception:
            size_text = '—'
        ctk.CTkLabel(
            frame, text=size_text, anchor='w',
            font=ctk.CTkFont(family='Segoe UI', size=9),
            text_color=MUTED,
        ).pack(fill='x', padx=10)

        # Nombre original si difiere
        if orig_name and orig_name != basename:
            ctk.CTkLabel(
                frame, text='Original:', anchor='w',
                font=ctk.CTkFont(family='Segoe UI', size=9),
                text_color=MUTED,
            ).pack(fill='x', padx=10, pady=(10, 0))
            ctk.CTkLabel(
                frame, text=orig_name, anchor='w', wraplength=210,
                font=ctk.CTkFont(family='Segoe UI', size=9),
                text_color=MUTED,
            ).pack(fill='x', padx=10)

    def _build_preview_area(self, parent, col: int) -> None:
        from ui.preview_panel import PreviewPanel
        outer = ctk.CTkFrame(parent, corner_radius=0, fg_color=PANEL)
        outer.grid(row=0, column=col, sticky='nsew')
        self._preview = PreviewPanel(outer)
        self._preview_outer = outer
        outer.bind('<Configure>', self._on_preview_resize)
        self._resize_job = None

    def _on_preview_resize(self, _event=None) -> None:
        if self._resize_job:
            self._preview_outer.after_cancel(self._resize_job)
        self._resize_job = self._preview_outer.after(150, self._preview.on_resize)

    def _build_ctx_menu(self) -> None:
        self._ctx_menu = tk.Menu(self, tearoff=0,
                                  bg=ELEVATED, fg=TEXT,
                                  activebackground=ACCENT,
                                  activeforeground='#1C1F26',
                                  relief='flat', bd=0)
        self._ctx_menu.add_command(label='Renombrar', command=self._rename_current)
        self._ctx_menu.add_separator()
        self._ctx_menu.add_command(label='Eliminar archivo',
                                    command=self._delete_current)
        # Bindear al area de preview (unico archivo) y al dialogo en general
        self._preview_outer.bind('<Button-3>', self._on_list_rightclick)
        self.bind('<Button-3>', self._on_list_rightclick)

    def _build_footer(self) -> None:
        footer = ctk.CTkFrame(self, corner_radius=0, fg_color=PANEL, height=52)
        footer.pack(fill='x', side='bottom')
        footer.pack_propagate(False)


        self._ia_label = ctk.CTkLabel(
            footer, text='…', width=60,
            font=ctk.CTkFont(family='Segoe UI', size=9),
            text_color=MUTED, anchor='w',
        )
        self._ia_label.pack(side='left', padx=(10, 0), pady=12)

        # Boton unico que cambia entre "← usar" y "↓ Instalar"
        self._ai_btn = ctk.CTkButton(
            footer, text='← usar', width=90, height=22, corner_radius=2,
            fg_color=ELEVATED, hover_color=BORDER, text_color=ACCENT,
            font=ctk.CTkFont(family='Segoe UI', size=9),
            command=self._apply_ai_suggestion,
        )
        self._ai_btn.pack(side='left', padx=(2, 8), pady=14)

        self._name_var = ctk.StringVar()
        self._name_entry = ctk.CTkEntry(
            footer,
            textvariable=self._name_var,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            height=28,
        )
        self._name_entry.pack(side='left', fill='x', expand=True, padx=(0, 8), pady=12)
        self._name_entry.bind('<Return>', lambda _: self._rename_current())

        ctk.CTkButton(
            footer, text='Renombrar', width=96, height=28, corner_radius=2,
            fg_color=ELEVATED, hover_color=BORDER, text_color=ACCENT,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            command=self._rename_current,
        ).pack(side='left', padx=(0, 6), pady=12)

        ctk.CTkButton(
            footer, text='Cerrar', width=80, height=28, corner_radius=2,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            command=self.destroy,
        ).pack(side='left', padx=(0, 10), pady=12)

    # ------------------------------------------------------------------
    # Seleccion
    # ------------------------------------------------------------------

    def _select(self, idx: int) -> None:
        if idx < 0 or idx >= len(self._moved):
            return
        self._selected_idx = idx
        new_path, _ = self._moved[idx]

        # Actualizar campo de nombre
        self._name_var.set(os.path.basename(new_path))

        # Lanzar sugerencia en background
        self._ia_label.configure(text='…', text_color=MUTED)
        import threading
        self._ai_thread = threading.Thread(
            target=self._run_ai_suggest, args=(new_path,), daemon=True)
        self._ai_thread.start()

        # Preview
        if os.path.exists(new_path):
            stat = os.stat(new_path)
            item = FileItem(
                name=os.path.basename(new_path),
                full_path=new_path,
                date_str='',
                size_bytes=stat.st_size,
                size_formatted=format_bytes(stat.st_size),
                timestamp=stat.st_mtime,
                category='',
            )
            self._preview.show(item)
        else:
            self._preview.clear()

        # Sincronizar listbox
        if hasattr(self, '_listbox'):
            self._listbox.selection_clear(0, 'end')
            self._listbox.selection_set(idx)
            self._listbox.see(idx)

    def _run_ai_suggest(self, path: str) -> None:
        """Corre en hilo de fondo; actualiza la etiqueta de sugerencia cuando termina."""
        try:
            from ai.renamer import suggest_name
            suggestion = suggest_name(path, dest_folder=self._dest_folder)
        except Exception:
            suggestion = ''
        self._ai_suggestion = suggestion
        self.after(0, lambda: (
            self._ia_label.configure(
                text=suggestion if suggestion else '—',
                text_color=ACCENT if suggestion else MUTED,
            ),
            self._ai_btn.configure(text='← usar', command=self._apply_ai_suggestion),
        ))

    def _start_download(self) -> None:
        self._ai_btn.configure(state='disabled', text='Descargando…')
        import threading
        threading.Thread(target=self._do_download, daemon=True).start()

    def _do_download(self) -> None:
        from ai.llm_renamer import download_model, MODEL_SIZE_APPROX

        def _progress(done: int, total: int) -> None:
            pct = int(done * 100 / (total or MODEL_SIZE_APPROX))
            mb  = done // 1_048_576
            self.after(0, lambda: self._ia_label.configure(
                text=f'[IA] descargando {pct}% ({mb} MB)…',
                text_color=MUTED,
            ))

        ok = download_model(progress_cb=_progress)
        if ok:
            self.after(0, lambda: (
                self._ai_btn.configure(state='normal', text='← usar',
                                       command=self._apply_ai_suggestion),
                self._ia_label.configure(text='[IA] pensando…', text_color=MUTED),
            ))
            current_path = self._moved[self._selected_idx][0]
            import threading
            threading.Thread(
                target=self._run_ai_suggest, args=(current_path,), daemon=True
            ).start()
        else:
            self.after(0, lambda: (
                self._ai_btn.configure(state='normal', text='↓ Reintentar',
                                       command=self._start_download),
                self._ia_label.configure(text='[IA] error descarga', text_color=MUTED),
            ))

    def _apply_ai_suggestion(self) -> None:
        if getattr(self, '_ai_suggestion', ''):
            self._name_var.set(self._ai_suggestion)
            self._name_entry.focus_set()
            self._name_entry.select_range(0, 'end')

    def _on_list_select(self, _event=None) -> None:
        sel = self._listbox.curselection()
        if sel:
            self._select(sel[0])

    def _on_list_rightclick(self, event) -> None:
        if hasattr(self, '_listbox'):
            idx = self._listbox.nearest(event.y)
            if idx >= 0:
                self._listbox.selection_clear(0, 'end')
                self._listbox.selection_set(idx)
                self._select(idx)
        self._ctx_menu.tk_popup(event.x_root, event.y_root)

    def _delete_current(self) -> None:
        idx = self._selected_idx
        path, _ = self._moved[idx]
        try:
            self._preview.release()
            import send2trash
            send2trash.send2trash(path)
        except Exception:
            try:
                os.remove(path)
            except Exception:
                self._ia_label.configure(text='Error al eliminar', text_color=DANGER)
                return

        self._moved.pop(idx)
        self._listbox.delete(idx)

        if not self._moved:
            self.destroy()
            return

        next_idx = min(idx, len(self._moved) - 1)
        self._select(next_idx)

    # ------------------------------------------------------------------
    # Renombrar
    # ------------------------------------------------------------------

    def _rename_current(self) -> None:
        new_name = self._name_var.get().strip()
        if not new_name:
            self._ia_label.configure(text='Escribe un nombre', text_color=DANGER)
            return

        old_path, orig = self._moved[self._selected_idx]
        old_name = os.path.basename(old_path)
        if new_name == old_name:
            self._ia_label.configure(text='El nombre no cambió', text_color=MUTED)
            return

        # Limpiar caracteres invalidos silenciosamente
        forbidden = r'\/:*?"<>|'
        for c in forbidden:
            new_name = new_name.replace(c, '')
        if not new_name:
            self._ia_label.configure(text='Nombre contiene caracteres no válidos', text_color=DANGER)
            return

        dest_dir = os.path.dirname(old_path)
        new_path = _unique_path(os.path.join(dest_dir, new_name), exclude=old_path)

        try:
            # Esperar solo la fase de lectura de archivo (fitz/OCR);
            # la inferencia LLM no necesita el archivo abierto.
            if self._ai_thread and self._ai_thread.is_alive():
                self._ai_thread.join(timeout=2)
            self._preview.clear()
            import gc; gc.collect()
            os.replace(old_path, new_path)
            self._moved[self._selected_idx] = (new_path, orig)
            if self._on_rename:
                self._on_rename(old_path, new_path)
            if hasattr(self, '_listbox'):
                self._listbox.delete(self._selected_idx)
                self._listbox.insert(self._selected_idx, new_name)
                self._listbox.selection_set(self._selected_idx)

            next_idx = self._selected_idx + 1
            is_last  = next_idx >= len(self._moved)

            if is_last:
                # Ultimo (o unico) archivo: cerrar tras mostrar el exito brevemente
                self._ia_label.configure(
                    text=f'✓ "{old_name}" → "{new_name}"',
                    text_color=SUCCESS,
                )
                self.after(600, self.destroy)
            else:
                # Hay mas archivos: mostrar mensaje y avanzar
                self._ia_label.configure(
                    text=f'✓ "{old_name}" → "{new_name}"',
                    text_color=SUCCESS,
                )
                self._select(next_idx)
        except Exception as _exc:
            self._ia_label.configure(text=f'Error: {_exc}', text_color=DANGER)
            self._name_entry.configure(border_color=DANGER)
            self.after(3000, lambda: self._name_entry.configure(border_color=BORDER))
