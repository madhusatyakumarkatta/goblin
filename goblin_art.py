"""ANSI Shadow GOBLIN terminal banner (LazyVim style, dark green)."""

from __future__ import annotations

from rich.text import Text

DARK_GREEN = "#228b22"

GOBLIN_BANNER = """\
 ██████╗  ██████╗ ██████╗ ██╗     ██╗███╗   ██╗
██╔════╝ ██╔═══██╗██╔══██╗██║     ██║████╗  ██║
██║  ███╗██║   ██║██████╔╝██║     ██║██╔██╗ ██║
██║   ██║██║   ██║██╔══██╗██║     ██║██║╚██╗██║
╚██████╔╝╚██████╔╝██████╔╝███████╗██║██║ ╚████║
 ╚═════╝  ╚═════╝ ╚═════╝ ╚══════╝╚═╝╚═╝  ╚═══╝"""


def render_goblin_banner(color: bool = True, width: int | None = None) -> Text:
    """Render the LazyVim-style ANSI Shadow GOBLIN banner in dark green."""
    _ = width
    return Text(GOBLIN_BANNER, style=f"bold {DARK_GREEN}" if color else "")
