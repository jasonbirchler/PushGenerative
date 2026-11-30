"""isobar-backed engine. Thin adapter: the UI stays engine-agnostic.

IsobarClock owns one named isobar track per sequencer lane. apply_launch(index, quantize)
moves a device to the state's active clip: lanes whose notes or output target changed
are relaunched on the boundary, lanes that stop are silenced on the boundary and removed
once it has passed. Unchanged lanes keep playing untouched, except on an explicit launch
request (restart=True), which re-schedules them so a pending launch follows the new
quantize.

Lane generation happens only in apply_launch (owner thread, on a state change). The
per-device loop span it produces is cached so the per-tick playhead read never rebuilds
sequences.
"""

from __future__ import annotations

import math

from ..config import NUM_STEPS, STEP_BEATS
from ..midi.output import output_for
from ..sequencers import get_sequencer
from .adapter import EngineAdapter
from .isobar_clock import IsobarClock

_EPS = 1e-9


def _span(lanes) -> int:
    """Longest lane span in sixteenth-note steps (rate division scales the span)."""
    return max((len(lane.notes) * lane.division for lane in lanes if lane.notes), default=0)


class IsobarEngine(EngineAdapter):
    def __init__(self, state=None, output=None, events=None) -> None:
        self.state = state
        self.output = output
        self.events = events
        self.tempo = 120
        self.clock: IsobarClock | None = None
        self.on_step = None
        # device index -> {lane key: (Lane, output target)} for lanes currently scheduled
        self._sounding: dict[int, dict[str, tuple[object, object]]] = {}
        # device index -> longest lane span (steps) of the clip the device is playing
        self._spans: dict[int, int] = {}
        self._retiring: dict[str, float] = {}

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
        self._spans.clear()
        if state is not None:
            self.tempo = state.tempo
            self._ensure_clock().set_tempo(self.tempo)
            for index in range(len(state.devices)):
                self.apply_launch(index, 0.0)

    def apply_launch(self, index: int, quantize: float = 0.0, restart: bool = False) -> None:
        clock = self._ensure_clock()
        device = self.state.device(index) if self.state is not None else None
        lanes = self._lanes_for(index)
        self._spans[index] = _span(lanes.values())
        target = output_for(self.output, device.port if device is not None else None)
        wanted = {key: (lane, target) for key, lane in lanes.items()} if target is not None else {}

        previous = self._sounding.get(index, {})
        boundary = self._boundary(clock.beat, quantize)
        for key in previous.keys() - wanted.keys():
            clock.stop_lane(key, quantize)
            self._retiring[key] = boundary
        for key, (lane, dest) in wanted.items():
            if not restart and previous.get(key) == (lane, dest):
                continue  # unchanged lane: keep it playing, no phase reset
            clock.launch(
                key,
                lane.notes,
                channel=lane.channel,
                quantize=quantize,
                step_beats=lane.step_beats,
                velocity=lane.velocity,
                output_device=dest,
            )
            self._retiring.pop(key, None)
        self._sounding[index] = wanted
        self._reap()

    def current_step(self):
        if self.clock is None or not self.clock.running:
            return None
        self._reap()
        loop = max([NUM_STEPS, *self._spans.values()])
        return int(self.clock.beat / STEP_BEATS) % loop

    def is_running(self) -> bool:
        return self.clock is not None and self.clock.running

    def start(self) -> None:
        self._ensure_clock().start()

    def stop(self) -> None:
        if self.clock is not None:
            self.clock.stop()

    def _ensure_clock(self) -> IsobarClock:
        if self.clock is None:
            self.clock = IsobarClock(self.tempo, self.output)
        return self.clock

    def _lanes_for(self, index: int) -> dict:
        """Lanes the device should play now, keyed by track name (empty when silent)."""
        if self.state is None:
            return {}
        device = self.state.device(index)
        if device is None:
            return {}
        clip = self.state.active_clip(device)
        if device.muted or clip is None:
            return {}
        lanes = get_sequencer(clip.sequencer).lanes(clip, device, self.state)
        return {f"{index}:{lane.name}": lane for lane in lanes}

    @staticmethod
    def _boundary(beat: float, quantize: float) -> float:
        if quantize <= 0:
            return beat
        return quantize * math.ceil(beat / quantize - _EPS)

    def _reap(self) -> None:
        if not self._retiring or self.clock is None:
            return
        for key, boundary in list(self._retiring.items()):
            if self.clock.beat + _EPS >= boundary:
                self.clock.remove(key)
                del self._retiring[key]
