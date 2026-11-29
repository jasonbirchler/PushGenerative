"""isobar-backed engine. Thin adapter: the UI stays engine-agnostic.

The clock (IsobarClock) owns one named isobar track per sequencer lane. `load()` syncs
the tracks to the state: lanes are launched or replaced, lanes that no longer exist are
removed, and muted or clip-less devices are silenced.
"""

from __future__ import annotations

from ..config import NUM_STEPS, STEP_BEATS
from ..sequencers import get_sequencer
from .adapter import EngineAdapter
from .isobar_clock import IsobarClock


class IsobarEngine(EngineAdapter):
    def __init__(self, state=None, output=None, events=None) -> None:
        self.state = state
        self.output = output
        self.events = events
        self.tempo = 120
        self.clock: IsobarClock | None = None
        self.on_step = None

    @property
    def timeline(self):
        return self.clock.timeline if self.clock is not None else None

    def set_output(self, output_device) -> None:
        self.output = output_device
        if self.clock is not None:
            self.clock.set_output(output_device)

    def set_tempo(self, bpm: float) -> None:
        self.tempo = max(1.0, float(bpm))
        if self.clock is not None:
            self.clock.set_tempo(self.tempo)

    def load(self, state) -> None:
        self.state = state
        if state is not None:
            self.tempo = state.tempo
        self._sync()

    def _ensure_clock(self) -> IsobarClock:
        if self.clock is None:
            self.clock = IsobarClock(self.tempo, self.output)
        return self.clock

    def _sync(self) -> None:
        clock = self._ensure_clock()
        clock.set_tempo(self.tempo)
        wanted: set[str] = set()
        if self.state is not None:
            for index, device in enumerate(self.state.devices):
                clip = self.state.active_clip(device)
                if device.muted or clip is None:
                    continue
                for lane in get_sequencer(clip.sequencer).lanes(clip, device, self.state):
                    key = f"{index}:{lane.name}"
                    wanted.add(key)
                    clock.launch(
                        key,
                        lane.notes,
                        channel=lane.channel,
                        step_beats=lane.step_beats,
                        velocity=lane.velocity,
                    )
        for key in clock.keys() - wanted:
            clock.remove(key)

    def current_step(self):
        if self.clock is None or not self.clock.running:
            return None
        try:
            return int(self.clock.beat / STEP_BEATS) % max(1, NUM_STEPS)
        except Exception:
            return None

    def start(self) -> None:
        self._ensure_clock().start()

    def stop(self) -> None:
        if self.clock is not None:
            self.clock.stop()
