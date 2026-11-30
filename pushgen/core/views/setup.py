"""Setup view: project-level startup options.

Encoder 1 selects whether the app opens the last project or a blank project on start.
Persistence itself lands in M13; this view edits the in-memory setting that M13 will
save.
"""

from __future__ import annotations

from ...ui.controls import TRACK_ENCODERS
from ...ui.display_model import HeaderCell
from .base import View


class SetupView(View):
    name = "setup"

    def on_encoder(self, conductor, name: str, delta: int) -> bool:
        if name != TRACK_ENCODERS[0] or delta == 0:
            return False
        opens_last = delta > 0
        if opens_last == conductor.state.open_last_project:
            return False
        conductor.state.open_last_project = opens_last
        conductor.mark_changed()
        return True

    def header_cells(self, conductor) -> tuple[HeaderCell, ...]:
        state = conductor.state
        startup = "Last" if state.open_last_project else "Blank"
        return (
            HeaderCell("Startup", startup, fill=127 if state.open_last_project else 0),
            HeaderCell("Tempo", str(state.tempo)),
        )

    def title(self, conductor) -> str:
        return "Setup"
