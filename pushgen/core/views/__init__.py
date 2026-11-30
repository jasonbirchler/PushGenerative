"""View registry: one handler per mode. Views own intent interpretation, not state."""

from __future__ import annotations

from ...ui.modes import (
    ADD_DEVICE,
    CLIP,
    DEVICE,
    MIXER,
    NOTE,
    SCALE,
    SESSION,
    SETUP,
)
from .add_device import AddDeviceView
from .clip import ClipView
from .device import DeviceView
from .mixer import MixerView
from .note import NoteView
from .scale import ScaleView
from .session import SessionView
from .setup import SetupView

VIEWS = {
    NOTE: NoteView(),
    SESSION: SessionView(),
    ADD_DEVICE: AddDeviceView(),
    MIXER: MixerView(),
    CLIP: ClipView(),
    DEVICE: DeviceView(),
    SETUP: SetupView(),
    SCALE: ScaleView(),
}


def view_for(mode: str):
    return VIEWS[mode]
