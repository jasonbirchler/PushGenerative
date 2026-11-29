"""Mode manager: Note (edit) vs Session (perform). Modes swap layout/intent map.

Modes own no state; they decide how pad/encoder intents are interpreted and what
the scene shows. State lives in ProjectState and is mutated by the conductor.
"""

from __future__ import annotations

NOTE = "note"
SESSION = "session"
ADD_DEVICE = "add_device"

MODES = (NOTE, SESSION, ADD_DEVICE)


class ModeManager:
    def __init__(self, initial: str = NOTE) -> None:
        if initial not in MODES:
            raise ValueError(f"unknown mode: {initial}")
        self.current = initial

    @property
    def is_note(self) -> bool:
        return self.current == NOTE

    @property
    def is_session(self) -> bool:
        return self.current == SESSION

    def set(self, mode: str) -> str:
        if mode not in MODES:
            raise ValueError(f"unknown mode: {mode}")
        self.current = mode
        return self.current

    def toggle(self) -> str:
        self.current = SESSION if self.current == NOTE else NOTE
        return self.current
