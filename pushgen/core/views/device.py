"""Device view: edit the selected device's settings and CC parameters.

Encoder 1 changes the MIDI channel, encoder 2 cycles the device color, and encoders 3-8
adjust the device's CC parameters (M12). A device with a bundled Pencil Research mapping
sends those mapped CCs; a device without one falls back to generic CC numbers. The header
shows the eight parameters aligned with the eight track encoders.
"""

from __future__ import annotations

from ...config import (
    CC_VALUE_MAX,
    CC_VALUE_MIN,
    DEVICE_CC_COUNT,
    DEVICE_COLORS,
    MAX_CHANNEL,
    MIN_CHANNEL,
)
from ...midi.guide import device_params
from ...ui.controls import TRACK_ENCODERS
from ...ui.display_model import HeaderCell
from .base import View


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _cc_value(device, param) -> int:
    fallback = param.default if param.default is not None else CC_VALUE_MIN
    value = device.cc_values.get(param.cc, fallback)
    return _clamp(value, CC_VALUE_MIN, CC_VALUE_MAX)


class DeviceView(View):
    name = "device"

    def on_encoder(self, conductor, name: str, delta: int) -> None:
        device = conductor.cursor_device_obj()
        if device is None or name not in TRACK_ENCODERS:
            return
        index = TRACK_ENCODERS.index(name)
        if index == 0:
            device.channel = _clamp(device.channel + delta, MIN_CHANNEL, MAX_CHANNEL)
            conductor.mark_device(conductor.cursor_device)
            return
        if index == 1:
            current = (
                DEVICE_COLORS.index(device.color) if device.color in DEVICE_COLORS else 0
            )
            device.color = DEVICE_COLORS[(current + delta) % len(DEVICE_COLORS)]
            conductor.mark_changed()
            return
        params = device_params(device, DEVICE_CC_COUNT)
        param_index = index - 2
        if param_index >= len(params):
            return
        entry = params[param_index]
        value = _clamp(_cc_value(device, entry) + delta, CC_VALUE_MIN, CC_VALUE_MAX)
        device.cc_values[entry.cc] = value
        conductor.send_cc(conductor.cursor_device, entry.cc, value)
        conductor.mark_changed()

    def header_cells(self, conductor) -> tuple[HeaderCell, ...]:
        device = conductor.cursor_device_obj()
        if device is None:
            return ()
        cells = [
            HeaderCell("Chan", str(device.channel + 1)),
            HeaderCell("Color", device.color),
        ]
        for param in device_params(device, DEVICE_CC_COUNT)[:DEVICE_CC_COUNT]:
            value = _cc_value(device, param)
            cells.append(
                HeaderCell(param.name[:10], str(value), fill=value, color=device.color)
            )
        return tuple(cells)

    def title(self, conductor) -> str:
        return "Device"

    def info_lines(self, conductor) -> tuple[str, ...]:
        device = conductor.cursor_device_obj()
        if device is None:
            return ()
        port = "-" if device.port is None else str(device.port + 1)
        return (device.name[:16], f"Port {port}", f"Clips {len(device.clips)}")
