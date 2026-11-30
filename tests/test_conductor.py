import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pushgen.config import MAX_TEMPO
from pushgen.core.conductor import Conductor
from pushgen.core.events import (
    ButtonPressed,
    EncoderRotated,
    PadPressed,
    StepAdvanced,
    make_queue,
)
from pushgen.core.state import Clip, ProjectState, default_euclid_params
from pushgen.engine.simple_engine import SimpleEngine
from pushgen.midi.output import DummyOutputDevice
from pushgen.transport import NullTransport, PushTransport
from pushgen.ui.render import Renderer


class RecordingTransport(NullTransport):
    def __init__(self):
        self.pads = {}
        self.buttons = {}
        self.frames = 0

    def set_pad_color(self, i, j, color):
        self.pads[(i, j)] = color

    def set_button_color(self, name, color):
        self.buttons[name] = color

    def display(self, frame):
        self.frames += 1


class RecordingEngine(SimpleEngine):
    def __init__(self, state, out):
        super().__init__(state, out, seed=1)
        self.launches = []

    def apply_launch(self, index, quantize=0.0):
        self.launches.append((index, quantize))


def make_conductor(state=None):
    state = state or ProjectState.default()
    out = DummyOutputDevice()
    engine = RecordingEngine(state, out)
    transport = RecordingTransport()
    conductor = Conductor(state, engine, Renderer(), transport)
    return conductor, engine, transport, state, out


class TestDisplayRefresh(unittest.TestCase):
    def test_static_screen_drops_frames_without_display_call(self):
        conductor, _, transport, _, _ = make_conductor()
        self.assertTrue(conductor.refresh())
        conductor.mark_changed()
        self.assertFalse(conductor.refresh())
        self.assertEqual(transport.frames, 1)
        self.assertEqual(conductor.frames_dropped, 1)


class TestNoteMode(unittest.TestCase):
    def test_pad_toggles_note_in_cursor_clip(self):
        conductor, engine, _, state, _ = make_conductor()
        clip = state.devices[0].clips[0]
        before = list(clip.params["notes"])
        conductor.handle(PadPressed(0, 0, 100))
        self.assertIn(36, clip.params["notes"])
        conductor.handle(PadPressed(0, 0, 100))
        self.assertEqual(clip.params["notes"], before)

    def test_pad_without_cursor_clip_ignored(self):
        conductor, _, _, state, _ = make_conductor()
        conductor.set_cursor(1, 0)
        conductor.handle(PadPressed(0, 0, 100))
        self.assertIsNone(conductor.cursor_clip())

    def test_removing_last_note_is_silent_not_error(self):
        conductor, _, _, state, _ = make_conductor()
        clip = state.devices[0].clips[0]
        clip.params["notes"] = [36]
        conductor.handle(PadPressed(0, 0, 100))
        self.assertEqual(clip.params["notes"], [])

    def test_edit_marks_only_cursor_device(self):
        conductor, engine, _, state, _ = make_conductor()
        events = make_queue()
        events.put(PadPressed(0, 1, 100))
        conductor.drain(events)
        self.assertEqual(engine.launches, [(0, 0.0)])

    def test_track1_encoder_sets_pulses_clamped(self):
        conductor, _, _, state, _ = make_conductor()
        clip = state.devices[0].clips[0]
        conductor.handle(EncoderRotated("Track1 Encoder", 100))
        self.assertEqual(clip.params["pulses"], clip.params["steps"])
        conductor.handle(EncoderRotated("Track1 Encoder", -100))
        self.assertEqual(clip.params["pulses"], 0)

    def test_track2_encoder_sets_steps_and_clamps_pulses(self):
        conductor, _, _, state, _ = make_conductor()
        clip = state.devices[0].clips[0]
        clip.params["pulses"] = 8
        conductor.handle(EncoderRotated("Track2 Encoder", -4))
        self.assertEqual(clip.params["steps"], 4)
        self.assertEqual(clip.params["pulses"], 4)

    def test_swing_encoder_clamped(self):
        conductor, _, _, state, _ = make_conductor()
        clip = state.devices[0].clips[0]
        conductor.handle(EncoderRotated("Swing Encoder", 500))
        self.assertEqual(clip.swing, 100)

    def test_new_adds_clip_in_next_free_row(self):
        conductor, _, _, state, _ = make_conductor()
        device = state.devices[0]
        device.clips.append(Clip(col=0, row=6, params=default_euclid_params()))
        conductor.handle(ButtonPressed("Note"))
        conductor.handle(ButtonPressed("New"))
        self.assertIsNotNone(device.clip_at(7))
        self.assertEqual(conductor.cursor_row, 7)

    def test_new_ignored_in_session_mode(self):
        conductor, _, _, state, _ = make_conductor()
        conductor.handle(ButtonPressed("Session"))
        conductor.handle(ButtonPressed("New"))
        self.assertEqual(len(state.devices[0].clips), 1)

    def test_pad_color_marks_note_and_root(self):
        conductor, _, _, state, _ = make_conductor()
        conductor.handle(ButtonPressed("Note"))
        device_color = state.devices[0].color
        self.assertEqual(conductor.pad_color_name(0, 0), device_color)
        self.assertEqual(conductor.pad_color_name(1, 0), "black")


