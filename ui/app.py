from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from config.constants import MIN_HEIGHT, MIN_WIDTH, WINDOW_SIZE, WINDOW_TITLE
from config.palette import (ACCENT, ACCENT_TEXT, DANGER, DISABLED, ERROR,
                             MUTED, PANEL, POSTPONED, SUCCESS, TEXT, WARNING)
from config.theme_loader import _CACHE_FILE as _ACTIVE_THEME_FILE
from core.file_manager import scan_old_files
from database.repository import init_db, load_config
from ui.notification import NotificationPreview
from ui.styles import apply_treeview_style
from ui.tabs.config_tab import ConfigTab
from ui.tabs.execution_tab import ExecutionTab
from ui.tabs.history_tab import HistoryTab
from utils.formatters import format_bytes

# Colores de la barra de estado (VS Code bottom bar)
_STATUSBAR_COLORS = {
    'ok':      ACCENT,
    'warning': WARNING,
    'error':   DANGER,
    'idle':    MUTED,
}


class DownloadManagerApp(ctk.CTk):
    """
    Ventana principal del Gestor de Limpieza.
    Coordina las pestanas, el chequeo de archivos y la barra de estado.
    """

    # Intervalo entre chequeos en segundo plano (6 horas)
    _BG_INTERVAL_MS  = 6 * 3_600_000
    # Retardo del primer chequeo en modo background (2 minutos)
    _BG_FIRST_DELAY  = 2 * 60_000

    def __init__(self, start_hidden: bool = False) -> None:
        # Inicializar BD
        init_db()

        # Tema ya activado por main.py — solo indicarle a CTk el archivo
        ctk.set_default_color_theme(str(_ACTIVE_THEME_FILE))
        ctk.set_appearance_mode('dark')

        super().__init__()

        # Ventana
        self.title(WINDOW_TITLE)
        self.geometry(WINDOW_SIZE)
        self.minsize(MIN_WIDTH, MIN_HEIGHT)

        # Icono de la ventana y taskbar
        _base = Path(sys._MEIPASS) if getattr(sys, 'frozen', False) else Path(__file__).parent.parent
        _ico  = _base / 'assets' / 'icon.ico'
        if _ico.exists():
            self.iconbitmap(str(_ico))

        # Estilos TTK
        self._row_colors = apply_treeview_style('dark')

        self._pending_items = []
        self._pending_days  = 30
        self._start_hidden  = start_hidden
        self._tray          = None

        self._build_ui()
        self.protocol('WM_DELETE_WINDOW', self._on_close)

        if start_hidden:
            self._init_tray(_ico if _ico.exists() else None)
            self.withdraw()
            self.after(self._BG_FIRST_DELAY, self._bg_check)
        else:
            self.after(600, self.run_check)

    # ------------------------------------------------------------------
    # Construccion de UI
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        # --- Barra superior estilo Adrenaline ---
        title_bar = ctk.CTkFrame(self, height=36, corner_radius=0,
                                 fg_color=PANEL)
        title_bar.pack(fill='x', side='top')

        ctk.CTkLabel(
            title_bar,
            text=WINDOW_TITLE,
            font=ctk.CTkFont(family='Segoe UI', size=12),
            text_color=TEXT,
            anchor='w',
        ).pack(side='left', padx=14, pady=8)

        # --- Tabview sin padding para efecto VS Code ---
        self._tabs = ctk.CTkTabview(self, corner_radius=0)
        self._tabs.pack(fill='both', expand=True)

        frame_exec   = self._tabs.add('  Ejecucion  ')
        frame_config = self._tabs.add('  Configuracion  ')
        frame_hist   = self._tabs.add('  Historial  ')

        self._exec_tab   = ExecutionTab(
            frame_exec,
            run_check_cb=self.run_check,
            on_files_changed_cb=self._on_files_changed,
        )
        self._config_tab = ConfigTab(frame_config,    on_theme_change=self._change_theme)
        self._hist_tab   = HistoryTab(frame_hist)

        self._apply_row_colors()
        self._tabs.set('  Ejecucion  ')

        # --- Barra de estado inferior (Adrenaline purple bar) ---
        self._status_bar = ctk.CTkFrame(self, height=22, corner_radius=0,
                                        fg_color=ACCENT)
        self._status_bar.pack(fill='x', side='bottom')

        self._statusbar_label = ctk.CTkLabel(
            self._status_bar,
            text='  Listo',
            font=ctk.CTkFont(family='Segoe UI', size=11),
            text_color=ACCENT_TEXT,
            anchor='w',
        )
        self._statusbar_label.pack(side='left', padx=8)

        self._statusbar_right = ctk.CTkLabel(
            self._status_bar,
            text='',
            font=ctk.CTkFont(family='Segoe UI', size=11),
            text_color=ACCENT_TEXT,
            anchor='e',
        )
        self._statusbar_right.pack(side='right', padx=8)

    # ------------------------------------------------------------------
    # Barra de estado inferior
    # ------------------------------------------------------------------

    def _set_statusbar(self, text: str, right: str = '', color: str = ACCENT) -> None:
        self._status_bar.configure(fg_color=color)
        self._statusbar_label.configure(text=f'  {text}')
        self._statusbar_right.configure(text=f'{right}  ')

    # ------------------------------------------------------------------
    # Tema
    # ------------------------------------------------------------------

    def _change_theme(self, theme: str) -> None:
        # Adrenaline es siempre dark, ignorar seleccion de tema
        pass

    def _apply_row_colors(self) -> None:
        self._config_tab.apply_row_colors(self._row_colors)
        self._hist_tab.apply_row_colors(self._row_colors)

    # ------------------------------------------------------------------
    # Chequeo de archivos
    # ------------------------------------------------------------------

    def run_check(self) -> None:
        self._exec_tab.show_progress(True)
        self._exec_tab.set_status('Buscando archivos antiguos...')
        self._set_statusbar('Escaneando...', color=ACCENT)
        self.update()

        try:
            path = load_config('download_path', '')
            days = int(load_config('grace_days', '30') or '30')
        except (ValueError, TypeError):
            self._exec_tab.show_progress(False)
            self._exec_tab.set_status(
                'Error de configuracion. Revise la pestana Configuracion.',
                (ERROR, ERROR),
            )
            self._set_statusbar('Error de configuracion', color=_STATUSBAR_COLORS['error'])
            return

        if not path or not os.path.isdir(path):
            self._exec_tab.show_progress(False)
            self._exec_tab.set_status(
                f'Ruta no valida: {path or "(no configurada)"}',
                (ERROR, ERROR),
            )
            self._set_statusbar('Ruta invalida', color=_STATUSBAR_COLORS['error'])
            return

        try:
            items, total_bytes = scan_old_files(path, days)
        except Exception as exc:
            self._exec_tab.show_progress(False)
            self._exec_tab.set_status(f'Error: {exc}', (ERROR, ERROR))
            self._set_statusbar(f'Error: {exc}', color=_STATUSBAR_COLORS['error'])
            messagebox.showerror('Error de escaneo', str(exc))
            return

        now_str = datetime.now().strftime('%H:%M:%S')

        self._exec_tab.show_progress(False)
        self._exec_tab.set_size(f'Espacio liberable: {format_bytes(total_bytes)}')
        self._exec_tab.set_last_scan(
            f'Ultimo chequeo: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}  |  '
            f'Ruta: {path}  |  Dias de gracia: {days}'
        )

        self._hist_tab.refresh()
        self._config_tab.refresh_ignored()

        if items:
            self._pending_items = items
            self._pending_days  = days

            # Poblar la lista directamente en la pestana principal
            self._exec_tab.populate(items)
            self._tabs.set('  Ejecucion  ')

            self._exec_tab.set_status(
                f'{len(items)} elemento(s) antiguo(s) encontrado(s).',
                (WARNING, WARNING),
            )
            self._set_statusbar(
                f'{len(items)} elementos  •  {format_bytes(total_bytes)} liberable',
                right=now_str,
                color=_STATUSBAR_COLORS['warning'],
            )
        else:
            self._exec_tab.populate([])

            self._exec_tab.set_status(
                'Sin elementos pendientes.',
                (SUCCESS, SUCCESS),
            )
            self._set_statusbar('Sin elementos pendientes', right=now_str, color=_STATUSBAR_COLORS['ok'])

    def _on_files_changed(self) -> None:
        """Callback cuando el usuario elimina/mueve/ignora desde la lista inline."""
        self._hist_tab.refresh()
        self._config_tab.refresh_ignored()
        try:
            path = load_config('download_path', '')
            days = int(load_config('grace_days', '30') or '30')
            if path and os.path.isdir(path):
                _, total_bytes = scan_old_files(path, days)
                self._exec_tab.set_size(f'Espacio liberable: {format_bytes(total_bytes)}')
                self._set_statusbar(
                    f'Listo  •  {format_bytes(total_bytes)} liberable',
                    right=datetime.now().strftime('%H:%M:%S'),
                )
        except Exception:
            pass

    def _on_notification_dismissed(self) -> None:
        count = len(self._pending_items)
        self._exec_tab.set_status(
            f'{count} elemento(s) pendientes — pospuesto.',
            (DISABLED, DISABLED),
        )
        self._set_statusbar(f'{count} pendientes (pospuesto)', color=POSTPONED)

    def _on_notification_action(self) -> None:
        """Callback cuando la notificacion elimina/mueve/ignora un archivo."""
        self._hist_tab.refresh()
        self._config_tab.refresh_ignored()
        # Re-escanear para sincronizar la lista principal
        self.after(150, self.run_check)

    def _on_alert_closed(self) -> None:
        self._on_files_changed()

    # ------------------------------------------------------------------
    # Bandeja del sistema y modo segundo plano
    # ------------------------------------------------------------------

    def _init_tray(self, icon_path) -> None:
        from core.tray import TrayIcon
        self._tray = TrayIcon(
            icon_path    = icon_path,
            on_open      = lambda: self.after(0, self.show_window),
            on_check_now = lambda: self.after(0, self._bg_check),
            on_quit      = lambda: self.after(0, self._quit_app),
        )
        self._tray.start()

    def show_window(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()
        self.after(200, self.run_check)

    def _on_close(self) -> None:
        """Minimiza a bandeja si esta disponible; si no, cierra."""
        if self._tray and self._tray.available:
            self.withdraw()
        else:
            self._quit_app()

    def _quit_app(self) -> None:
        # Liberar el modelo LLM ANTES de destruir la ventana para evitar
        # que el GC intente limpiar ~4 GB de RAM mientras Tk se cierra.
        try:
            from ai.llm_renamer import unload_model
            unload_model()
        except Exception:
            pass
        if self._tray:
            self._tray.stop()
        self.destroy()

    def _bg_check(self) -> None:
        """Chequeo silencioso en segundo plano cada 6 horas."""
        try:
            path = load_config('download_path', '')
            days = int(load_config('grace_days', '30') or '30')
            if not path or not os.path.isdir(path):
                return
            from core.file_manager import scan_old_files
            items, _ = scan_old_files(path, days)
            if items:
                self._pending_items = items
                self._pending_days  = days
                NotificationPreview(
                    parent=self,
                    items=items,
                    grace_days=days,
                    on_review=self._bg_on_review,
                    on_dismiss=self._on_notification_dismissed,
                    on_files_changed=self._on_notification_action,
                )
        except Exception:
            pass
        finally:
            self.after(self._BG_INTERVAL_MS, self._bg_check)

    def _bg_on_review(self) -> None:
        self.show_window()
        self._tabs.set('  Ejecucion  ')
