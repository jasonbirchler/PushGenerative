"""Input routing: Push callbacks -> intent events on the shared queue.

Runs on push2-python's callback thread. No sequencer logic, no state access:
translate and enqueue only. The owner thread drains and applies the intents.
"""

from __future__ import annotations

from ..core.events import (
    ButtonPressed,
    ButtonReleased,
    EncoderRotated,
    Event,
    PadPressed,
    PadReleased,
)


class InputRouter:
    def __init__(self, events) -> None:
        self.events = events

    def _put(self, event: Event) -> None:
        self.events.put(event)

    def pad_pressed(self, pad_ij: tuple[int, int], velocity: int) -> None:
        i, j = pad_ij
        self._put(PadPressed(i, j, velocity))

    def pad_released(self, pad_ij: tuple[int, int]) -> None:
        i, j = pad_ij
        self._put(PadReleased(i, j))

    def button_pressed(self, name: str) -> None:
        self._put(ButtonPressed(name))

    def button_released(self, name: str) -> None:
        self._put(ButtonReleased(name))

    def encoder_rotated(self, name: str, delta: int) -> None:
        self._put(EncoderRotated(name, delta))