class TestSessionMode(unittest.TestCase):
    def test_pad_on_idle_clip_launches_on_quantize(self):
        conductor, engine, _, state, _ = make_conductor()
        state.devices[0].clips.append(Clip(col=0, row=1, params=default_euclid_params()))
        conductor.handle(ButtonPressed("Session"))
        conductor.handle(PadPressed(1, 0, 100))
        self.assertEqual(state.devices[0].active_row, 1)
        self.assertEqual(engine.launches, [(0, 1.0)])

    def test_pad_on_playing_clip_stops_device(self):
        conductor, engine, _, state, _ = make_conductor()
        conductor.handle(ButtonPressed("Session"))
        conductor.handle(PadPressed(0, 0, 100))
        self.assertIsNone(state.devices[0].active_row)
        self.assertEqual(engine.launches[-1], (0, 1.0))

    def test_pad_on_empty_slot_moves_cursor_only(self):
        conductor, engine, _, state, _ = make_conductor()
        conductor.handle(ButtonPressed("Session"))
        conductor.handle(PadPressed(5, 0, 100))
        self.assertEqual((conductor.cursor_device, conductor.cursor_row), (0, 5))
        self.assertEqual(engine.launches, [])

    def test_lower_row_selects_device(self):
        conductor, _, _, _, _ = make_conductor()
        conductor.handle(ButtonPressed("Lower Row 3"))
        self.assertEqual(conductor.cursor_device, 2)

    def test_quantize_button_launches_cursor_row(self):
        conductor, engine, _, state, _ = make_conductor()
        state.devices[1].clips.append(Clip(col=1, row=0, params=default_euclid_params()))
        conductor.handle(ButtonPressed("Session"))
        conductor.handle(ButtonPressed("1/8"))
        self.assertEqual(state.devices[0].active_row, 0)
        self.assertEqual(state.devices[1].active_row, 0)
        self.assertEqual(sorted(engine.launches), [(0, 0.5), (1, 0.5)])

    def test_session_pads_show_clip_states(self):
        conductor, _, _, state, _ = make_conductor()
        conductor.handle(ButtonPressed("Session"))
        self.assertEqual(conductor.pad_color_name(0, 0), state.devices[0].color)
        self.assertEqual(conductor.pad_color_name(0, 1), "black")

    def test_session_pads_dim_when_idle(self):
        conductor, _, _, state, _ = make_conductor()
        state.devices[0].clips.append(Clip(col=0, row=3, params=default_euclid_params()))
        conductor.handle(ButtonPressed("Session"))
        self.assertEqual(conductor.pad_color_name(3, 0), "dim")


