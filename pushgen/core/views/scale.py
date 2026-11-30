"""Scale view: set the project root and scale.

Encoder 1 changes the root pitch class, encoder 2 cycles the scale. Every change calls
``conductor.set_scale`` so all playing clips are re-quantized to the new scale on the next
boundary (no stuck notes; the engine releases the outgoing lanes).
"""

from __future__ import annotations

from ...config import SCALES
from ...ui.controls import TRACK_ENCODERS
from ...ui.display_model import HeaderCell
from .base import View

_NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


class ScaleView(View):
    name = "scale"

    def on_encoder(self, conductor, name: str, delta: int) -> bool:
        state = conductor.state
        if name == TRACK_ENCODERS[0]:
            root = (state.root + delta) % 12
            if root == state.root:
                return False
            conductor.set_scale(root, state.scale)
            return True
        if name == TRACK_ENCODERS[1]:
            keys = list(SCALES)
            index = keys.index(state.scale) if state.scale in SCALES else 0
            scale_name = keys[(index + delta) % len(keys)]
            if scale_name == state.scale:
                return False
            conductor.set_scale(state.root, scale_name)
            return True
        return False

    def header_cells(self, conductor) -> tuple[HeaderCell, ...]:
        state = conductor.state
        root = state.root % 12
        return (
            HeaderCell("Root", _NOTE_NAMES[root], fill=int(127 * root / 11)),
            HeaderCell("Scale", state.scale.title()),
        )

    def title(self, conductor) -> str:
        return "Scale"
