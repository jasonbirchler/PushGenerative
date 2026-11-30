"""Shared hardware-free test doubles.

RecordingEngine implements the EngineAdapter contract without a thread or a clock: it
records every launch request so conductor tests assert on intent, and tests drive time
explicitly. Use it wherever a test needs an engine that the conductor can talk to.
"""

from __future__ import annotations

import time

from pushgen.engine.adapter import EngineAdapter
from pushgen.midi.output import DummyOutputDevice


def wait_until(predicate, timeout: float = 5.0) -> bool:
    """Poll for an observable event (bounded). Prefer this to a fixed sleep."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def tick_to(engine, beat: float) -> None:
    """Advance an isobar engine's clock deterministically to ``beat`` (no thread)."""
    while engine.clock.beat + 1e-9 < beat:
        engine.clock.tick()


class RecordingEngine(EngineAdapter):
    def __init__(self, state=None, output=None, events=None) -> None:
        self.state = state
        self.output = output if output is not None else DummyOutputDevice()
        self.events = events
        self.tempo = 120
        self.launches: list[tuple[int, float]] = []
        self.restarts: list[int] = []
        self.step: int | None = None  # playhead returned by current_step()
        self._running = False

    def load(self, state) -> None:
        self.state = state

    def start(self) -> None:
        self._running = True

    def stop(self) -> None:
        self._running = False

    def is_running(self) -> bool:
        return self._running

    def set_tempo(self, bpm: float) -> None:
        self.tempo = bpm

    def set_output(self, output_device) -> None:
        self.output = output_device

    def apply_launch(self, index: int, quantize: float = 0.0, restart: bool = False) -> None:
        self.launches.append((index, quantize))
        if restart:
            self.restarts.append(index)

    def current_step(self) -> int | None:
        return self.step
