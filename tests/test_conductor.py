import unittest

from pushgen.config import MAX_TEMPO
from pushgen.core.conductor import Conductor
from pushgen.core.events import (
    ButtonPressed,
    EncoderRotated,
    PadPressed,
    StepAdvanced,
    make_queue,
)
from pushgen.core.state import ProjectState
from pushgen.engine.simple_engine import SimpleEngine
from pushgen.midi.output import DummyOutputDevice
from pushgen.transport import NullTransport
from pushgen.ui.modes import SESSION
from pushgen.ui.render import Renderer


class RecordingTransport(NullTransport):
    def __init__(self):
        self.pads = {}
        self.frames = 0

    def set_pad_color(self, i, j, color):
        self.pads[(i, j)] = color

    def display(self, frame):
        self.frames += 1


def make_conductor(state=None):
    state = state or ProjectState.default()
    out = DummyOutputDevice()
    engine = SimpleEngine(state, out, seed=1)
    transport = RecordingTransport()
    conductor = Conductor(state, engine, Renderer(), transport)
    return conductor, engine, transport, state, out


class TestConductorIntents(unittest.TestCase):
    def test_pad_toggle_through_queue(self):
        conductor, engine, _, state, _ = make_conductor()
        state.tracks[0].steps[0].on = False
        events = make_queue()
        events.put(PadPressed(0, 0, 100))
        conductor.drain(events)
        self.assertTrue(state.tracks[0].steps[0].on)
        events.put(PadPressed(0, 0, 100))
        conductor.drain(events)
        self.assertFalse(state.tracks[0].steps[0].on)

    def test_drain_reloads_engine_once(self):
        conductor, engine, _, state, _ = make_conductor()
        calls = []
        engine.load = lambda s: calls.append(s)
        events = make_queue()
        events.put(PadPressed(0, 0, 100))
        events.put(PadPressed(1, 0, 100))
        conductor.drain(events)
        self.assertEqual(len(calls), 1)

    def test_out_of_bounds_pad_ignored(self):
        conductor, _, _, state, _ = make_conductor()
        before = state.tracks[0].steps[0].on
        conductor.handle(PadPressed(99, 0, 100))
        self.assertEqual(state.tracks[0].steps[0].on, before)

    def test_session_mode_mutes_track(self):
        conductor, _, _, state, _ = make_conductor()
        events = make_queue()
        events.put(ButtonPressed("Session"))
        conductor.drain(events)
        conductor.handle(PadPressed(0, 3, 100))
        self.assertTrue(state.tracks[0].muted)
        self.assertEqual(conductor.pad_color_name(0, 0), "dim")

    def test_note_button_switches_mode_back(self):
        conductor, _, _, _, _ = make_conductor()
        conductor.handle(ButtonPressed("Session"))
        conductor.handle(ButtonPressed("Note"))
        self.assertNotEqual(conductor.modes.current, SESSION)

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


class TestConductorStop(unittest.TestCase):
    def test_stop_sends_all_notes_off(self):
        conductor, engine, _, _, out = make_conductor()
        engine.start()
        conductor.stop()
        self.assertFalse(engine._thread.is_alive())
        self.assertIn(("all_notes_off",), out.events)


if __name__ == "__main__":
    unittest.main()
