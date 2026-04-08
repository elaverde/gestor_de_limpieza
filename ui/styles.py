from __future__ import annotations

from tkinter import ttk

from config.palette import ACCENT, ACCENT_TEXT, BG, ELEVATED, MUTED, PANEL, SELECTION, TEXT, WHITE


def apply_treeview_style(theme: str = 'dark') -> dict[str, str]:
    """
    Aplica el estilo Andromeda a todos los Treeview de la app.

    Returns:
        {'even': color, 'odd': color} para tree.tag_configure()
    """
    style = ttk.Style()
    style.theme_use('default')

    style.configure(
        'App.Treeview',
        background=BG,
        foreground=TEXT,
        fieldbackground=BG,
        rowheight=26,
        borderwidth=0,
        relief='flat',
        font=('Segoe UI', 10),
    )
    style.configure(
        'App.Treeview.Heading',
        background=PANEL,
        foreground=TEXT,
        font=('Segoe UI', 10, 'bold'),
        relief='flat',
        padding=(8, 5),
        borderwidth=0,
    )
    style.map(
        'App.Treeview',
        background=[('selected', SELECTION)],
        foreground=[('selected', WHITE)],
    )
    style.map(
        'App.Treeview.Heading',
        background=[('active', ACCENT), ('pressed', ACCENT)],
        foreground=[('active', ACCENT_TEXT), ('pressed', ACCENT_TEXT)],
        relief=[('active', 'flat'), ('pressed', 'flat')],
    )

    return {'even': BG, 'odd': ELEVATED}
