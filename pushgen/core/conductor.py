"""Conductor: the UI-owner component.

Ties queued intents <-> state <-> engine, and drives diffed display refresh.
It is the only component allowed to mutate state and call `push.*`; input callbacks
and the engine only enqueue events. Never blocks on the scheduler: frames may be
dropped, ticks may not. Pad and encoder intents are interpreted by the view registered
for the current mode (pushgen.core.views).

The cursor (device, row) is the clip the user is focused on: Session pads move it,
lower-row buttons change its device, and Note mode edits it.
"""

from __future__ import annotations

from ..config import (
    DEFAULT_LAUNCH_QUANTIZE_BEATS,
    DEVICE_COLORS,
    GRID,
    MAX_TEMPO,
    MIN_TEMPO,
    NUM_DEVICES,
    PALETTE,
    QUANTIZE_BEATS,
)
from ..core.events import (
    ButtonPressed,
    EncoderRotated,
    Event,
    PadPressed,
    PadReleased,
    StepAdvanced,
    drain_into,
)
from ..core.state import Clip, Device, default_euclid_params
from ..core.views import view_for
from ..engine.adapter import EngineAdapter
from ..midi.output import virtual_port_name
from ..transport import NullTransport
from ..ui.controls import (
    ADD_DEVICE_BUTTON,
    LOWER_ROW_BUTTONS,
    NEW_BUTTON,
    NOTE_BUTTON,
    PLAY_BUTTON,
    QUANTIZE_BUTTONS,
    SESSION_BUTTON,
    STOP_BUTTON,
    TEMPO_ENCODER,
)
from ..ui.display_model import build_display_model
from ..ui.modes import ADD_DEVICE, NOTE, SESSION, ModeManager
from ..ui.render import Renderer


