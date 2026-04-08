from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict, List, Optional

import customtkinter as ctk

from config.constants import COMMON_PATHS_KEYS
from config.palette import (ACCENT_TEXT, BG, BORDER, DANGER, DANGER_HOVER,
                             DISABLED, ELEVATED, MUTED, PANEL, ROW_EVEN_LIGHT,
                             ROW_ODD_LIGHT, SUCCESS, TEXT)
from core.file_manager import delete_item, move_item, open_in_explorer
from core.models import FileItem
from database.repository import add_ignored, load_config, log_action
from ui.preview_panel import PreviewPanel
from utils.formatters import format_bytes, size_str_to_bytes

# AI — importacion diferida para no retrasar el arranque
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

# Proporcion inicial del panel de preview respecto al ancho total (0.0 - 1.0)
_PREVIEW_RATIO = 0.38


class ExecutionTab:
    """
    Pestana principal rediseniada:
    - Listado directo de archivos antiguos (sin modal)
    - Panel de preview lateral (imagenes, PDF, texto, metadatos)
    - Acciones inline: eliminar, mover, ignorar
    - Sin necesidad de hacer clic extra para llegar a la lista
    """

    _COLUMNS     = ('Category', 'Name', 'Ext', 'Date', 'Size', 'Age')
    _COL_LABELS  = {
        'Category': 'Tipo',
        'Name':     'Nombre',
        'Ext':      'Ext',
        'Date':     'Modificado',
        'Size':     'Peso',
        'Age':      'Antiguedad',
    }

    def __init__(
        self,
        master: ctk.CTkFrame,
        run_check_cb: Callable[[], None],
        on_files_changed_cb: Callable[[], None] = lambda: None,
    ) -> None:
        self._run_check        = run_check_cb
        self._on_files_changed = on_files_changed_cb
        self._items_map: Dict[str, FileItem] = {}
        self._sort_state: Dict[str, bool]    = {}
        self._current_preview_item: Optional[FileItem] = None
        self._resize_job                     = None   # debounce de <Configure>
        self._preview_job                    = None   # debounce de preview async
        self._ai_dest_map: Dict[str, str]    = {}     # label -> ruta completa (predicciones IA)
        self._last_selected: List[str]       = []     # paths guardados al seleccionar en el tree
        self._nav_stack: List[str]           = []     # historial de navegacion de carpetas
        self._nav_root_items: List[FileItem] = []     # copia del escaneo raiz para restaurar

        self._build(master)

    # ------------------------------------------------------------------
    # Construccion de UI
    # ------------------------------------------------------------------

    def _build(self, master: ctk.CTkFrame) -> None:
        master.columnconfigure(0, weight=1)
        master.rowconfigure(1, weight=1)

        self._build_toolbar(master)
        self._build_main_area(master)
        self._build_action_bar(master)

    # --- Toolbar ---

    def _build_toolbar(self, master: ctk.CTkFrame) -> None:
        bar = ctk.CTkFrame(master, corner_radius=0,
                           fg_color=PANEL, height=42)
        bar.pack(fill='x')
        bar.pack_propagate(False)

        ctk.CTkButton(
            bar,
            text='Escanear',
            font=ctk.CTkFont(family='Segoe UI', size=12, weight='bold'),
            width=100, height=28, corner_radius=2,
            command=self._run_check,
        ).pack(side='left', padx=10, pady=7)

        self._progress = ctk.CTkProgressBar(bar, mode='indeterminate',
                                            height=4, width=120, corner_radius=0)
        self._progress.pack(side='left', padx=(0, 10), pady=18)
        self._progress.pack_forget()

        self._status_label = ctk.CTkLabel(
            bar,
            text='Listo para escanear',
            font=ctk.CTkFont(family='Segoe UI', size=11),
            text_color=MUTED,
        )
        self._status_label.pack(side='left', padx=4)

        self._size_label = ctk.CTkLabel(
            bar,
            text='',
            font=ctk.CTkFont(family='Segoe UI', size=11, weight='bold'),
            text_color=SUCCESS,
        )
        self._size_label.pack(side='right', padx=16)

        self._sel_label = ctk.CTkLabel(
            bar,
            text='',
            font=ctk.CTkFont(family='Segoe UI', size=11),
            text_color=TEXT,
        )
        self._sel_label.pack(side='right', padx=8)

    # --- Area principal: lista + preview ---

    def _build_main_area(self, master: ctk.CTkFrame) -> None:
        paned = tk.PanedWindow(
            master,
            orient='horizontal',
            bg=PANEL,
            sashwidth=5,
            sashrelief='flat',
            sashpad=0,
            bd=0,
        )
        paned.pack(fill='both', expand=True)
        self._paned = paned

        # Panel izquierdo: lista
        list_frame = ctk.CTkFrame(paned, corner_radius=0)

        # Barra de navegacion (visible solo al navegar carpetas)
        self._nav_bar = ctk.CTkFrame(list_frame, corner_radius=0, fg_color=ELEVATED, height=26)
        self._nav_back_btn = ctk.CTkButton(
            self._nav_bar, text='← Atrás', width=72, height=20, corner_radius=2,
            fg_color=PANEL, hover_color=BORDER, text_color=TEXT,
            font=ctk.CTkFont(family='Segoe UI', size=10),
            command=self._browse_back,
        )
        self._nav_back_btn.pack(side='left', padx=(4, 8), pady=3)
        self._nav_path_lbl = ctk.CTkLabel(
            self._nav_bar, text='', anchor='w',
            font=ctk.CTkFont(family='Segoe UI', size=10),
            text_color=MUTED,
        )
        self._nav_path_lbl.pack(side='left', fill='x', expand=True, pady=3)
        # Oculta al inicio; se muestra al entrar en una carpeta
        self._nav_bar.pack_forget()

        self._tree = ttk.Treeview(
            list_frame,
            columns=self._COLUMNS,
            show='headings',
            selectmode='extended',
            style='App.Treeview',
        )
        self._configure_tree_columns()

        sv = ctk.CTkScrollbar(list_frame, orientation='vertical', command=self._tree.yview)
        self._tree.configure(yscrollcommand=sv.set)

        sv.pack(side='right', fill='y')
        self._tree.pack(side='left', fill='both', expand=True)

        self._tree.bind('<<TreeviewSelect>>', self._on_selection)
        self._tree.bind('<Double-1>',         self._on_double_click)
        self._tree.bind('<Button-3>',         self._on_tree_rightclick)
        self._build_ctx_menu(list_frame)

        self._empty_label = ctk.CTkLabel(
            list_frame,
            text='Sin archivos antiguos — pulse Escanear',
            font=ctk.CTkFont(family='Segoe UI', size=13),
            text_color=MUTED,
        )

        # Panel derecho: preview
        preview_outer = ctk.CTkFrame(paned, corner_radius=0, fg_color=PANEL)
        self._preview_panel = preview_outer
        self._preview = PreviewPanel(preview_outer)

        # Re-renderizar contenido cuando el usuario arrastra el sash
        preview_outer.bind('<Configure>', self._on_preview_resize)

        paned.add(list_frame,    minsize=260, stretch='always')
        paned.add(preview_outer, minsize=160, stretch='always')

        # Posicion inicial del sash segun porcentaje (_PREVIEW_RATIO)
        paned.bind('<Map>', self._set_initial_sash)

    def _set_initial_sash(self, _event=None) -> None:
        """Coloca el sash en la posicion inicial segun _PREVIEW_RATIO."""
        total = self._paned.winfo_width()
        if total > 10:
            sash_x = int(total * (1 - _PREVIEW_RATIO))
            self._paned.sash_place(0, sash_x, 0)
        self._paned.unbind('<Map>')  # solo la primera vez

    def _on_preview_resize(self, _event=None) -> None:
        """Debounce: re-renderiza el preview 150ms despues del ultimo resize."""
        if self._resize_job:
            self._preview_panel.after_cancel(self._resize_job)
        self._resize_job = self._preview_panel.after(
            150, self._rerender_preview
        )

    def _rerender_preview(self) -> None:
        self._preview.on_resize()

    def _configure_tree_columns(self) -> None:
        for col in self._COLUMNS:
            anchor = 'e' if col == 'Size' else 'w'
            self._tree.heading(
                col,
                text=self._COL_LABELS[col],
                anchor=anchor,
                command=lambda c=col: self._sort_by(c),
            )

        self._tree.column('Category', width=110, anchor='w', stretch=False)
        self._tree.column('Name',     width=230, anchor='w')
        self._tree.column('Ext',      width=52,  anchor='center', stretch=False)
        self._tree.column('Date',     width=130, anchor='w', stretch=False)
        self._tree.column('Size',     width=85,  anchor='e', stretch=False)
        self._tree.column('Age',      width=100, anchor='w', stretch=False)

    def _show_empty_preview(self) -> None:
        self._current_preview_item = None
        self._preview.clear()

    def _show_preview(self, item: FileItem) -> None:
        self._current_preview_item = item
        self._preview.show(item)

    # --- Barra de acciones ---

    def _build_action_bar(self, master: ctk.CTkFrame) -> None:
        # Fila de ruta resuelta (debajo de los botones)
        dest_row = ctk.CTkFrame(master, corner_radius=0, fg_color=PANEL, height=18)
        dest_row.pack(fill='x', side='bottom')
        dest_row.pack_propagate(False)
        self._dest_label = ctk.CTkLabel(
            dest_row, text='',
            font=ctk.CTkFont(family='Segoe UI', size=10),
            text_color=MUTED, anchor='w',
        )
        self._dest_label.pack(fill='x', padx=8)

        bar = ctk.CTkFrame(master, corner_radius=0,
                           fg_color=PANEL, height=46)
        bar.pack(fill='x', side='bottom')
        bar.pack_propagate(False)

        # Botones de accion
        ctk.CTkButton(
            bar, text='Eliminar',
            fg_color=DANGER, hover_color=DANGER_HOVER, text_color=ACCENT_TEXT,
            width=90, height=28, corner_radius=2,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            command=self._action_delete,
        ).pack(side='left', padx=(10, 4), pady=9)

        # Menu rutas comunes + predicciones IA
        common_labels = ['Elegir carpeta...'] + list(COMMON_PATHS_KEYS.keys())
        self._move_var = ctk.StringVar(value=common_labels[0])
        self._move_var.trace_add('write', lambda *_: self._update_dest_label())
        self._move_menu = ctk.CTkOptionMenu(
            bar,
            values=common_labels,
            variable=self._move_var,
            command=self._action_move_common,
            width=160, height=28,
        )
        self._move_menu.pack(side='left', padx=4, pady=9)

        ctk.CTkButton(
            bar, text='Mover →',
            fg_color=ELEVATED, hover_color=BORDER,
            text_color=SUCCESS,
            width=72, height=28, corner_radius=2,
            font=ctk.CTkFont(family='Segoe UI', size=11, weight='bold'),
            command=lambda: self._action_move_common(self._move_var.get()),
        ).pack(side='left', padx=(0, 4), pady=9)

        ctk.CTkButton(
            bar, text='Ignorar',
            fg_color=ELEVATED, hover_color=BORDER,
            text_color=TEXT,
            width=76, height=28, corner_radius=2,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            command=self._action_ignore,
        ).pack(side='left', padx=4, pady=9)

        # Ctrl+A select all
        ctk.CTkButton(
            bar, text='Sel. todo',
            fg_color=ELEVATED, hover_color=BORDER,
            text_color=TEXT,
            width=76, height=28, corner_radius=2,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            command=lambda: self._tree.selection_set(self._tree.get_children()),
        ).pack(side='left', padx=(16, 4), pady=9)

        # Hint de teclado
        ctk.CTkLabel(
            bar,
            text='Del=eliminar  •  Ctrl+A=sel.todo  •  Doble clic=abrir',
            font=ctk.CTkFont(family='Segoe UI', size=10),
            text_color=(MUTED, MUTED),
        ).pack(side='right', padx=12)

        # Atajos de teclado (vinculados al Treeview cuando tiene foco)
        self._tree.bind('<Delete>',    lambda _: self._action_delete())
        self._tree.bind('<Control-a>', lambda _: self._tree.selection_set(
            self._tree.get_children()
        ))

    # ------------------------------------------------------------------
    # Poblado y ordenacion del arbol
    # ------------------------------------------------------------------

    def populate(self, items: List[FileItem]) -> None:
        """Carga la lista de archivos en el Treeview."""
        # Salir del modo navegacion al recibir un escaneo nuevo
        self._nav_stack.clear()
        self._nav_bar.pack_forget()
        self._nav_root_items = list(items)  # guardar para restaurar al volver

        self._items_map = {item.full_path: item for item in items}
        self._sort_state = {}

        for row in self._tree.get_children():
            self._tree.delete(row)

        theme = ctk.get_appearance_mode().lower()
        row_even = BG             if theme == 'dark' else ROW_EVEN_LIGHT
        row_odd  = ELEVATED       if theme == 'dark' else ROW_ODD_LIGHT
        self._tree.tag_configure('even', background=row_even)
        self._tree.tag_configure('odd',  background=row_odd)

        for i, item in enumerate(items):
            age = self._time_ago(item.timestamp)
            tag = 'even' if i % 2 == 0 else 'odd'
            _, ext = os.path.splitext(item.name)
            self._tree.insert(
                '', 'end',
                iid=item.full_path,
                values=(item.category, item.name, ext.lower() or '—', item.date_str,
                        item.size_formatted, age),
                tags=(tag,),
            )

        self._show_empty_preview()

        if not items:
            self._empty_label.place(relx=0.5, rely=0.5, anchor='center')
        else:
            self._empty_label.place_forget()

    def _sort_by(self, col: str) -> None:
        descending = self._sort_state.get(col, False)
        data = [(self._tree.set(c, col), c) for c in self._tree.get_children('')]

        key = (lambda x: size_str_to_bytes(x[0])) if col == 'Size' \
              else (lambda x: x[0].lower())

        data.sort(key=key, reverse=descending)
        for idx, (_, child) in enumerate(data):
            self._tree.move(child, '', idx)

        self._sort_state[col] = not descending
        arrow = ' ↓' if descending else ' ↑'
        for c in self._COLUMNS:
            self._tree.heading(c, text=self._COL_LABELS[c] + (arrow if c == col else ''))

    # ------------------------------------------------------------------
    # Eventos del Treeview
    # ------------------------------------------------------------------

    def _update_dest_label(self) -> None:
        """Muestra la ruta completa resuelta del destino seleccionado en el combo."""
        choice = self._move_var.get()
        if choice == 'Elegir carpeta...' or not choice:
            self._dest_label.configure(text='')
            return
        if choice in self._ai_dest_map:
            path = self._ai_dest_map[choice]
        else:
            key  = COMMON_PATHS_KEYS.get(choice, '')
            path = load_config(key, '') or ''
        self._dest_label.configure(text=f'→  {path}' if path else f'→  (ruta no configurada)')

    def _refresh_move_combo(self, item: FileItem) -> None:
        """Lanza prediccion IA en hilo de fondo y actualiza el combo al terminar."""
        import threading
        name = item.name
        def _worker():
            predictions = _ai_predict(name, n=5)
            dest_map: Dict[str, str] = {}
            ai_labels: List[str] = []
            for dest in predictions:
                label = f'[IA] {os.path.basename(dest)}'
                base_label, idx = label, 1
                while label in dest_map:
                    label = f'{base_label} ({idx})'
                    idx += 1
                dest_map[label] = dest
                ai_labels.append(label)
            # Actualizar UI en el hilo principal
            self._tree.after(0, lambda: self._apply_combo(dest_map, ai_labels))
        threading.Thread(target=_worker, daemon=True).start()

    def _apply_combo(self, dest_map: Dict[str, str], ai_labels: List[str]) -> None:
        self._ai_dest_map = dest_map
        all_opts = ['Elegir carpeta...'] + ai_labels + list(COMMON_PATHS_KEYS.keys())
        self._move_menu.configure(values=all_opts)
        self._move_var.set(ai_labels[0] if ai_labels else 'Elegir carpeta...')

    def _on_selection(self, _event=None) -> None:
        selected = self._tree.selection()
        if not selected:
            self._sel_label.configure(text='')
            self._show_empty_preview()
            return

        self._last_selected = list(selected)   # guardar antes de perder el foco

        total = sum(
            self._items_map[iid].size_bytes
            for iid in selected if iid in self._items_map
        )
        self._sel_label.configure(
            text=f'{len(selected)} seleccionado(s)  •  {format_bytes(total)}'
        )

        last_iid = selected[-1]
        if last_iid not in self._items_map:
            return
        item = self._items_map[last_iid]

        # Combo de destino: actualizar inmediatamente (es rapido)
        self._refresh_move_combo(item)

        # Preview con debounce: espera 150 ms desde el ultimo click antes de cargar
        if self._preview_job:
            self._tree.after_cancel(self._preview_job)
        self._preview_job = self._tree.after(
            150, lambda: self._show_preview(item)
        )

    def _on_double_click(self, _event=None) -> None:
        iid = self._tree.focus()
        if not iid or not os.path.exists(iid):
            return
        if os.path.isdir(iid):
            self._browse_into(iid)
        else:
            try:
                open_in_explorer(iid)
            except Exception as exc:
                messagebox.showerror('Error al abrir', str(exc))

    # ------------------------------------------------------------------
    # Navegacion de carpetas
    # ------------------------------------------------------------------

    def _browse_into(self, folder: str) -> None:
        """Entra en una carpeta y muestra todos sus contenidos."""
        self._nav_stack.append(folder)
        self._load_browse_contents(folder)

    def _browse_back(self) -> None:
        """Sube un nivel en la navegacion."""
        if not self._nav_stack:
            return
        self._nav_stack.pop()
        if self._nav_stack:
            self._load_browse_contents(self._nav_stack[-1])
        else:
            # Volver al listado raiz original
            self._nav_bar.pack_forget()
            self._show_empty_preview()
            self.populate(self._nav_root_items)

    def _load_browse_contents(self, folder: str) -> None:
        """Carga todos los archivos y carpetas de `folder` en el árbol."""
        from core.file_manager import get_file_category
        from utils.formatters import format_bytes

        # Limpiar arbol
        for iid in self._tree.get_children():
            self._tree.delete(iid)
        self._items_map.clear()
        self._show_empty_preview()

        # Mostrar barra de navegacion
        self._nav_path_lbl.configure(text=folder)
        self._nav_bar.pack(fill='x', before=self._tree)

        try:
            entries = sorted(os.scandir(folder), key=lambda e: (not e.is_dir(), e.name.lower()))
        except PermissionError:
            messagebox.showerror('Acceso denegado', f'No se puede leer:\n{folder}')
            return

        now = __import__('datetime').datetime.now()
        for i, entry in enumerate(entries):
            try:
                stats  = entry.stat()
                is_dir = entry.is_dir()
                size   = 0 if is_dir else stats.st_size
                import datetime as _dt
                mod    = _dt.datetime.fromtimestamp(stats.st_mtime)
                days   = (now - mod).days
                age    = f'{days}d' if days < 365 else f'{days // 365}a {days % 365}d'
            except OSError:
                continue

            icon, cat = get_file_category(entry.name, is_dir)
            item = FileItem(
                name=entry.name,
                full_path=entry.path,
                date_str=mod.strftime('%Y-%m-%d %H:%M'),
                size_bytes=size,
                size_formatted=format_bytes(size) if not is_dir else '—',
                timestamp=stats.st_mtime,
                category=f'{icon} {cat}',
            )
            self._items_map[entry.path] = item
            tag = 'even' if i % 2 == 0 else 'odd'
            _, ext = os.path.splitext(entry.name)
            self._tree.insert(
                '', 'end', iid=entry.path, tags=(tag,),
                values=(item.category, item.name, ext.lower() or '—', item.date_str, item.size_formatted, age),
            )

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------

    def _get_selected(self) -> list:
        sel = list(self._tree.selection()) or self._last_selected
        # Filtrar paths que aun existen en el arbol
        sel = [p for p in sel if p in self._items_map]
        if not sel:
            messagebox.showwarning('Advertencia', 'Seleccione al menos un elemento.')
        return sel

    def _action_delete(self) -> None:
        selected = self._get_selected()
        if not selected:
            return
        if not messagebox.askyesno(
            'Confirmar eliminacion',
            f'Eliminar {len(selected)} elemento(s) de forma permanente?\n'
            'Las carpetas se eliminan recursivamente.',
        ):
            return

        # Cerrar preview para liberar handles de archivo antes de eliminar
        self._show_empty_preview()

        ok, errors = 0, []
        for path in selected:
            try:
                delete_item(path)
                log_action('ELIMINADO', os.path.basename(path), path)
                self._tree.delete(path)
                self._items_map.pop(path, None)
                ok += 1
            except Exception as exc:
                errors.append(f'{os.path.basename(path)}: {exc}')

        self._after_action(ok, errors, 'eliminado(s)')

    def _action_move_custom(self) -> None:
        selected = self._get_selected()
        if not selected:
            return
        dest = filedialog.askdirectory(title='Seleccione la carpeta de destino')
        if not dest:
            return
        self._do_move(selected, dest, 'MOVIMIENTO')

    def _action_move_common(self, choice: str) -> None:
        if choice == 'Elegir carpeta...':
            self._action_move_custom()
            return

        # Ruta predicha por IA
        if choice in self._ai_dest_map:
            dest = self._ai_dest_map[choice]
        else:
            from config.constants import DEFAULT_COMMON_PATHS
            key  = COMMON_PATHS_KEYS.get(choice, '')
            dest = load_config(key, '') or DEFAULT_COMMON_PATHS.get(choice, '')

        if not dest or not os.path.isdir(dest):
            messagebox.showerror(
                'Ruta no valida',
                f'La ruta para "{choice}" no existe.\nConfigurela en la pestana Configuracion.',
            )
            self._move_var.set('Elegir carpeta...')
            return

        selected = self._get_selected()
        if selected:
            self._do_move(selected, dest, 'MOVIMIENTO')
        self._move_var.set('Elegir carpeta...')

    def _do_move(self, paths: list, dest: str, action: str) -> None:
        self._show_empty_preview()
        ok, errors = 0, []
        moved_results: list[tuple[str, str]] = []   # (new_path, original_name)
        for path in paths:
            try:
                new_path = move_item(path, dest)
                log_action(action, os.path.basename(path), new_path)
                self._tree.delete(path)
                self._items_map.pop(path, None)
                moved_results.append((new_path, os.path.basename(path)))
                ok += 1
            except Exception as exc:
                errors.append(f'{os.path.basename(path)}: {exc}')
        if ok:
            _ai_retrain()
            from ui.move_result_dialog import MoveResultDialog
            MoveResultDialog(self._tree.winfo_toplevel(), moved_results,
                             dest_folder=os.path.basename(dest))
        self._after_action(ok, errors, 'movido(s)')

    def _action_ignore(self) -> None:
        selected = self._get_selected()
        if not selected:
            return
        for path in selected:
            add_ignored(path)
            log_action('IGNORADO', os.path.basename(path), path)
            self._tree.delete(path)
            self._items_map.pop(path, None)
        messagebox.showinfo('Ignorados', f'{len(selected)} elemento(s) marcado(s) como ignorados.')
        self._show_empty_preview()
        self._on_files_changed()

    def _after_action(self, ok: int, errors: list, verb: str) -> None:
        if errors:
            messagebox.showwarning('Errores', '\n'.join(errors[:5]))
        self._show_empty_preview()
        self._on_files_changed()

    # ------------------------------------------------------------------
    # Menu contextual
    # ------------------------------------------------------------------

    def _build_ctx_menu(self, parent) -> None:
        from config.palette import ACCENT, ELEVATED, TEXT
        self._ctx_menu = tk.Menu(
            parent, tearoff=0,
            bg=ELEVATED, fg=TEXT,
            activebackground=ACCENT,
            activeforeground='#1C1F26',
            relief='flat', bd=0,
        )
        self._ctx_menu.add_command(label='Renombrar', command=self._ctx_rename)
        self._ctx_menu.add_separator()
        self._ctx_menu.add_command(label='Eliminar',  command=self._action_delete)

    def _on_tree_rightclick(self, event) -> None:
        iid = self._tree.identify_row(event.y)
        if not iid:
            return
        # Seleccionar la fila clickeada si no estaba seleccionada
        if iid not in self._tree.selection():
            self._tree.selection_set(iid)
        self._ctx_menu.tk_popup(event.x_root, event.y_root)

    def _ctx_rename(self) -> None:
        selected = [p for p in self._tree.selection() if p in self._items_map]
        if not selected:
            return

        # Liberar el preview principal antes de abrir el dialogo
        # (evita que fitz mantenga el handle y bloquee el rename en Windows)
        self._show_empty_preview()

        moved = [(p, os.path.basename(p)) for p in selected]

        from ui.move_result_dialog import MoveResultDialog
        MoveResultDialog(
            self._tree.winfo_toplevel(),
            moved,
            dest_folder='',
            on_rename=self._on_file_renamed,
        )

    def _on_file_renamed(self, old_path: str, new_path: str) -> None:
        """Actualiza el treeview cuando MoveResultDialog renombra un archivo."""
        if old_path not in self._items_map:
            return
        idx  = self._tree.index(old_path)
        tags = self._tree.item(old_path, 'tags')
        age  = self._tree.set(old_path, 'Age')
        item = self._items_map.pop(old_path)
        self._tree.delete(old_path)

        new_name = os.path.basename(new_path)
        new_item = item.__class__(
            name=new_name,
            full_path=new_path,
            date_str=item.date_str,
            size_bytes=item.size_bytes,
            size_formatted=item.size_formatted,
            timestamp=item.timestamp,
            category=item.category,
        )
        self._items_map[new_path] = new_item
        _, ext = os.path.splitext(new_name)
        self._tree.insert(
            '', idx, iid=new_path, tags=tags,
            values=(new_item.category, new_name,
                    ext.lower() or '—', new_item.date_str,
                    new_item.size_formatted, age),
        )
        log_action('RENOMBRADO', new_name, new_path)

        # Seleccionar, hacer scroll y mostrar preview tras cerrar el dialogo
        def _reselect():
            self._tree.selection_set(new_path)
            self._tree.see(new_path)
            self._tree.focus(new_path)
            self._show_preview(new_item)

        self._tree.after(700, _reselect)   # esperar cierre del dialogo (600ms delay)

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------

    @staticmethod
    def _time_ago(timestamp: float) -> str:
        from datetime import datetime
        days = (datetime.now() - datetime.fromtimestamp(timestamp)).days
        if days < 1:   return 'hoy'
        if days == 1:  return 'ayer'
        if days < 30:  return f'{days} dias'
        if days < 365:
            m = days // 30
            return f'{m} mes{"es" if m > 1 else ""}'
        y = days // 365
        return f'{y} ano{"s" if y > 1 else ""}'

    # ------------------------------------------------------------------
    # API publica
    # ------------------------------------------------------------------

    def set_status(self, text: str, color: tuple | str = (DISABLED, DISABLED)) -> None:
        self._status_label.configure(text=text, text_color=color)

    def set_size(self, text: str) -> None:
        self._size_label.configure(text=text)

    def set_last_scan(self, text: str) -> None:
        self._status_label.configure(text=text)

    def show_progress(self, running: bool) -> None:
        if running:
            self._progress.pack(side='left', padx=(0, 10), pady=18)
            self._progress.start()
        else:
            self._progress.stop()
            self._progress.pack_forget()