class TestGlobalControls(unittest.TestCase):
    def test_tempo_encoder(self):
        conductor, engine, _, state, _ = make_conductor()
        start = state.tempo
        conductor.handle(EncoderRotated("Tempo Encoder", 5))
        self.assertEqual(state.tempo, start + 5)
        self.assertEqual(engine.tempo, state.tempo)
        conductor.handle(EncoderRotated("Tempo Encoder", 10_000))
        self.assertEqual(state.tempo, MAX_TEMPO)

    def test_step_event_sets_playhead(self):
        conductor, _, _, _, _ = make_conductor()
        conductor.handle(StepAdvanced(3))
        self.assertEqual(conductor.playhead, 3)

    def test_drain_applies_each_edited_device_once(self):
        conductor, engine, _, state, _ = make_conductor()
        events = make_queue()
        events.put(PadPressed(0, 0, 100))
        events.put(PadPressed(0, 1, 100))
        conductor.drain(events)
        self.assertEqual(engine.launches, [(0, 0.0)])

    def test_refresh_sets_documented_button_led_states(self):
        conductor, _, transport, state, _ = make_conductor()
        conductor.refresh()
        self.assertEqual(transport.buttons["Play"], "light_gray")
        self.assertEqual(transport.buttons["Stop"], "white")
        self.assertEqual(transport.buttons["Lower Row 1"], state.devices[0].color)
        self.assertEqual(transport.buttons["Lower Row 2"], "light_gray")
        self.assertEqual(transport.buttons["Mute"], "light_gray")
        self.assertEqual(transport.buttons["Record"], "light_gray")

        conductor.handle(ButtonPressed("Session"))
        conductor.refresh()
        self.assertEqual(transport.buttons["Session"], "white")
        self.assertEqual(transport.buttons["Note"], "light_gray")

    def test_button_led_states_are_diffed_and_page_availability_updates(self):
        conductor, _, transport, _, _ = make_conductor()
        conductor.refresh()
        first = dict(transport.buttons)
        conductor.refresh()
        self.assertEqual(transport.buttons, first)
        conductor.modes.set("device")
        conductor.mark_changed()
        conductor.change_page(1)
        conductor.refresh()
        self.assertEqual(transport.buttons["Page Right"], "light_gray")
        self.assertEqual(transport.buttons["Page Left"], "light_gray")

    def test_quantize_selection_gets_active_led_color(self):
        conductor, _, transport, _, _ = make_conductor()
        conductor.handle(ButtonPressed("1/8"))
        conductor.refresh()
        self.assertEqual(transport.buttons["1/8"], "white")
        self.assertEqual(transport.buttons["1/4"], "light_gray")

    def test_refresh_pushes_only_changed_pads(self):
        conductor, _, transport, _, _ = make_conductor()
        conductor.refresh()
        first = dict(transport.pads)
        self.assertIn((0, 0), first)
        conductor.refresh()
        self.assertEqual(transport.pads, first)

    def test_refresh_skips_duplicate_frame(self):
        conductor, _, transport, _, _ = make_conductor()
        conductor.refresh()
        frames = transport.frames
        conductor._dirty = True
        pushed = conductor.refresh()
        self.assertFalse(pushed)
        self.assertEqual(transport.frames, frames)
        self.assertGreaterEqual(conductor.frames_dropped, 1)

    def test_stop_sends_all_notes_off(self):
        conductor, engine, _, _, out = make_conductor()
        engine.start()
        conductor.stop()
        self.assertFalse(engine._thread.is_alive())
        self.assertIn(("all_notes_off",), out.events)


class TestPushTransportStartup(unittest.TestCase):
    def test_configures_midi_output_before_initial_led_update(self):
        calls = []

        class Push2MIDIeviceNotFound(Exception):
            pass

        class FakePush:
            buttons = SimpleNamespace(
                set_button_color=lambda name, color: calls.append((name, color))
            )

            def configure_midi_out(self):
                calls.append("midi-out-ready")

        p2p = SimpleNamespace(
            Push2=lambda **kwargs: FakePush(),
            Push2MIDIeviceNotFound=Push2MIDIeviceNotFound,
        )
        with (
            patch("pushgen.transport._import_push2", return_value=p2p),
            patch.object(PushTransport, "_register"),
        ):
            transport = PushTransport()
            transport.set_button_color("Note", "white")

        self.assertEqual(calls, ["midi-out-ready", ("Note", "white")])

    def test_missing_midi_output_does_not_abort_transport_startup(self):
        class Push2MIDIeviceNotFound(Exception):
            pass

        class FakePush:
            buttons = SimpleNamespace()

            def configure_midi_out(self):
                raise Push2MIDIeviceNotFound

        p2p = SimpleNamespace(
            Push2=lambda **kwargs: FakePush(),
            Push2MIDIeviceNotFound=Push2MIDIeviceNotFound,
        )
        with (
            patch("pushgen.transport._import_push2", return_value=p2p),
            patch.object(PushTransport, "_register"),
        ):
            transport = PushTransport()

        self.assertIsInstance(transport, PushTransport)


if __name__ == "__main__":
    unittest.main()
