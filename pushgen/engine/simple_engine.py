"""Deprecated comparison engine; scheduled for removal after M14 passes (M15).

The production engine is IsobarEngine. This lightweight thread exists only to compare
sequencer output during the hardware-acceptance window; it is not the default, does not
implement quantized clip launches, and must not receive new features. The scheduler thread
only emits MIDI and enqueues StepAdvanced events; it never mutates state or calls the UI.
"""

from __future__ import annotations

import random
import threading
import time

from ..config import GATE_SECONDS
from ..core.events import StepAdvanced
from ..midi.output import output_for
from ..sequencers import get_sequencer
from ..sequencers.euclid import euclidean
from .adapter import EngineAdapter
from .loop import active_loop_steps

__all__ = ["SimpleEngine", "euclidean"]


class SimpleEngine(EngineAdapter):
    def __init__(self, state=None, output=None, seed: int = 0, events=None) -> None:
        self.state = state
        self.output = output
        self.tempo = 120
        self.seed = seed
        self.events = events
        self._rng = random.Random(seed)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._gate_until: list[tuple] = []
        self._step = 0
        self.on_step = None

    def set_output(self, output_device) -> None:
        self.output = output_device

    def set_tempo(self, bpm: float) -> None:
        self.tempo = max(1.0, float(bpm))

    def load(self, state) -> None:
        self.state = state
        if state is not None:
            self.tempo = state.tempo

    def current_step(self) -> int | None:
        return self._step

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="pushgen-engine", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.0)

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _step_seconds(self) -> float:
        steps_per_beat = 4
        return (60.0 / self.tempo) / steps_per_beat

    def _run(self) -> None:
        tick = 0
        next_time = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()
            if now < next_time:
                time.sleep(min(next_time - now, 0.005))
                continue
            # Emit against an unbounded tick so lanes longer than NUM_STEPS play in
            # full; wrap only the reported playhead to the active loop length.
            self._emit(tick, now)
            self._step = tick % active_loop_steps(self.state)
            if self.events is not None:
                self.events.put(StepAdvanced(self._step))
            if self.on_step is not None:
                try:
                    self.on_step(self._step)
                except Exception:
                    pass
            tick += 1
            next_time += self._step_seconds()

    def _emit(self, step: int, now: float) -> None:
        if self.output is None or self.state is None:
            return
        self._release_due(now)
        for device in self.state.devices:
            clip = self.state.active_clip(device)
            if device.muted or clip is None:
                continue
            target = output_for(self.output, device.port)
            if target is None:
                continue
            sequencer = get_sequencer(clip.sequencer)
            for out in sequencer.notes(clip, step, device, self.state, self._rng):
                target.note_on(note=out.note, velocity=out.velocity, channel=out.channel)
                self._gate_until.append(
                    (now + GATE_SECONDS, out.note, out.channel, target)
                )

    def _release_due(self, now: float) -> None:
        if not self._gate_until:
            return
        still: list[tuple] = []
        for until, note, channel, target in self._gate_until:
            if until <= now:
                target.note_off(note=note, channel=channel)
            else:
                still.append((until, note, channel, target))
        self._gate_until = still
