from __future__ import annotations

from tkinter import messagebox, ttk

import customtkinter as ctk

from config.constants import ACTION_TAG_COLORS
from config.palette import (ACCENT, DANGER, DANGER_HOVER, ACCENT_TEXT,
                             ELEVATED, MUTED, SELECTION, TEXT)
from database.repository import clear_history, load_history


class HistoryTab:
    """
    Pestana de historial: muestra todas las acciones registradas
    con colores por tipo y opcion de filtrar y limpiar.
    """

    _ALL_FILTER = 'Todas las acciones'

    def __init__(self, master: ctk.CTkFrame) -> None:
        self._current_filter: str = self._ALL_FILTER
        self._build(master)

    # ------------------------------------------------------------------
    # Construccion de UI
    # ------------------------------------------------------------------

    def _build(self, master: ctk.CTkFrame) -> None:
        master.columnconfigure(0, weight=1)

        # Barra de herramientas
        toolbar = ctk.CTkFrame(master, fg_color='transparent')
        toolbar.pack(fill='x', padx=16, pady=(12, 4))

        ctk.CTkLabel(
            toolbar,
            text='Historial de Acciones',
            font=ctk.CTkFont(size=18, weight='bold'),
        ).pack(side='left')

        # Filtro por accion
        ctk.CTkLabel(toolbar, text='Filtrar:').pack(side='left', padx=(20, 4))
        self._filter_var = ctk.StringVar(value=self._ALL_FILTER)
        ctk.CTkOptionMenu(
            toolbar,
            values=[self._ALL_FILTER, 'ELIMINADO', 'MOVIMIENTO', 'IGNORADO'],
            variable=self._filter_var,
            command=lambda _: self.refresh(),
            width=180,
        ).pack(side='left')

        # Botones de accion (derecha)
        ctk.CTkButton(
            toolbar,
            text='Actualizar',
            width=100,
            height=30,
            corner_radius=2,
            fg_color=(ELEVATED, ELEVATED),
            hover_color=(SELECTION, SELECTION),
            text_color=TEXT,
            command=self.refresh,
        ).pack(side='right', padx=4)

        ctk.CTkButton(
            toolbar,
            text='Limpiar todo',
            width=110,
            height=30,
            corner_radius=2,
            fg_color=DANGER,
            hover_color=DANGER_HOVER,
            text_color=ACCENT_TEXT,
            command=self._clear_all,
        ).pack(side='right', padx=4)

        # Treeview
        tree_frame = ctk.CTkFrame(master, fg_color='transparent')
        tree_frame.pack(fill='both', expand=True, padx=16, pady=(4, 8))

        self._tree = ttk.Treeview(
            tree_frame,
            columns=('Date', 'Action', 'File', 'Details'),
            show='headings',
            style='App.Treeview',
        )
        self._tree.heading('Date',    text='Fecha',              anchor='w')
        self._tree.heading('Action',  text='Accion',             anchor='center')
        self._tree.heading('File',    text='Archivo',            anchor='w')
        self._tree.heading('Details', text='Detalles / Destino', anchor='w')

        self._tree.column('Date',    width=150, anchor='w',      stretch=False)
        self._tree.column('Action',  width=110, anchor='center', stretch=False)
        self._tree.column('File',    width=220, anchor='w')
        self._tree.column('Details', width=320, anchor='w')

        scrollbar_y = ctk.CTkScrollbar(tree_frame, orientation='vertical',   command=self._tree.yview)
        scrollbar_x = ctk.CTkScrollbar(tree_frame, orientation='horizontal', command=self._tree.xview)
        self._tree.configure(
            yscrollcommand=scrollbar_y.set,
            xscrollcommand=scrollbar_x.set,
        )

        scrollbar_y.pack(side='right', fill='y')
        scrollbar_x.pack(side='bottom', fill='x')
        self._tree.pack(side='left', fill='both', expand=True)

        # Leyenda de colores
        self._build_legend(master)

        self.refresh()

    def _build_legend(self, master: ctk.CTkFrame) -> None:
        legend = ctk.CTkFrame(master, fg_color='transparent')
        legend.pack(fill='x', padx=16, pady=(0, 8))

        labels = [
            ('ELIMINADO',  DANGER),
            ('MOVIMIENTO', ACCENT),
            ('IGNORADO',   MUTED),
        ]
        for action, color in labels:
            dot = ctk.CTkLabel(legend, text='●', text_color=color, font=ctk.CTkFont(size=12))
            dot.pack(side='left', padx=(0, 2))
            ctk.CTkLabel(
                legend,
                text=action,
                font=ctk.CTkFont(size=11),
                text_color=(MUTED, MUTED),
            ).pack(side='left', padx=(0, 14))

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------

    def _clear_all(self) -> None:
        if not messagebox.askyesno(
            'Confirmar',
            'Se eliminara todo el historial de acciones. Esta accion no se puede deshacer.',
        ):
            return
        clear_history()
        self.refresh()

    # ------------------------------------------------------------------
    # API publica
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Recarga el historial desde la BD aplicando el filtro activo."""
        for item in self._tree.get_children():
            self._tree.delete(item)

        current_filter = self._filter_var.get()
        all_rows = load_history()

        row_count = 0
        for date, action, file_name, details in all_rows:
            if current_filter != self._ALL_FILTER and not action.startswith(current_filter):
                continue

            # Determinar el tag de color segun el tipo de accion
            color_tag = 'action_default'
            for key in ACTION_TAG_COLORS:
                if action.startswith(key):
                    color_tag = key
                    break

            tag = (color_tag, 'even' if row_count % 2 == 0 else 'odd')
            self._tree.insert('', 'end', values=(date, action, file_name, details), tags=tag)
            row_count += 1

    def apply_row_colors(self, row_colors: dict) -> None:
        """Actualiza colores de fila al cambiar de tema."""
        self._tree.tag_configure('even', background=row_colors['even'])
        self._tree.tag_configure('odd',  background=row_colors['odd'])

        # Colores de acciones (mantienen su color independientemente del tema)
        for action_key, (light_color, dark_color) in ACTION_TAG_COLORS.items():
            self._tree.tag_configure(action_key, foreground=dark_color)
