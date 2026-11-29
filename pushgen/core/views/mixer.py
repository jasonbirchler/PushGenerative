"""Mixer view: per-device volume as CC7, master encoder sends CC7 to every device.

Encoder N maps to device N (columns align with the lower-row buttons); the master
encoder adjusts the master volume (PRD Mixer). The eight header boxes show each device's
volume and color.
"""

from __future__ import annotations

from ...config import MAX_VOLUME, MIN_VOLUME, NUM_DEVICES
from ...ui.controls import MASTER_ENCODER, TRACK_ENCODERS
from ...ui.display_model import HeaderCell
from .base import View


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


class MixerView(View):
    name = "mixer"

    def on_encoder(self, conductor, name: str, delta: int) -> None:
        state = conductor.state
        if name in TRACK_ENCODERS:
            index = TRACK_ENCODERS.index(name)
            device = state.device(index)
            if device is None:
                return
            device.volume = _clamp(device.volume + delta, MIN_VOLUME, MAX_VOLUME)
            conductor.send_cc7(index, device.volume)
        elif name == MASTER_ENCODER:
            state.master_volume = _clamp(
                state.master_volume + delta, MIN_VOLUME, MAX_VOLUME
            )
            conductor.send_master_cc7(state.master_volume)
        else:
            return
        conductor.mark_changed()

    def header_cells(self, conductor) -> tuple[HeaderCell, ...]:
        cells = []
        for index in range(NUM_DEVICES):
            device = conductor.state.device(index)
            if device is None:
                cells.append(HeaderCell("", ""))
                continue
            cells.append(
                HeaderCell(
                    label=device.name[:6],
                    value=str(device.volume),
                    fill=device.volume,
                    color=device.color,
                )
            )
        return tuple(cells)

    def title(self, conductor) -> str:
        return "Mixer"

    def info_lines(self, conductor) -> tuple[str, ...]:
        state = conductor.state
        return (f"Master {state.master_volume}", f"Tempo {state.tempo}")
