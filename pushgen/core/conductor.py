"""Conductor: the UI-owner component.

Ties queued intents <-> state <-> engine, and drives diffed display refresh.
It is the only component allowed to mutate state and call `push.*`; input callbacks
and the engine only enqueue events. Never blocks on the scheduler: frames may be
dropped, ticks may not. Pad and encoder intents are interpreted by the view registered
for the current mode (pushgen.core.views).

The cursor (device, row) is the clip the user is focused on: Session pads move it,
lower-row buttons change its device, and Note mode edits it. Mixer/Clip/Device views are
sticky when tapped and momentary when held; Setup/Scale are plain toggles. The header can
span multiple pages of PAGE_SIZE cells, navigated with Page Left/Right or the master
encoder (except in the Mixer, where the master encoder sets master volume).
"""

from __future__ import annotations

import time

from ..config import (
    BUTTON_ACTIVE,
    BUTTON_AVAILABLE,
    BUTTON_OFF,
    CC_VOLUME,
    DEFAULT_LAUNCH_QUANTIZE_BEATS,
    DEVICE_COLORS,
    GRID,
    HOLD_SECONDS,
    MAX_TEMPO,
    MIN_TEMPO,
    NUM_DEVICES,
    PAGE_SIZE,
    PALETTE,
    PUSH_BUTTON_COLORS,
    QUANTIZE_BEATS,
    TAP_MAX_TAPS,
    TAP_TIMEOUT_SECONDS,
    TEMPO_STEP,
    TEMPO_STEP_FINE,
)
from ..core.events import (
    ButtonPressed,
    ButtonReleased,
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
from ..midi.output import output_for, virtual_port_name
from ..transport import NullTransport
from ..ui.controls import (
    ADD_DEVICE_BUTTON,
    CLIP_BUTTON,
    DEVICE_BUTTON,
    HOLD_VIEW_BUTTONS,
    LOWER_ROW_BUTTONS,
    MASTER_ENCODER,
    MIX_BUTTON,
    MUTE_BUTTON,
    NEW_BUTTON,
    NOTE_BUTTON,
    PAGE_LEFT_BUTTON,
    PAGE_RIGHT_BUTTON,
    PLAY_BUTTON,
    QUANTIZE_BUTTONS,
    RECORD_BUTTON,
    SCALE_BUTTON,
    SESSION_BUTTON,
    SETUP_BUTTON,
    SHIFT_BUTTON,
    SOLO_BUTTON,
    STOP_BUTTON,
    TAP_TEMPO_BUTTON,
    TEMPO_ENCODER,
)
from ..ui.display_model import build_display_model
from ..ui.modes import (
    ADD_DEVICE,
    CLIP,
    DEVICE,
    MIXER,
    NOTE,
    SCALE,
    SESSION,
    SETUP,
    ModeManager,
)
from ..ui.render import Renderer

# Mix/Clip/Device buttons are momentary when held and sticky when tapped.
_HOLD_BUTTON_MODES = {MIX_BUTTON: MIXER, CLIP_BUTTON: CLIP, DEVICE_BUTTON: DEVICE}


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
        self.page = 0

        # Transport / tempo state (M11).
        self.playing = False
        self.recording = False
        self.solo = False
        self.shift = False
        self._taps: list[float] = []

        self._dirty = True
        self._dirty_devices: set[int] = set()
        self._last_pads = [[None] * GRID for _ in range(GRID)]
        self._last_buttons: dict[str, str] = {}
        self._press_at: dict[str, float] = {}
        self._press_was_toggled: dict[str, bool] = {}
        self._toggled_view: str | None = None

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
            self.on_button(event.name, event.at)
        elif isinstance(event, ButtonReleased):
            self.on_button_release(event.name, event.at)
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

    def set_scale(self, root: int, scale_name: str) -> None:
        """Set root/scale and re-quantize every device onto the next boundary."""
        root %= 12
        if root == self.state.root and scale_name == self.state.scale:
            return
        self.state.root = root
        self.state.scale = scale_name
        for index in range(len(self.state.devices)):
            self.engine.apply_launch(index, DEFAULT_LAUNCH_QUANTIZE_BEATS)
        self._dirty = True

    def send_cc(self, index: int, control: int, value: int) -> None:
        """Send a 7-bit control change to one device's port/channel."""
        device = self.state.device(index)
        output = getattr(self.engine, "output", None)
        if device is None or output is None:
            return
        target = output_for(output, device.port)
        if target is None:
            return
        target.control(
            control=max(0, min(127, int(control))),
            value=max(0, min(127, int(value))),
            channel=device.channel,
        )

    def send_cc7(self, index: int, value: int) -> None:
        """Send CC7 volume to one device's port/channel."""
        self.send_cc(index, CC_VOLUME, value)

    def send_master_cc7(self, value: int) -> None:
        for index in range(len(self.state.devices)):
            self.send_cc7(index, value)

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
        self.page = 0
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

    def _set_base(self, mode: str) -> None:
        self.modes.set(mode)
        self._toggled_view = None
        self.page = 0

    def _toggle_simple_view(self, mode: str) -> None:
        if self.modes.current == mode:
            self.modes.clear_overlay()
        else:
            self.modes.set(mode)
        self._toggled_view = None
        self.page = 0

    def _press_hold_view(self, name: str, at: float) -> None:
        mode = _HOLD_BUTTON_MODES[name]
        self._press_at[name] = at
        self._press_was_toggled[name] = self._toggled_view == mode
        # Pressing a different sticky view dismisses the previously toggled one.
        if self._toggled_view is not None and self._toggled_view != mode:
            self._toggled_view = None
        self.modes.set(mode)
        self.page = 0
        self._dirty = True

    def on_button_release(self, name: str, at: float | None = None) -> None:
        if name not in HOLD_VIEW_BUTTONS:
            return
        mode = _HOLD_BUTTON_MODES[name]
        pressed = self._press_at.pop(name, None)
        was_toggled = self._press_was_toggled.pop(name, False)
        if pressed is None:
            return  # release without a matching press: ignore
        now = time.monotonic() if at is None else at
        duration = now - pressed

        if was_toggled:
            if duration < HOLD_SECONDS:
                # tapping an already-sticky view turns it off
                self._toggled_view = None
                self.modes.clear_overlay()
            else:
                # it was already on; holding it keeps it on
                self.modes.set(mode)
        elif duration >= HOLD_SECONDS:
            # momentary hold ended: return to the previous (base) view
            self.modes.clear_overlay()
        else:
            # short tap: keep the view on
            self._toggled_view = mode
            self.modes.set(mode)
        self.page = 0
        self._dirty = True

    def on_button(self, name: str, at: float | None = None) -> None:
        now = time.monotonic() if at is None else at
        if name == SHIFT_BUTTON:
            self.shift = not self.shift
        elif name == TAP_TEMPO_BUTTON:
            self.tap_tempo(now)
        elif name == RECORD_BUTTON:
            self.recording = not self.recording  # ponytail: visual state only
        elif name == MUTE_BUTTON:
            device = self.cursor_device_obj()
            if device is not None:
                device.muted = not device.muted
        elif name == SOLO_BUTTON:
            self.solo = not self.solo  # ponytail: visual state only
        elif name == NOTE_BUTTON:
            self._set_base(NOTE)
        elif name == SESSION_BUTTON:
            self._set_base(SESSION)
        elif name == ADD_DEVICE_BUTTON:
            if self.modes.current == ADD_DEVICE:
                self.modes.clear_overlay()
                self._toggled_view = None
                self.page = 0
            elif len(self.state.devices) >= NUM_DEVICES:
                return
            else:
                self.modes.set(ADD_DEVICE)
                self._toggled_view = None
                self.add_device_cursor = 0
                self.add_device_color_index = 0
                self.page = 0
        elif name in HOLD_VIEW_BUTTONS:
            self._press_hold_view(name, now)
        elif name == SETUP_BUTTON:
            self._toggle_simple_view(SETUP)
        elif name == SCALE_BUTTON:
            self._toggle_simple_view(SCALE)
        elif name == PAGE_LEFT_BUTTON:
            self.change_page(-1)
        elif name == PAGE_RIGHT_BUTTON:
            self.change_page(1)
        elif name == PLAY_BUTTON:
            if self.playing:
                self.engine.stop()
                self.playing = False
            else:
                self.engine.start()
                self.playing = True
        elif name == STOP_BUTTON:
            self.engine.stop()
            self.playing = False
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

    def page_count(self) -> int:
        header = view_for(self.modes.current).header_cells(self)
        if not header:
            return 1
        return max(1, (len(header) + PAGE_SIZE - 1) // PAGE_SIZE)

    def change_page(self, delta: int) -> int:
        page = max(0, min(self.page_count() - 1, self.page + delta))
        if page != self.page:
            self.page = page
            self._dirty = True
        return self.page

    def tap_tempo(self, at: float | None = None) -> None:
        """Set tempo from the average of the last few taps (spread over intervals)."""
        now = time.monotonic() if at is None else at
        if self._taps and now - self._taps[-1] > TAP_TIMEOUT_SECONDS:
            self._taps.clear()
        self._taps.append(now)
        self._taps = self._taps[-TAP_MAX_TAPS:]
        if len(self._taps) < 2:
            return
        average = (self._taps[-1] - self._taps[0]) / (len(self._taps) - 1)
        if average <= 0:
            return
        tempo = round(max(MIN_TEMPO, min(MAX_TEMPO, 60.0 / average)), 1)
        self.state.tempo = tempo
        self.engine.set_tempo(tempo)
        self._dirty = True

    def on_encoder(self, name: str, delta: int) -> None:
        if name == TEMPO_ENCODER:
            step = TEMPO_STEP_FINE if self.shift else TEMPO_STEP
            tempo = round(max(MIN_TEMPO, min(MAX_TEMPO, self.state.tempo + delta * step)), 1)
            if tempo == self.state.tempo:
                return
            self.state.tempo = tempo
            self.engine.set_tempo(tempo)
            self._dirty = True
            return
        # Master encoder paginates in every view except the Mixer (master volume there).
        if name == MASTER_ENCODER and self.modes.current != MIXER:
            self.change_page(delta)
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

    def button_colors(self) -> dict[str, str]:
        """Button LED colors per the PRD state table (off / available / active)."""
        current = self.modes.current
        active, available, off = BUTTON_ACTIVE, BUTTON_AVAILABLE, BUTTON_OFF
        any_muted = any(device.muted for device in self.state.devices)
        colors = {
            PLAY_BUTTON: "green" if self.playing else available,
            STOP_BUTTON: available if self.playing else off,
            RECORD_BUTTON: "red" if self.recording else available,
            MUTE_BUTTON: "blue" if any_muted else available,
            SOLO_BUTTON: "yellow" if self.solo else available,
            SHIFT_BUTTON: active if self.shift else available,
            TAP_TEMPO_BUTTON: available,
            NOTE_BUTTON: active if current == NOTE else available,
            SESSION_BUTTON: active if current == SESSION else available,
            ADD_DEVICE_BUTTON: active if current == ADD_DEVICE else available,
            MIX_BUTTON: active if current == MIXER else available,
            CLIP_BUTTON: active if current == CLIP else available,
            DEVICE_BUTTON: active if current == DEVICE else available,
            SETUP_BUTTON: active if current == SETUP else available,
            SCALE_BUTTON: active if current == SCALE else available,
        }
        for index, name in enumerate(LOWER_ROW_BUTTONS):
            device = self.state.device(index)
            colors[name] = (
                PUSH_BUTTON_COLORS.get(device.color, off) if device else off
            )
        return colors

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

        for name, color in self.button_colors().items():
            if self._last_buttons.get(name) != color:
                self.transport.set_button_color(name, color)
                self._last_buttons[name] = color

        view = view_for(self.modes.current)
        header = view.header_cells(self)
        if header is None:
            self.page = 0
        else:
            total = max(1, (len(header) + PAGE_SIZE - 1) // PAGE_SIZE)
            self.page = max(0, min(self.page, total - 1))
            start = self.page * PAGE_SIZE
            header = header[start:start + PAGE_SIZE]

        model = build_display_model(
            self.state,
            self.modes.current,
            self.playhead,
            device_index=self.cursor_device,
            info_lines=view.info_lines(self),
            title=view.title(self),
            header=header,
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
