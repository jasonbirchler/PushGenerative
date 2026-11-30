"""Regression tests for stress-test findings 2-6.

2. App-only color names must resolve on push2-python's LED palette.
3. Patterns longer than NUM_STEPS must play, and the playhead wrap to the loop.
4. The 64 note pads must map to 64 distinct notes.
5. Session pads: device = column (j), clip row = row (i), per the PRD.
6. Note view header/notes follow the edited (cursor) clip, not the playing one.
"""

import unittest
from unittest import mock

from pushgen.config import (
    DEVICE_COLORS,
    NUM_STEPS,
    PALETTE,
    PUSH_COLOR_ALIASES,
    to_push_color,
)
from pushgen.core.conductor import Conductor
from pushgen.core.events import ButtonPressed, PadPressed
from pushgen.core.state import Clip, ProjectState, default_euclid_params
from pushgen.core.views.note import NoteView, pad_note
from pushgen.engine.adapter import EngineAdapter
from pushgen.engine.loop import active_loop_steps
from pushgen.engine.simple_engine import SimpleEngine
from pushgen.midi.output import DummyOutputDevice
from pushgen.transport import NullTransport
from pushgen.ui import display_model as dm
from pushgen.ui.modes import NOTE
from pushgen.ui.render import Renderer


class FakeEngine(EngineAdapter):
    def __init__(self):
        self.output = DummyOutputDevice()
        self.launches = []
        self.step = None
        self.tempo = None

    def start(self):
        pass

    def stop(self):
        pass

    def set_tempo(self, bpm):
        self.tempo = bpm

    def load(self, state):
        pass

    def apply_launch(self, index, quantize=0.0):
        self.launches.append((index, quantize))

    def current_step(self):
        return self.step


class RecordingPush(NullTransport):
    def __init__(self):
        self.pads = {}

    def set_pad_color(self, i, j, color):
        self.pads[(i, j)] = color

    def display(self, frame):
        pass


def make_conductor(state=None, modes=None):
    state = state or ProjectState.default()
    engine = FakeEngine()
    push = RecordingPush()
    conductor = Conductor(state, engine, Renderer(), push, modes=modes)
    return conductor, engine, push, state


class TestPushColors(unittest.TestCase):
    def test_known_push2_names(self):
        try:
            from push2_python.constants import DEFAULT_COLOR_PALETTE
        except Exception:
            self.skipTest("push2_python not installed")
        rgb_names = {entry[0] for entry in DEFAULT_COLOR_PALETTE.values() if entry[0]}
        for name in list(PALETTE) + list(DEVICE_COLORS):
            self.assertIn(to_push_color(name), rgb_names, name)

    def test_alias_targets_cover_unknown_names(self):
        # Names the app uses that push2's RGB palette does not know directly.
        for name in ("dim", "cyan", "magenta"):
            self.assertIn(name, PUSH_COLOR_ALIASES)
            self.assertNotEqual(to_push_color(name), name)


class TestPadNoteMapping(unittest.TestCase):
    def test_64_pads_map_to_64_distinct_notes(self):
        notes = [pad_note(col, row) for col in range(8) for row in range(8)]
        self.assertEqual(len(set(notes)), 64)
        self.assertEqual(min(notes), 36)
        self.assertEqual(max(notes), 99)

    def test_colliding_pad_no_longer_toggles_another(self):
        # (0,1) and (5,0) both mapped to note 41 with the old 5-step row interval.
        self.assertNotEqual(pad_note(0, 1), pad_note(5, 0))


