"""Mode/view manager: a base mode (Note/Session) with at most one overlay view.

Base modes are the persistent editing state. The PRD's Mixer, Clip, Device, Setup and
Scale views are overlays: they sit on top of the base mode and return to it when
dismissed. Mix/Clip/Device are sticky when tapped and momentary when held (the conductor
decides which from the button press/release timing). Modes own no project state; they
only decide how pad/encoder intents are interpreted and what the display shows.
"""

from __future__ import annotations

NOTE = "note"
SESSION = "session"
ADD_DEVICE = "add_device"
MIXER = "mixer"
CLIP = "clip"
DEVICE = "device"
SETUP = "setup"
SCALE = "scale"

BASE_MODES = (NOTE, SESSION)
OVERLAY_MODES = (ADD_DEVICE, MIXER, CLIP, DEVICE, SETUP, SCALE)
MODES = BASE_MODES + OVERLAY_MODES


class ModeManager:
    def __init__(self, initial: str = NOTE) -> None:
        if initial not in BASE_MODES:
            raise ValueError(f"unknown base mode: {initial}")
        self._base = initial
        self._overlay: str | None = None

    @property
    def current(self) -> str:
        return self._overlay or self._base

    @property
    def base(self) -> str:
        return self._base

    @property
    def overlay(self) -> str | None:
        return self._overlay

    def set(self, mode: str) -> str:
        if mode not in MODES:
            raise ValueError(f"unknown mode: {mode}")
        if mode in BASE_MODES:
            self._base = mode
            self._overlay = None
        else:
            self._overlay = mode
        return self.current

    def clear_overlay(self) -> str:
        self._overlay = None
        return self.current

    def toggle_overlay(self, mode: str) -> str:
        if mode not in OVERLAY_MODES:
            raise ValueError(f"not an overlay mode: {mode}")
        if self._overlay == mode:
            self._overlay = None
        else:
            self._overlay = mode
        return self.current

    @property
    def is_note(self) -> bool:
        return self.current == NOTE

    @property
    def is_session(self) -> bool:
        return self.current == SESSION

    def toggle(self) -> str:
        self._base = SESSION if self._base == NOTE else NOTE
        self._overlay = None
        return self.current
