from __future__ import annotations

from .base import View


class NoteView(View):
    name = "note"

    def on_pad(self, conductor, i: int, j: int, velocity: int) -> None:
        device = conductor.state.device(i)
        if device is None:
            return
        clip = conductor.state.active_clip(device)
        if clip is None or j >= len(clip.steps):
            return
        clip.steps[j].on = not clip.steps[j].on
        conductor.mark_changed(reload_engine=True)
