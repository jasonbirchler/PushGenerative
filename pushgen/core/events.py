"""Thread-safe event/intent queue shared by the Push callbacks and engine.

Producers (rtmidi callbacks, engine scheduler thread) only enqueue; the UI-owner
thread drains the queue and is the only place state and Push output are mutated.
"""

from __future__ import annotations

import queue
import time
from dataclasses import dataclass, field


class Event:
    """Base class for everything that crosses a thread boundary."""


@dataclass(frozen=True)
class PadPressed(Event):
    i: int
    j: int
    velocity: int


@dataclass(frozen=True)
class PadReleased(Event):
    i: int
    j: int


@dataclass(frozen=True)
class ButtonPressed(Event):
    name: str
    at: float = field(default_factory=time.monotonic, compare=False)


@dataclass(frozen=True)
class ButtonReleased(Event):
    name: str
    at: float = field(default_factory=time.monotonic, compare=False)


@dataclass(frozen=True)
class EncoderRotated(Event):
    name: str
    delta: int


@dataclass(frozen=True)
class StepAdvanced(Event):
    step: int


def make_queue() -> queue.SimpleQueue[Event]:
    """Unbounded, C-backed queue: producers only put(), the owner thread only drains."""
    return queue.SimpleQueue()


def drain_into(q: queue.SimpleQueue[Event], handler) -> int:
    """Pop everything currently queued, calling ``handler`` for each event."""
    count = 0
    while True:
        try:
            event: Event | None = q.get_nowait()
        except queue.Empty:
            return count
        handler(event)
        count += 1
