"""isobar-backed engine. Thin adapter: the UI stays engine-agnostic.

isobar owns the clock (Timeline) and emits events to the OutputDevice we hand
it (typically the 8-port FanoutOutputDevice). Patterns are rebuilt from state on
`load()`. Rebuilding while the timeline is playing stops the timeline first so
tracks are not double-scheduled.
"""

from __future__ import annotations

import isobar as iso

from ..config import NUM_STEPS, STEP_BEATS
from .adapter import EngineAdapter


class IsobarEngine(EngineAdapter):
    def __init__(self, state=None, output=None, events=None) -> None:
        self.state = state
        self.output = output
        self.events = events
        self.tempo = 120
        self.timeline = None
        self.on_step = None

    def set_output(self, output_device) -> None:
        self.output = output_device
        if self.timeline is not None:
            self.timeline.set_output_device(output_device)

    def set_tempo(self, bpm: float) -> None:
        self.tempo = max(1.0, float(bpm))
        if self.timeline is not None:
            self.timeline.set_tempo(self.tempo)

    def load(self, state) -> None:
        self.state = state
        if state is not None:
            self.tempo = state.tempo
        self._rebuild()

    def _rebuild(self) -> None:
        was_running = self.timeline is not None and self.timeline.is_running
        if was_running:
            self.timeline.stop()

        if self.timeline is None:
            self.timeline = iso.Timeline(self.tempo, output_device=self.output)
        else:
            self.timeline.clear()
            self.timeline.set_tempo(self.tempo)

        if self.state is not None:
            for device in self.state.devices:
                clip = self.state.active_clip(device)
                if device.muted or clip is None or not clip.steps:
                    continue
                notes = [s.note if s.on else None for s in clip.steps]
                pattern = iso.PLoop(iso.PSequence(notes))
                self.timeline.schedule(
                    {
                        "note": pattern,
                        "duration": STEP_BEATS,
                        "channel": device.channel,
                        "amplitude": iso.PSequence(
                            [s.velocity for s in clip.steps] or [100]
                        ),
                    }
                )

        if was_running:
            self.timeline.start()

    def current_step(self):
        if self.timeline is None or not self.timeline.is_running:
            return None
        try:
            return int(self.timeline.current_time / STEP_BEATS) % max(1, NUM_STEPS)
        except Exception:
            return None

    def start(self) -> None:
        if self.timeline is None:
            self._rebuild()
        if not self.timeline.is_running:
            self.timeline.start()

    def stop(self) -> None:
        if self.timeline is not None and self.timeline.is_running:
            self.timeline.stop()
