"""View registry: one handler per mode. Views own intent interpretation, not state."""

from __future__ import annotations

from ...ui.modes import ADD_DEVICE, NOTE, SESSION
from .add_device import AddDeviceView
from .note import NoteView
from .session import SessionView

VIEWS = {
    NOTE: NoteView(),
    SESSION: SessionView(),
    ADD_DEVICE: AddDeviceView(),
}


def view_for(mode: str):
    return VIEWS[mode]