class TestSessionOrientation(unittest.TestCase):
    def test_device_is_column(self):
        conductor, engine, _, state = make_conductor()
        state.devices[1].clips.append(
            Clip(col=1, row=0, params=default_euclid_params())
        )
        conductor.handle(ButtonPressed("Session"))
        # Physical pad (row=0, column=1) is device 2, clip row 0.
        conductor.handle(PadPressed(0, 1, 100))
        self.assertEqual(conductor.cursor_device, 1)
        self.assertEqual(state.devices[1].active_row, 0)
        self.assertEqual(engine.launches[-1], (1, 1.0))

    def test_clip_row_is_pad_row(self):
        conductor, _, _, state = make_conductor()
        state.devices[0].clips.append(
            Clip(col=0, row=3, params=default_euclid_params())
        )
        conductor.handle(ButtonPressed("Session"))
        self.assertEqual(conductor.pad_color_name(3, 0), "dim")
        self.assertEqual(conductor.pad_color_name(0, 3), "black")


class TestHeaderFollowsCursor(unittest.TestCase):
    def _state(self):
        state = ProjectState.default()
        device = state.devices[0]
        device.clips[0].params["pulses"] = 4
        device.clips.append(
            Clip(col=0, row=1, params=dict(default_euclid_params(), pulses=7))
        )
        device.active_row = 0  # clip 0 is playing, cursor edits clip 1
        return state

    def test_model_row_selects_edited_clip(self):
        state = self._state()
        playing = dm.build_display_model(state, NOTE, 0, device_index=0)
        edited = dm.build_display_model(state, NOTE, 0, device_index=0, row=1)

        def pulse(model):
            return next(c.value for c in model.header if c.label == "Pulse")

        self.assertEqual(pulse(playing), "4")
        self.assertEqual(pulse(edited), "7")

    def test_conductor_passes_cursor_row_in_note_mode(self):
        conductor, _, _, state = make_conductor(self._state())
        conductor.set_cursor(0, 1)
        real = dm.build_display_model
        with mock.patch("pushgen.core.conductor.build_display_model", wraps=real) as spy:
            conductor.refresh()
        self.assertEqual(spy.call_args.kwargs.get("row"), 1)
        conductor.handle(ButtonPressed("Session"))
        with mock.patch("pushgen.core.conductor.build_display_model", wraps=real) as spy:
            conductor.refresh()
        self.assertIsNone(spy.call_args.kwargs.get("row"))


class TestLongPatterns(unittest.TestCase):
    def test_loop_length_covers_sixteen_steps(self):
        state = ProjectState.default()
        clip = state.devices[0].clips[0]
        clip.params.update({"steps": 16, "pulses": 1, "rate": "1/16", "notes": [60]})
        state.devices[0].active_row = 0
        self.assertEqual(active_loop_steps(state), 16)
        self.assertGreaterEqual(active_loop_steps(state), NUM_STEPS)

    def test_simple_engine_plays_the_dropped_step(self):
        state = ProjectState.default()
        clip = state.devices[0].clips[0]
        clip.params.update({"steps": 16, "pulses": 1, "rate": "1/16", "notes": [60]})
        state.devices[0].active_row = 0
        out = DummyOutputDevice()
        engine = SimpleEngine(state, out, seed=1)
        # The single pulse of euclidean(1, 16) lands on the last step (index 15).
        engine._emit(15, 0.0)
        self.assertTrue(
            any(e[0] == "note_on" and e[1] == 60 for e in out.events),
            "16-step pattern's last step must be reachable by SimpleEngine",
        )
        out.clear()
        engine._emit(7, 0.0)
        self.assertFalse(
            any(e[0] == "note_on" for e in out.events),
            "the euclidean(1,16) rest steps must stay silent",
        )


class TestNoteViewUsesColumnRow(unittest.TestCase):
    def test_note_pad_uses_column_and_row(self):
        conductor, _, _, state = make_conductor()
        conductor.handle(ButtonPressed("Note"))
        clip = state.devices[0].clips[0]
        clip.params["notes"] = []
        # Physical pad (row=2, column=3) -> note pad_note(3, 2).
        NoteView().on_pad(conductor, 2, 3, 100)
        self.assertEqual(clip.params["notes"], [pad_note(3, 2)])


if __name__ == "__main__":
    unittest.main()
