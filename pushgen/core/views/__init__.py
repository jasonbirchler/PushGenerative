"""View registry: one handler per mode. Views own intent interpretation, not state."""

from __future__ import annotations

from ...ui.modes import NOTE, SESSION
from .note import NoteView
from .session import SessionView

VIEWS = {
    NOTE: NoteView(),
    SESSION: SessionView(),
}


def view_for(mode: str):
    return VIEWS[mode]
