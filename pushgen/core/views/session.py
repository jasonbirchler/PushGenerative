from __future__ import annotations

from .base import View


class SessionView(View):
    name = "session"

    # Push pad coordinates are (row i, column j): i=0 is the top row, j=0 the
    # left column. Per the PRD each device is a *column* of clips stacked down
    # the rows, so the device is the column (j) and the clip row is (i).
    def on_pad(self, conductor, i: int, j: int, velocity: int) -> None:
        device = conductor.state.device(j)
        if device is None:
            return
        conductor.set_cursor(j, i)
        if device.clip_at(i) is None:
            return
        if device.active_row == i:
            conductor.stop_device(j)
        else:
            conductor.launch(j, i)

    def pad_color(self, conductor, i: int, j: int) -> str:
        device = conductor.state.device(j)
        if device is None or device.clip_at(i) is None:
            return "black"
        if device.active_row == i:
            return device.color
        return "dim"