class Conductor:
    def __init__(
        self,
        state,
        engine: EngineAdapter,
        renderer: Renderer,
        transport=None,
        modes: ModeManager | None = None,
        midi_manager=None,
    ) -> None:
        self.state = state
        self.engine = engine
        self.renderer = renderer
        self.transport = transport or NullTransport()
        self.modes = modes or ModeManager()
        self.midi_manager = midi_manager

        self.playhead: int | None = None
        self.frames_dropped = 0
        self.cursor_device = 0
        self.cursor_row = 0
        self.add_device_cursor = 0
        self.add_device_color_index = 0

        self._dirty = True
        self._dirty_devices: set[int] = set()
        self._last_pads = [[None] * GRID for _ in range(GRID)]

    def drain(self, events) -> int:
        """Apply queued intents, then sync each edited device once."""
        count = drain_into(events, self.handle)
        for index in sorted(self._dirty_devices):
            self.engine.apply_launch(index, 0.0)
        self._dirty_devices.clear()
        return count

    def handle(self, event: Event) -> None:
        if isinstance(event, PadPressed):
            self.on_pad(event.i, event.j, event.velocity)
        elif isinstance(event, PadReleased):
            pass
        elif isinstance(event, ButtonPressed):
            self.on_button(event.name)
        elif isinstance(event, EncoderRotated):
            self.on_encoder(event.name, event.delta)
        elif isinstance(event, StepAdvanced):
            self.set_playhead(event.step)

    def mark_changed(self) -> None:
        self._dirty = True

    def mark_device(self, index: int) -> None:
        self._dirty_devices.add(index)
        self._dirty = True

    def set_cursor(self, device: int, row: int) -> None:
        self.cursor_device = device
        self.cursor_row = row
        self._dirty = True

    def cursor_device_obj(self):
        return self.state.device(self.cursor_device)

    def cursor_clip(self) -> Clip | None:
        device = self.cursor_device_obj()
        if device is None:
            return None
        return device.clip_at(self.cursor_row)

    def launch(self, index: int, row: int, quantize: float = DEFAULT_LAUNCH_QUANTIZE_BEATS) -> None:
        device = self.state.device(index)
        if device is None or device.clip_at(row) is None:
            return
        device.active_row = row
        self.engine.apply_launch(index, quantize)
        self._dirty = True

    def stop_device(self, index: int, quantize: float = DEFAULT_LAUNCH_QUANTIZE_BEATS) -> None:
        device = self.state.device(index)
        if device is None or device.active_row is None:
            return
        device.active_row = None
        self.engine.apply_launch(index, quantize)
        self._dirty = True

    def launch_row(self, row: int, quantize: float) -> None:
        for index, device in enumerate(self.state.devices):
            if device.clip_at(row) is not None:
                self.launch(index, row, quantize)

    def add_clip(self) -> None:
        device = self.cursor_device_obj()
        if device is None:
            return
        row = device.next_free_row()
        if row is None:
            return
        device.clips.append(
            Clip(col=self.cursor_device, row=row, params=default_euclid_params())
        )
        self.cursor_row = row
        self._dirty = True

    def on_pad(self, i: int, j: int, velocity: int) -> None:
        if not (0 <= i < GRID and 0 <= j < GRID):
            return
        view_for(self.modes.current).on_pad(self, i, j, velocity)

    def next_free_slot(self) -> int | None:
        used = {device.port for device in self.state.devices if device.port is not None}
        for index in range(NUM_DEVICES):
            if index not in used:
                return index
        return None

    def add_device_options(self) -> list[str]:
        """Unassigned host ports plus one virtual-port option (when a slot is free)."""
        options = list(self.midi_manager.port_options()) if self.midi_manager else []
        slot = self.next_free_slot()
        if slot is not None:
            options.append(f"Virtual: {virtual_port_name(slot)}")
        return options

    def confirm_add_device(self) -> None:
        options = self.add_device_options()
        slot = self.next_free_slot()
        if not options or slot is None:
            return
        self.add_device_cursor = max(0, min(self.add_device_cursor, len(options) - 1))
        choice = options[self.add_device_cursor]
        virtual = choice.startswith("Virtual: ")
        port_name = choice.removeprefix("Virtual: ") if virtual else choice
        color = DEVICE_COLORS[self.add_device_color_index % len(DEVICE_COLORS)]
        device = Device(
            name=port_name,
            color=color,
            channel=slot,
            port=slot,
        )
        self.state.devices.append(device)
        if self.midi_manager is not None:
            if not virtual:
                self.midi_manager.release_name(port_name, keep_slot=slot)
            self.midi_manager.assign(slot, port_name, virtual=virtual)
        self.cursor_device = len(self.state.devices) - 1
        self.cursor_row = 0
        self.modes.set(SESSION)
        self._dirty = True

    def add_device_lines(self) -> tuple[str, ...]:
        options = self.add_device_options()
        if not options:
            return ("No MIDI ports available",)
        cursor = max(0, min(self.add_device_cursor, len(options) - 1))
        window = 4
        start = max(0, min(cursor - 1, len(options) - window))
        lines = [
            f"{'>' if index == cursor else ' '} {options[index]}"
            for index in range(start, min(len(options), start + window))
        ]
        return tuple(lines)

    def on_button(self, name: str) -> None:
        if name == NOTE_BUTTON:
            self.modes.set(NOTE)
        elif name == SESSION_BUTTON:
            self.modes.set(SESSION)
        elif name == ADD_DEVICE_BUTTON:
            if len(self.state.devices) >= NUM_DEVICES:
                return
            self.modes.set(ADD_DEVICE)
            self.add_device_cursor = 0
            self.add_device_color_index = 0
        elif name == PLAY_BUTTON:
            self.engine.start()
        elif name == STOP_BUTTON:
            self.engine.stop()
        elif name in LOWER_ROW_BUTTONS:
            if self.modes.current == ADD_DEVICE:
                self.confirm_add_device()
            else:
                self.cursor_device = LOWER_ROW_BUTTONS.index(name)
        elif name in QUANTIZE_BUTTONS:
            self.launch_row(self.cursor_row, QUANTIZE_BEATS[name])
        elif name == NEW_BUTTON and self.modes.current == NOTE:
            self.add_clip()
        else:
            return
        self._dirty = True

    def on_encoder(self, name: str, delta: int) -> None:
        if name == TEMPO_ENCODER:
            tempo = max(MIN_TEMPO, min(MAX_TEMPO, self.state.tempo + delta))
            if tempo == self.state.tempo:
                return
            self.state.tempo = tempo
            self.engine.set_tempo(tempo)
            self._dirty = True
            return
        view_for(self.modes.current).on_encoder(self, name, delta)
        self._dirty = True

    def set_playhead(self, step: int) -> None:
        if step == self.playhead:
            return
        self.playhead = step
        self._dirty = True

    def pad_color_name(self, i: int, j: int) -> str:
        return view_for(self.modes.current).pad_color(self, i, j)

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

        for i in range(GRID):
            for j in range(GRID):
                name = self.pad_color_name(i, j)
                if name != self._last_pads[i][j]:
                    self.transport.set_pad_color(i, j, name)
                    self._last_pads[i][j] = name

        model = build_display_model(
            self.state,
            self.modes.current,
            self.playhead,
            device_index=self.cursor_device,
            info_lines=(
                self.add_device_lines() if self.modes.current == ADD_DEVICE else None
            ),
            title=(
                f"Add Device: {DEVICE_COLORS[self.add_device_color_index % len(DEVICE_COLORS)]}"
                if self.modes.current == ADD_DEVICE
                else None
            ),
            header=() if self.modes.current == ADD_DEVICE else None,
        )
        frame = self.renderer.render(model)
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
