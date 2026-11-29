"""M3 acceptance: Session launch/stop and Note editing reach the isobar output on the boundary.

The clock is driven deterministically via tick(); the output records beat timestamps.
"""

import unittest

from pushgen.core.conductor import Conductor
from pushgen.core.events import ButtonPressed, PadPressed, make_queue
from pushgen.core.state import Clip, ProjectState, default_euclid_params
from pushgen.engine.isobar_engine import IsobarEngine
from pushgen.midi.output import DummyOutputDevice
from pushgen.ui.render import Renderer

try:
    import isobar  # noqa: F401

    HAVE_ISOBAR = True
except Exception:
    HAVE_ISOBAR = False

EPS = 1e-6
ROW0_NOTES = {60, 62, 64, 65}
ROW1_NOTES = [69, 72]
ROW1_PATTERN = [None, 69, None, 72, None, 69, None, 72]


def expected_grid(start, until):
    steps = int(round((until - start) / 0.25))
    return {
        round(start + 0.25 * k, 6): ROW1_PATTERN[k % 8]
        for k in range(steps)
        if ROW1_PATTERN[k % 8] is not None
    }


class TimedOutput(DummyOutputDevice):
    def __init__(self):
        super().__init__()
        self.engine = None
        self.log = []

    def _beat(self):
        return self.engine.clock.beat

    def note_on(self, note=60, velocity=64, channel=0):
        super().note_on(note, velocity, channel)
        self.log.append(("on", round(self._beat(), 6), int(note), channel))

    def note_off(self, note=60, channel=0):
        super().note_off(note, channel)
        self.log.append(("off", round(self._beat(), 6), int(note), channel))


class Harness:
    def __init__(self):
        self.state = ProjectState.default()
        self.state.devices[0].clips.append(
            Clip(col=0, row=1, params=dict(default_euclid_params(), notes=ROW1_NOTES))
        )
        self.out = TimedOutput()
        self.engine = IsobarEngine(self.state, self.out)
        self.out.engine = self.engine
        self.engine.load(self.state)
        self.conductor = Conductor(self.state, self.engine, Renderer(), None)
        self.events = make_queue()

    def run_to(self, beat):
        clock = self.engine.clock
        while clock.beat + EPS < beat:
            clock.tick()

    def send(self, event):
        self.events.put(event)
        self.conductor.drain(self.events)

    def ons(self, notes, after=None):
        return [t for kind, t, n, _ in self.out.log
                if kind == "on" and n in notes and (after is None or t >= after - EPS)]

    def observed_grid(self, notes, start):
        return {
            t: n for kind, t, n, _ in self.out.log
            if kind == "on" and n in notes and t >= start - EPS
        }


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestSessionLaunch(unittest.TestCase):
    def test_pad_launch_starts_clip_on_next_beat_and_old_clip_stops(self):
        h = Harness()
        h.run_to(2.5)
        h.send(ButtonPressed("Session"))
        h.send(PadPressed(0, 1, 100))
        h.run_to(6.0)
        self.assertEqual(h.observed_grid(ROW1_NOTES, start=3.0), expected_grid(3.0, 6.0))
        self.assertEqual(h.ons(ROW0_NOTES, after=3.0), [])
        self.assertTrue(h.ons(ROW0_NOTES, after=0.0))

    def test_pad_on_playing_clip_stops_device_on_boundary(self):
        h = Harness()
        h.run_to(6.5)
        h.send(ButtonPressed("Session"))
        h.send(PadPressed(0, 0, 100))
        h.run_to(10.0)
        self.assertEqual(h.ons(ROW0_NOTES, after=7.0), [])
        self.assertIsNone(h.state.devices[0].active_row)

    def test_quantize_button_launches_row_on_grid(self):
        h = Harness()
        h.state.devices[1].clips.append(
            Clip(col=1, row=1, params=dict(default_euclid_params(), notes=[81, 84]))
        )
        h.run_to(2.1)
        h.send(ButtonPressed("Session"))
        h.send(PadPressed(0, 1, 100))
        h.send(ButtonPressed("1/8"))
        h.run_to(6.0)
        self.assertEqual(min(h.ons({81, 84})), 2.75)
        self.assertEqual(h.observed_grid(ROW1_NOTES, start=2.5), expected_grid(2.5, 6.0))

    def test_lower_row_changes_cursor_device_for_note_edits(self):
        h = Harness()
        h.send(ButtonPressed("Lower Row 2"))
        self.assertEqual(h.conductor.cursor_device, 1)
        self.assertIsNone(h.state.devices[1].clip_at(0))


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestNoteEditing(unittest.TestCase):
    def test_note_pad_edit_reaches_output_immediately(self):
        h = Harness()
        h.run_to(1.0)
        h.send(ButtonPressed("Note"))
        h.send(PadPressed(0, 0, 100))
        h.run_to(4.0)
        self.assertIn(36, h.state.devices[0].clips[0].params["notes"])
        self.assertTrue(h.ons({36}, after=1.0))

    def test_new_clip_is_added_then_launchable(self):
        h = Harness()
        h.run_to(1.0)
        h.send(ButtonPressed("Note"))
        h.send(ButtonPressed("New"))
        self.assertEqual(h.conductor.cursor_row, 2)
        h.send(ButtonPressed("Session"))
        h.send(PadPressed(0, 2, 100))
        h.run_to(6.0)
        self.assertEqual(h.state.devices[0].active_row, 2)
        self.assertTrue(h.ons(set(h.state.devices[0].clips[-1].params["notes"]), after=2.0))


if __name__ == "__main__":
    unittest.main()
