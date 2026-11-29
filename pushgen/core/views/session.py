from __future__ import annotations

from .base import View


class SessionView(View):
    name = "session"

    def on_pad(self, conductor, i: int, j: int, velocity: int) -> None:
        device = conductor.state.device(i)
        if device is None:
            return
        device.muted = not device.muted
        conductor.mark_changed(reload_engine=True)
