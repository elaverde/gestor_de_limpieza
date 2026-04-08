from __future__ import annotations

import os
import shutil
import sys
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict

import customtkinter as ctk

from config.constants import COMMON_PATHS_KEYS, DEFAULT_COMMON_PATHS
from config.palette import ACCENT, BORDER, DANGER, ELEVATED, MUTED, PANEL, SUCCESS, TEXT
from config.theme_loader import get_theme_names
from database.repository import (
    load_config, load_ignored, remove_ignored, save_config,
)


class ConfigTab:
    """
    Pestana de configuracion simplificada:
    - Ruta principal + dias de gracia
    - Rutas de destino comunes (mover rapido)
    - Tema de interfaz
    - Lista de archivos ignorados
    """

    def __init__(
        self,
        master: ctk.CTkFrame,
        on_theme_change: Callable[[str], None],
    ) -> None:
        self._on_theme_change = on_theme_change
        self._path_vars: Dict[str, ctk.StringVar] = {}
        self._build(master)

    # ------------------------------------------------------------------
    # Construccion de UI
    # ------------------------------------------------------------------

    def _build(self, master: ctk.CTkFrame) -> None:
        # Layout: scroll area arriba + boton guardar fijo abajo
        scroll = ctk.CTkScrollableFrame(master, corner_radius=0, label_text='',
                                        fg_color='transparent')
        scroll.pack(fill='both', expand=True)

        self._build_scan_section(scroll)
        self._build_common_paths_section(scroll)
        self._build_theme_section(scroll)
        self._build_startup_section(scroll)
        self._build_ai_section(scroll)
        self._build_ignored_section(scroll)
        self._build_backup_section(scroll)

        ctk.CTkButton(
            master,
            text='Guardar Configuracion',
            font=ctk.CTkFont(family='Segoe UI', size=12, weight='bold'),
            height=36, corner_radius=2,
            command=self._save,
        ).pack(fill='x', padx=0, pady=0)

    # ------------------------------------------------------------------
    # Secciones
    # ------------------------------------------------------------------

    def _section_header(self, master, title: str, subtitle: str = '') -> None:
        frame = ctk.CTkFrame(master, corner_radius=0, fg_color=PANEL)
        frame.pack(fill='x', pady=(12, 0))

        ctk.CTkLabel(
            frame,
            text=f'  {title}',
            font=ctk.CTkFont(family='Segoe UI', size=12, weight='bold'),
            text_color=TEXT,
            anchor='w',
        ).pack(fill='x', pady=(6, 0 if subtitle else 6))

        if subtitle:
            ctk.CTkLabel(
                frame,
                text=f'  {subtitle}',
                font=ctk.CTkFont(family='Segoe UI', size=10),
                text_color=MUTED,
                anchor='w',
            ).pack(fill='x', pady=(0, 6))

    def _row(self, master, label: str, hint: str = '') -> ctk.CTkFrame:
        """Devuelve un frame fila con etiqueta ya puesta."""
        frame = ctk.CTkFrame(master, corner_radius=0, fg_color='transparent')
        frame.pack(fill='x', padx=16, pady=(6, 0))
        frame.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            frame,
            text=label,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            width=140, anchor='w',
        ).grid(row=0, column=0, sticky='w', padx=(0, 8))

        if hint:
            ctk.CTkLabel(
                frame,
                text=hint,
                font=ctk.CTkFont(family='Segoe UI', size=10),
                text_color=MUTED,
                anchor='w',
            ).grid(row=1, column=0, columnspan=3, sticky='w', pady=(0, 4))

        return frame

    # --- Escaneo ---

    def _build_scan_section(self, master) -> None:
        self._section_header(
            master,
            'Escaneo',
            'Donde buscar archivos y cuanto tiempo esperar antes de alertar',
        )

        # Ruta principal
        row = self._row(master, 'Carpeta a vigilar')
        self._path_var = ctk.StringVar(
            value=load_config('download_path', os.path.expanduser('~'))
        )
        ctk.CTkEntry(row, textvariable=self._path_var,
                     font=ctk.CTkFont(family='Segoe UI', size=11)).grid(
            row=0, column=1, sticky='ew', padx=(0, 8)
        )
        ctk.CTkButton(
            row, text='...', width=32, height=26, corner_radius=2,
            command=self._browse_main,
        ).grid(row=0, column=2)

        # Dias de gracia
        row2 = self._row(master, 'Dias de gracia',
                         'Archivos sin modificar por mas de este tiempo apareceran en el listado')
        self._days_var = ctk.StringVar(value=load_config('grace_days', '30'))
        days_frame = ctk.CTkFrame(row2, fg_color='transparent')
        days_frame.grid(row=0, column=1, columnspan=2, sticky='w')

        ctk.CTkEntry(days_frame, textvariable=self._days_var, width=70,
                     font=ctk.CTkFont(family='Segoe UI', size=11)).pack(side='left')
        ctk.CTkLabel(days_frame, text='dias',
                     font=ctk.CTkFont(family='Segoe UI', size=11),
                     text_color=MUTED).pack(side='left', padx=6)

    # --- Rutas comunes ---

    def _build_common_paths_section(self, master) -> None:
        self._section_header(
            master,
            'Rutas de destino comunes',
            'Accesos rapidos para mover archivos desde el listado principal',
        )

        for label, key in COMMON_PATHS_KEYS.items():
            var = ctk.StringVar(value=load_config(key, DEFAULT_COMMON_PATHS.get(label, '')))
            self._path_vars[key] = var

            row = self._row(master, label)
            ctk.CTkEntry(row, textvariable=var,
                         font=ctk.CTkFont(family='Segoe UI', size=11)).grid(
                row=0, column=1, sticky='ew', padx=(0, 8)
            )
            ctk.CTkButton(
                row, text='...', width=32, height=26, corner_radius=2,
                command=lambda v=var: self._browse_path(v),
            ).grid(row=0, column=2)

    # --- Tema ---

    def _build_theme_section(self, master) -> None:
        self._section_header(
            master,
            'Interfaz',
            'Reinicia la aplicacion para aplicar el tema seleccionado',
        )

        row = self._row(master, 'Tema visual')
        theme_names = get_theme_names()
        self._theme_var = ctk.StringVar(
            value=load_config('theme_name', theme_names[0])
        )
        ctk.CTkOptionMenu(
            row,
            values=theme_names,
            variable=self._theme_var,
            command=lambda v: self._on_theme_change(v),
            width=160, height=26,
        ).grid(row=0, column=1, sticky='w')

    # --- Inicio con Windows ---

    def _build_startup_section(self, master) -> None:
        self._section_header(
            master,
            'Inicio automatico',
            'Ejecutar en segundo plano al encender el PC — notifica cada 6 horas si hay archivos pendientes',
        )
        row = ctk.CTkFrame(master, corner_radius=0, fg_color='transparent')
        row.pack(fill='x', padx=16, pady=(6, 4))

        self._startup_var = ctk.BooleanVar(value=self._is_startup_enabled())
        ctk.CTkSwitch(
            row,
            text='Iniciar con Windows (segundo plano)',
            variable=self._startup_var,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            command=self._toggle_startup,
        ).pack(side='left')

    def _startup_exe(self) -> str:
        """Ruta al ejecutable o script de arranque."""
        import sys
        if getattr(sys, 'frozen', False):
            return sys.executable
        # Modo desarrollo: pythonw + ruta absoluta de main.py
        import os
        pythonw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
        main_py = os.path.join(os.path.dirname(os.path.dirname(__file__)), '..', 'main.py')
        return f'"{pythonw}" "{os.path.normpath(main_py)}"'

    def _is_startup_enabled(self) -> bool:
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r'Software\Microsoft\Windows\CurrentVersion\Run',
                0, winreg.KEY_READ,
            )
            winreg.QueryValueEx(key, 'Limpieza')
            winreg.CloseKey(key)
            return True
        except Exception:
            return False

    def _toggle_startup(self) -> None:
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r'Software\Microsoft\Windows\CurrentVersion\Run',
                0, winreg.KEY_SET_VALUE,
            )
            if self._startup_var.get():
                cmd = self._startup_exe() + ' --background'
                winreg.SetValueEx(key, 'Limpieza', 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, 'Limpieza')
                except FileNotFoundError:
                    pass
            winreg.CloseKey(key)
        except Exception as exc:
            from tkinter import messagebox
            messagebox.showerror('Error', f'No se pudo modificar el registro:\n{exc}')
            self._startup_var.set(not self._startup_var.get())

    # --- IA / Modelo ---

    def _build_ai_section(self, master) -> None:
        import threading
        from ai.llm_renamer import AVAILABLE_MODELS, is_downloaded, download_model, unload_model
        from database.repository import load_config, save_config

        self._section_header(
            master,
            'IA — Modelo de lenguaje',
            'Selecciona el modelo para sugerencias de nombre. Se descarga una sola vez.',
        )

        saved_id = load_config('ai_model_id', 'qwen2.5-7b')
        self._ai_model_var = ctk.StringVar(value=saved_id)

        rows_frame = ctk.CTkFrame(master, corner_radius=0, fg_color='transparent')
        rows_frame.pack(fill='x', padx=16, pady=(6, 4))

        self._ai_status_labels: dict = {}
        self._ai_action_btns:   dict = {}

        for model in AVAILABLE_MODELS:
            mid = model['id']
            row = ctk.CTkFrame(rows_frame, corner_radius=4, fg_color=ELEVATED)
            row.pack(fill='x', pady=(0, 4))
            row.columnconfigure(1, weight=1)

            ctk.CTkRadioButton(
                row,
                text='',
                variable=self._ai_model_var,
                value=mid,
                width=20,
                command=lambda m=mid: self._ai_select_model(m),
            ).grid(row=0, column=0, padx=(8, 4), pady=8)

            info_frame = ctk.CTkFrame(row, fg_color='transparent')
            info_frame.grid(row=0, column=1, sticky='w', padx=4)
            ctk.CTkLabel(
                info_frame,
                text=model['name'],
                font=ctk.CTkFont(family='Segoe UI', size=11, weight='bold'),
                text_color=TEXT, anchor='w',
            ).pack(side='left', padx=(0, 8))
            ctk.CTkLabel(
                info_frame,
                text=model['size_label'],
                font=ctk.CTkFont(family='Segoe UI', size=10),
                text_color=MUTED, anchor='w',
            ).pack(side='left', padx=(0, 12))
            ctk.CTkLabel(
                info_frame,
                text=model['description'],
                font=ctk.CTkFont(family='Segoe UI', size=10),
                text_color=MUTED, anchor='w',
            ).pack(side='left')

            status_lbl = ctk.CTkLabel(
                row,
                text='Instalado' if is_downloaded(mid) else 'No instalado',
                font=ctk.CTkFont(family='Segoe UI', size=10),
                text_color=SUCCESS if is_downloaded(mid) else MUTED,
                width=90, anchor='e',
            )
            status_lbl.grid(row=0, column=2, padx=8)
            self._ai_status_labels[mid] = status_lbl

            btn_text = 'Eliminar' if is_downloaded(mid) else 'Instalar'
            btn = ctk.CTkButton(
                row,
                text=btn_text,
                width=80, height=24, corner_radius=2,
                fg_color=ELEVATED, hover_color=BORDER,
                text_color=DANGER if is_downloaded(mid) else ACCENT,
                font=ctk.CTkFont(family='Segoe UI', size=10),
                command=lambda m=mid: self._ai_toggle(m),
            )
            btn.grid(row=0, column=3, padx=(0, 8))
            self._ai_action_btns[mid] = btn

    def _ai_select_model(self, model_id: str) -> None:
        from database.repository import save_config
        from ai.llm_renamer import unload_model
        save_config('ai_model_id', model_id)
        unload_model()

    def _ai_toggle(self, model_id: str) -> None:
        from ai.llm_renamer import is_downloaded
        if is_downloaded(model_id):
            self._ai_delete(model_id)
        else:
            self._ai_download(model_id)

    def _ai_delete(self, model_id: str) -> None:
        from ai.llm_renamer import model_path, unload_model, is_downloaded
        from tkinter import messagebox
        if not messagebox.askokcancel('Eliminar modelo',
                                      f'¿Eliminar el modelo {model_id}?'):
            return
        unload_model()
        try:
            os.remove(model_path(model_id))
        except Exception:
            pass
        self._ai_refresh_row(model_id)

    def _ai_download(self, model_id: str) -> None:
        import threading
        from ai.llm_renamer import AVAILABLE_MODELS
        info = next(m for m in AVAILABLE_MODELS if m['id'] == model_id)

        btn   = self._ai_action_btns[model_id]
        lbl   = self._ai_status_labels[model_id]
        btn.configure(state='disabled', text='Descargando…')
        lbl.configure(text='0%', text_color=MUTED)

        def _progress(done: int, total: int) -> None:
            pct = int(done * 100 / (total or info['size_approx']))
            mb  = done // 1_048_576
            btn.after(0, lambda: lbl.configure(text=f'{pct}% ({mb} MB)'))

        def _run() -> None:
            from ai.llm_renamer import download_model
            ok = download_model(progress_cb=_progress, model_id=model_id)
            btn.after(0, lambda: self._ai_refresh_row(model_id, error=not ok))

        threading.Thread(target=_run, daemon=True).start()

    def _ai_refresh_row(self, model_id: str, error: bool = False) -> None:
        from ai.llm_renamer import is_downloaded
        downloaded = is_downloaded(model_id)
        lbl = self._ai_status_labels[model_id]
        btn = self._ai_action_btns[model_id]
        if error:
            lbl.configure(text='Error descarga', text_color=DANGER)
            btn.configure(state='normal', text='Reintentar',
                          text_color=ACCENT)
        elif downloaded:
            lbl.configure(text='Instalado', text_color=SUCCESS)
            btn.configure(state='normal', text='Eliminar',
                          text_color=DANGER)
        else:
            lbl.configure(text='No instalado', text_color=MUTED)
            btn.configure(state='normal', text='Instalar',
                          text_color=ACCENT)

    # --- Archivos ignorados ---

    def _build_ignored_section(self, master) -> None:
        self._section_header(
            master,
            'Archivos ignorados',
            'Estos archivos no apareceran en el listado aunque superen los dias de gracia',
        )

        tree_frame = ctk.CTkFrame(master, corner_radius=0, fg_color='transparent')
        tree_frame.pack(fill='x', padx=16, pady=(6, 0))

        self._ignored_tree = ttk.Treeview(
            tree_frame,
            columns=('Path', 'Date'),
            show='headings',
            selectmode='extended',
            style='App.Treeview',
            height=4,
        )
        self._ignored_tree.heading('Path', text='Ruta')
        self._ignored_tree.heading('Date', text='Ignorado el')
        self._ignored_tree.column('Path', width=340, anchor='w')
        self._ignored_tree.column('Date', width=130, anchor='center')

        sv = ctk.CTkScrollbar(tree_frame, orientation='vertical', command=self._ignored_tree.yview)
        self._ignored_tree.configure(yscrollcommand=sv.set)
        sv.pack(side='right', fill='y')
        self._ignored_tree.pack(side='left', fill='x', expand=True)

        ctk.CTkButton(
            master,
            text='Restaurar seleccionados (quitar de ignorados)',
            height=30, corner_radius=2,
            fg_color=ELEVATED, hover_color=BORDER,
            text_color=TEXT,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            command=self._unignore_selected,
        ).pack(fill='x', padx=16, pady=(4, 8))

        self.refresh_ignored()

    # --- Backup / Restaurar ---

    def _build_backup_section(self, master) -> None:
        self._section_header(
            master,
            'Datos y respaldo',
            'Exporta tu historial e IA entrenada para no perderlos al reinstalar',
        )
        row = ctk.CTkFrame(master, corner_radius=0, fg_color='transparent')
        row.pack(fill='x', padx=16, pady=(6, 12))

        ctk.CTkButton(
            row, text='Exportar datos',
            height=30, corner_radius=2,
            fg_color=ELEVATED, hover_color=BORDER, text_color=TEXT,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            command=self._export_data,
        ).pack(side='left', padx=(0, 8))

        ctk.CTkButton(
            row, text='Importar datos',
            height=30, corner_radius=2,
            fg_color=ELEVATED, hover_color=BORDER, text_color=TEXT,
            font=ctk.CTkFont(family='Segoe UI', size=11),
            command=self._import_data,
        ).pack(side='left')

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------

    def _app_base(self) -> Path:
        if getattr(sys, 'frozen', False):
            return Path(sys.executable).parent
        return Path(__file__).parent.parent.parent

    def _export_data(self) -> None:
        base = self._app_base()
        db_file    = base / 'download_manager.db'
        model_file = base / 'ai' / 'model.pkl'

        dest = filedialog.asksaveasfilename(
            title='Guardar respaldo',
            defaultextension='.zip',
            filetypes=[('Archivo ZIP', '*.zip')],
            initialfile='limpieza_backup.zip',
        )
        if not dest:
            return

        try:
            with zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED) as zf:
                if db_file.exists():
                    zf.write(db_file, 'download_manager.db')
                if model_file.exists():
                    zf.write(model_file, 'ai/model.pkl')
            messagebox.showinfo('Exportado', f'Respaldo guardado en:\n{dest}')
        except Exception as exc:
            messagebox.showerror('Error', f'No se pudo exportar:\n{exc}')

    def _import_data(self) -> None:
        src = filedialog.askopenfilename(
            title='Seleccionar respaldo',
            filetypes=[('Archivo ZIP', '*.zip')],
        )
        if not src:
            return

        if not messagebox.askokcancel(
            'Importar datos',
            'Esto reemplazara tu base de datos e IA actuales.\n¿Continuar?',
        ):
            return

        base = self._app_base()
        try:
            with zipfile.ZipFile(src, 'r') as zf:
                names = zf.namelist()
                if 'download_manager.db' in names:
                    zf.extract('download_manager.db', base)
                if 'ai/model.pkl' in names:
                    (base / 'ai').mkdir(exist_ok=True)
                    zf.extract('ai/model.pkl', base)
            messagebox.showinfo(
                'Importado',
                'Datos restaurados correctamente.\nReinicia la aplicacion para aplicar los cambios.',
            )
        except Exception as exc:
            messagebox.showerror('Error', f'No se pudo importar:\n{exc}')

    def _browse_main(self) -> None:
        path = filedialog.askdirectory(initialdir=self._path_var.get())
        if path:
            self._path_var.set(path)

    def _browse_path(self, var: ctk.StringVar) -> None:
        path = filedialog.askdirectory(initialdir=var.get())
        if path:
            var.set(path)

    def _save(self) -> None:
        try:
            days = int(self._days_var.get().strip())
            if days < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                'Valor invalido',
                'Los dias de gracia deben ser un numero entero positivo.',
            )
            return

        try:
            save_config('download_path', self._path_var.get())
            save_config('grace_days',    str(days))
            save_config('theme_name',    self._theme_var.get())
            for key, var in self._path_vars.items():
                save_config(key, var.get())
            messagebox.showinfo('Guardado', 'Configuracion guardada.\nReinicia la app para aplicar cambios de tema.')
        except Exception as exc:
            messagebox.showerror('Error', f'No se pudo guardar:\n{exc}')

    def _unignore_selected(self) -> None:
        selected = self._ignored_tree.selection()
        if not selected:
            messagebox.showwarning('Advertencia', 'Seleccione al menos un elemento.')
            return
        for item in selected:
            remove_ignored(self._ignored_tree.item(item, 'values')[0])
        self.refresh_ignored()

    # ------------------------------------------------------------------
    # API publica
    # ------------------------------------------------------------------

    def refresh_ignored(self) -> None:
        for item in self._ignored_tree.get_children():
            self._ignored_tree.delete(item)
        for i, (path, date) in enumerate(load_ignored()):
            tag = 'even' if i % 2 == 0 else 'odd'
            self._ignored_tree.insert('', 'end', values=(path, date), tags=(tag,))

    def apply_row_colors(self, row_colors: dict) -> None:
        self._ignored_tree.tag_configure('even', background=row_colors['even'])
        self._ignored_tree.tag_configure('odd',  background=row_colors['odd'])
