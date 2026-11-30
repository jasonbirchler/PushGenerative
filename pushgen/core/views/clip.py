"""Clip view: edit the focused (cursor) clip's parameters with the track encoders.

The clip's sequencer type decides the parameter map; the Euclid mapping is shown in the
header value boxes (pulses, steps, rate, swing, ...). Pads are not used here, so the pad
grid stays dark (the PRD Clip view is an encoder page).
"""

from __future__ import annotations

from .base import View
from .note import NoteView


class ClipView(View):
    name = "clip"

    def __init__(self) -> None:
        self._editor = NoteView()

    def on_encoder(self, conductor, name: str, delta: int) -> bool:
        return self._editor.on_encoder(conductor, name, delta)

    def title(self, conductor) -> str:
        return "Clip"
