from __future__ import annotations

from .base import View


class SessionView(View):
    name = "session"

    def on_pad(self, conductor, i: int, j: int, velocity: int) -> None:
        device = conductor.state.device(i)
        if device is None:
            return
        conductor.set_cursor(i, j)
        if device.clip_at(j) is None:
            return
        if device.active_row == j:
            conductor.stop_device(i)
        else:
            conductor.launch(i, j)

    def pad_color(self, conductor, i: int, j: int) -> str:
        device = conductor.state.device(i)
        if device is None or device.clip_at(j) is None:
            return "black"
        if device.active_row == j:
            return device.color
        return "dim"
