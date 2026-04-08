"""
Icono en bandeja del sistema (system tray).
Usa pystray si esta disponible; si no, opera en modo sin bandeja.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, Optional


def _make_icon():
    """Genera un icono PIL 64x64 si no hay archivo .ico disponible."""
    from PIL import Image, ImageDraw
    img  = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((4, 4, 60, 60), fill='#7C3AED')
    draw.text((18, 16), 'L', fill='white')
    return img


class TrayIcon:
    """
    Icono en la bandeja del sistema con menu contextual.
    Se ejecuta en su propio hilo para no bloquear el mainloop de Tk.
    """

    def __init__(
        self,
        icon_path: Optional[Path],
        on_open:      Callable,
        on_check_now: Callable,
        on_quit:      Callable,
    ) -> None:
        self._on_open      = on_open
        self._on_check_now = on_check_now
        self._on_quit      = on_quit
        self._icon         = None
        self._available    = False

        try:
            import pystray
            from PIL import Image

            if icon_path and icon_path.exists():
                img = Image.open(str(icon_path)).convert('RGBA')
            else:
                img = _make_icon()

            menu = pystray.Menu(
                pystray.MenuItem('Abrir Limpieza',  self._open,      default=True),
                pystray.MenuItem('Verificar ahora', self._check_now),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem('Salir',           self._quit),
            )
            self._icon = pystray.Icon('Limpieza', img, 'Limpieza', menu)
            self._available = True
        except Exception:
            pass

    def start(self) -> None:
        if self._available and self._icon:
            threading.Thread(target=self._icon.run, daemon=True).start()

    def stop(self) -> None:
        try:
            if self._icon:
                self._icon.stop()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Callbacks del menu — se ejecutan en el hilo de pystray, por eso
    # las acciones de UI se delegan via after() desde el llamador.
    # ------------------------------------------------------------------

    def _open(self, *_):
        self._on_open()

    def _check_now(self, *_):
        self._on_check_now()

    def _quit(self, *_):
        self.stop()
        self._on_quit()

    @property
    def available(self) -> bool:
        return self._available
