"""isobar-backed engine. Thin adapter: the UI stays engine-agnostic.

IsobarClock owns one named isobar track per sequencer lane. apply_launch(index, quantize)
moves a device to the state's active clip: lanes that continue are relaunched on the
boundary, lanes that stop are silenced on the boundary and removed once it has passed.
"""

from __future__ import annotations

import math

from ..config import STEP_BEATS
from ..midi.output import output_for
from ..sequencers import get_sequencer
from .adapter import EngineAdapter
from .isobar_clock import IsobarClock
from .loop import active_loop_steps

_EPS = 1e-9


class IsobarEngine(EngineAdapter):
    def __init__(self, state=None, output=None, events=None) -> None:
        self.state = state
        self.output = output
        self.events = events
        self.tempo = 120
        self.clock: IsobarClock | None = None
        self.on_step = None
        self._sounding: dict[int, dict] = {}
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
        if state is not None:
            self.tempo = state.tempo
            self._ensure_clock().set_tempo(self.tempo)
            for index in range(len(state.devices)):
                self.apply_launch(index, 0.0)

    def apply_launch(self, index: int, quantize: float = 0.0) -> None:
        clock = self._ensure_clock()
        device = self.state.device(index) if self.state is not None else None
        target = output_for(self.output, device.port if device is not None else None)
        wanted = self._lanes_for(index) if target is not None else {}
        previous = self._sounding.get(index, {})
        boundary = self._boundary(clock.beat, quantize)
        for key in previous.keys() - wanted.keys():
            clock.stop_lane(key, quantize)
            self._retiring[key] = boundary
        for key, lane in wanted.items():
            clock.launch(
                key,
                lane.notes,
                channel=lane.channel,
                quantize=quantize,
                step_beats=lane.step_beats,
                velocity=lane.velocity,
                output_device=target,
            )
            self._retiring.pop(key, None)
        self._sounding[index] = wanted
        self._reap()

    def current_step(self):
        if self.clock is None or not self.clock.running:
            return None
        try:
            return int(self.clock.beat / STEP_BEATS) % active_loop_steps(self.state)
        except Exception:
            return None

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
        clock = self._ensure_clock()
        for key, boundary in list(self._retiring.items()):
            if clock.beat + _EPS >= boundary:
                clock.remove(key)
                del self._retiring[key]
