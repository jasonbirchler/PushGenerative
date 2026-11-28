"""Conductor: the UI-owner component.

Ties queued intents <-> state <-> engine, and drives diffed display refresh.
It is the only component allowed to mutate state and call `push.*`; input
callbacks and the engine only enqueue events. Never blocks on the scheduler:
frames may be dropped, ticks may not.
"""

from __future__ import annotations

from ..config import GRID, MAX_TEMPO, MIN_TEMPO, PALETTE
from ..core.events import (
    ButtonPressed,
    EncoderRotated,
    Event,
    PadPressed,
    PadReleased,
    StepAdvanced,
    drain_into,
)
from ..engine.adapter import EngineAdapter
from ..transport import NullTransport
from ..ui.modes import NOTE, SESSION, ModeManager
from ..ui.render import Renderer

MUTED_COLOR = "dim"

# Physical Push 2 button names (from the official Push 2 map).
BUTTON_NOTE = "Note"
BUTTON_SESSION = "Session"
BUTTON_PLAY = "Play"
BUTTON_STOP = "Stop"

TEMPO_ENCODER = "Tempo Encoder"


class Conductor:
    def __init__(
        self,
        state,
        engine: EngineAdapter,
        renderer: Renderer,
        transport=None,
        modes: ModeManager | None = None,
    ) -> None:
        self.state = state
        self.engine = engine
        self.renderer = renderer
        self.transport = transport or NullTransport()
        self.modes = modes or ModeManager()

        self.playhead: int | None = None
        self.frames_dropped = 0

        self._dirty = True
        self._needs_reload = False
        self._last_pads = [[None] * GRID for _ in range(GRID)]

    # -- queue / intents ----------------------------------------------------

    def drain(self, events) -> int:
        """Apply all queued intents on the owner thread, then rebuild once."""
        count = drain_into(events, self.handle)
        if self._needs_reload:
            self._needs_reload = False
            self.engine.load(self.state)
        return count

    def handle(self, event: Event) -> None:
        if isinstance(event, PadPressed):
            self.on_pad(event.i, event.j, event.velocity)
        elif isinstance(event, PadReleased):
            pass  # reserved: note preview / aftertouch gestures
        elif isinstance(event, ButtonPressed):
            self.on_button(event.name)
        elif isinstance(event, EncoderRotated):
            self.on_encoder(event.name, event.delta)
        elif isinstance(event, StepAdvanced):
            self.set_playhead(event.step)

    def on_pad(self, i: int, j: int, velocity: int) -> None:
        if not (0 <= i < GRID and 0 <= j < GRID):
            return
        if i >= len(self.state.tracks):
            return
        track = self.state.tracks[i]

        if self.modes.current == SESSION:
            track.muted = not track.muted
        elif j < len(track.steps):
            track.steps[j].on = not track.steps[j].on
        else:
            return

        self._needs_reload = True
        self._dirty = True

    def on_button(self, name: str) -> None:
        if name == BUTTON_NOTE:
            self.modes.set(NOTE)
        elif name == BUTTON_SESSION:
            self.modes.set(SESSION)
        elif name == BUTTON_PLAY:
            self.engine.start()
        elif name == BUTTON_STOP:
            self.engine.stop()
        else:
            return
        self._dirty = True

    def on_encoder(self, name: str, delta: int) -> None:
        if name != TEMPO_ENCODER:
            return
        tempo = max(MIN_TEMPO, min(MAX_TEMPO, self.state.tempo + delta))
        if tempo == self.state.tempo:
            return
        self.state.tempo = tempo
        self.engine.set_tempo(tempo)
        self._dirty = True

    def set_playhead(self, step: int) -> None:
        if step == self.playhead:
            return
        self.playhead = step
        self._dirty = True

    # -- rendering ----------------------------------------------------------

    def pad_color_name(self, i: int, j: int) -> str:
        if i >= len(self.state.tracks):
            return "black"
        track = self.state.tracks[i]
        if j >= len(track.steps) or not track.steps[j].on:
            return "black"
        if track.muted:
            return MUTED_COLOR
        return track.color

    def colors(self):
        return [
            [PALETTE[self.pad_color_name(i, j)] for j in range(GRID)]
            for i in range(GRID)
        ]

    def refresh(self) -> bool:
        """Render/push at most one frame per tick. Returns True if a frame went out."""
        step = self.engine.current_step()
        if step is not None:
            self.set_playhead(step)
        if not self._dirty:
            return False

        colors = self.colors()
        for i in range(GRID):
            for j in range(GRID):
                name = self.pad_color_name(i, j)
                if name != self._last_pads[i][j]:
                    self.transport.set_pad_color(i, j, name)
                    self._last_pads[i][j] = name

        frame = self.renderer.render(colors, self.playhead)
        if self.renderer.changed:
            self.transport.display(frame)
            pushed = True
        else:
            self.frames_dropped += 1
            pushed = False

        self._dirty = False
        return pushed

    def stop(self) -> None:
        self.engine.stop()
        all_notes_off = getattr(self.engine.output, "all_notes_off", None)
        if callable(all_notes_off):
            all_notes_off()
