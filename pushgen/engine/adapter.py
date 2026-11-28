"""Engine adapter contract. The UI depends on this, never on a concrete engine.

The engine owns the clock and emits MIDI events to an OutputDevice. It never
touches Push transport or the UI. Cross-thread notifications (step advances) go
through the shared event queue; `on_step` is an optional synchronous hook used
only by tests.
"""

from __future__ import annotations

from collections.abc import Callable


class EngineAdapter:
    on_step: Callable[[int], None] | None = None

    def start(self) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def set_tempo(self, bpm: float) -> None:
        raise NotImplementedError

    def set_output(self, output_device) -> None:
        raise NotImplementedError

    def load(self, state) -> None:
        raise NotImplementedError

    def current_step(self) -> int | None:
        """Best-effort playhead read for the owner thread; None if unknown."""
        return None
