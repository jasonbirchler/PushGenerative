"""Dependency-free fallback engine: a tiny deterministic scheduler thread.

Used by default for tests and dry-run, and as the fallback if isobar is not
installed. Implements Euclidean triggers with per-step probability and gate.
The scheduler thread never touches state or the UI: it emits MIDI to the output
device and posts StepAdvanced events to the shared queue.
"""

from __future__ import annotations

import random
import threading
import time

from ..config import GATE_SECONDS, NUM_STEPS
from ..core.events import StepAdvanced
from ..sequencers import get_sequencer
from .adapter import EngineAdapter


def euclidean(pulses: int, steps: int) -> list[int]:
    """Evenly distribute `pulses` over `steps` (Bresenham) -> list of 0/1."""
    if steps <= 0:
        return []
    pulses = max(0, min(pulses, steps))
    pattern: list[int] = []
    bucket = 0
    for _ in range(steps):
        bucket += pulses
        if bucket >= steps:
            bucket -= steps
            pattern.append(1)
        else:
            pattern.append(0)
    return pattern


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

    def _step_seconds(self) -> float:
        steps_per_beat = 4
        return (60.0 / self.tempo) / steps_per_beat

    def _run(self) -> None:
        step = 0
        next_time = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()
            if now < next_time:
                time.sleep(min(next_time - now, 0.005))
                continue
            self._step = step
            self._emit(step, now)
            if self.events is not None:
                self.events.put(StepAdvanced(step))
            if self.on_step is not None:
                try:
                    self.on_step(step)
                except Exception:
                    pass
            step = (step + 1) % max(1, NUM_STEPS)
            next_time += self._step_seconds()

    def _emit(self, step: int, now: float) -> None:
        if self.output is None or self.state is None:
            return
        self._release_due(now)
        for device in self.state.devices:
            clip = self.state.active_clip(device)
            if device.muted or clip is None:
                continue
            sequencer = get_sequencer(clip.sequencer)
            for out in sequencer.notes(clip, step, device, self._rng):
                self.output.note_on(note=out.note, velocity=out.velocity, channel=out.channel)
                self._gate_until.append((now + GATE_SECONDS, out.note, out.channel))

    def _release_due(self, now: float) -> None:
        if not self._gate_until:
            return
        still: list[tuple] = []
        for until, note, channel in self._gate_until:
            if until <= now:
                if self.output is not None:
                    self.output.note_off(note=note, channel=channel)
            else:
                still.append((until, note, channel))
        self._gate_until = still
