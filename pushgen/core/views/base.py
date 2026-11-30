from __future__ import annotations

from ...ui.display_model import HeaderCell


class View:
    name: str = ""

    def on_pad(self, conductor, i: int, j: int, velocity: int) -> None:
        return None

    def on_encoder(self, conductor, name: str, delta: int) -> bool:
        """Apply an encoder turn. Return True only when stored state actually changed."""
        return False

    def pad_color(self, conductor, i: int, j: int) -> str:
        return "black"

    def header_cells(self, conductor) -> tuple[HeaderCell, ...] | None:
        """Header cells for this view, or None to show the clip's parameters."""
        return None

    def title(self, conductor) -> str | None:
        """Page title for the display center, or None for the default view name."""
        return None

    def info_lines(self, conductor) -> tuple[str, ...] | None:
        """Main-panel info lines, or None for the default project info."""
        return None
