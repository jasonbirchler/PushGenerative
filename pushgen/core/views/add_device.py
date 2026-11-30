"""Add Device view: pick an output port (or a new virtual port) and a device color.

The port list is the manager's unassigned host ports plus one virtual-port option.
Encoder 1 scrolls the list, encoder 2 cycles the color, and a lower-row button adds the
device to the next free slot and returns to Session mode.
"""

from __future__ import annotations

from ...config import DEVICE_COLORS
from ...ui.controls import TRACK_ENCODERS
from .base import View


class AddDeviceView(View):
    name = "add_device"

    def on_encoder(self, conductor, name: str, delta: int) -> bool:
        if name == TRACK_ENCODERS[0]:
            options = conductor.add_device_options()
            if not options:
                return False
            cursor = (conductor.add_device_cursor + delta) % len(options)
            if cursor == conductor.add_device_cursor:
                return False
            conductor.add_device_cursor = cursor
        elif name == TRACK_ENCODERS[1]:
            color = (conductor.add_device_color_index + delta) % len(DEVICE_COLORS)
            if color == conductor.add_device_color_index:
                return False
            conductor.add_device_color_index = color
        else:
            return False
        conductor.mark_changed()
        return True

    def pad_color(self, conductor, i: int, j: int) -> str:
        return "black"

    def header_cells(self, conductor) -> tuple:
        return ()

    def title(self, conductor) -> str:
        color = DEVICE_COLORS[conductor.add_device_color_index % len(DEVICE_COLORS)]
        return f"Add Device: {color}"

    def info_lines(self, conductor) -> tuple[str, ...]:
        return conductor.add_device_lines()
