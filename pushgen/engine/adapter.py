"""Engine adapter contract. The UI depends on this, never on a concrete engine.

The engine owns the clock and emits MIDI to an OutputDevice. It never touches Push
transport or the UI. Cross-thread notifications (step advances) go through the shared
event queue; `on_step` is an optional synchronous hook used only by tests.

The state is the source of truth for what should play (device.active_row). After the
state changes, the conductor calls apply_launch(index, quantize) so the engine can apply
the change on the next quantize boundary (quantize in beats; 0 means immediately).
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

    def apply_launch(self, index: int, quantize: float = 0.0, restart: bool = False) -> None:
        """Bring device ``index`` in line with the state.

        ``restart=True`` is an explicit launch request: every lane of the device is
        re-scheduled on the boundary, even if unchanged (a pending launch is re-quantized
        this way). ``restart=False`` is a state sync: only changed lanes are relaunched.
        """
        return None

    def current_step(self) -> int | None:
        """Best-effort playhead read for the owner thread; None if unknown."""
        return None

    def is_running(self) -> bool:
        """Whether the clock is running (drives the Play/Stop button LEDs)."""
        return False
