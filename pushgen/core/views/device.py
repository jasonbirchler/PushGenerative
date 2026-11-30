"""Device view: edit the selected device's channel and color.

Encoder 1 changes the MIDI channel (1-16 shown, stored 0-15); encoder 2 cycles the
device color. A channel change re-launches the device's lanes so the isobar tracks pick
up the new channel. The header shows the device's current settings.
"""

from __future__ import annotations

from ...config import DEVICE_COLORS, MAX_CHANNEL, MIN_CHANNEL
from ...ui.controls import TRACK_ENCODERS
from ...ui.display_model import HeaderCell
from .base import View


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


class DeviceView(View):
    name = "device"

    def on_encoder(self, conductor, name: str, delta: int) -> bool:
        device = conductor.cursor_device_obj()
        if device is None:
            return False
        if name == TRACK_ENCODERS[0]:
            channel = _clamp(device.channel + delta, MIN_CHANNEL, MAX_CHANNEL)
            if channel == device.channel:
                return False  # clamped at a bound: no relaunch
            device.channel = channel
            conductor.mark_device(conductor.cursor_device, pads=False)
            return True
        if name == TRACK_ENCODERS[1]:
            index = (
                DEVICE_COLORS.index(device.color) if device.color in DEVICE_COLORS else 0
            )
            color = DEVICE_COLORS[(index + delta) % len(DEVICE_COLORS)]
            if color == device.color:
                return False
            device.color = color
            conductor.mark_changed(buttons=True)
            return True
        return False

    def header_cells(self, conductor) -> tuple[HeaderCell, ...]:
        device = conductor.cursor_device_obj()
        if device is None:
            return ()
        clip = conductor.state.active_clip(device)
        return (
            HeaderCell("Name", device.name[:8]),
            HeaderCell("Chan", str(device.channel + 1)),
            HeaderCell("Color", device.color),
            HeaderCell("Port", "-" if device.port is None else str(device.port + 1)),
            HeaderCell("Mute", "On" if device.muted else "Off"),
            HeaderCell("Clips", str(len(device.clips))),
            HeaderCell("Play", "-" if device.active_row is None else str(device.active_row)),
            HeaderCell("Seq", clip.sequencer.title() if clip is not None else "-"),
        )

    def title(self, conductor) -> str:
        return "Device"
