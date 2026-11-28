import time
import unittest

from pushgen.core.state import ProjectState
from pushgen.midi.output import DummyOutputDevice

try:
    from pushgen.engine.isobar_engine import IsobarEngine

    HAVE_ISOBAR = True
except Exception:
    HAVE_ISOBAR = False


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestIsobarEngine(unittest.TestCase):
    def test_plays_and_rebuilds_while_running(self):
        state = ProjectState.default()
        out = DummyOutputDevice()
        engine = IsobarEngine(state, out)
        engine.load(state)
        engine.start()
        time.sleep(0.3)
        engine.load(state)  # stop -> clear -> schedule -> start
        time.sleep(0.3)
        engine.stop()
        self.assertTrue(any(e[0] == "note_on" for e in out.events))
        self.assertIn(("all_notes_off",), out.events)

    def test_muted_track_is_skipped(self):
        state = ProjectState.default()
        for track in state.tracks:
            for step in track.steps:
                step.on = False
        state.tracks[0].muted = True
        state.tracks[0].steps[0].on = True
        out = DummyOutputDevice()
        engine = IsobarEngine(state, out)
        engine.load(state)
        engine.start()
        time.sleep(0.3)
        engine.stop()
        self.assertFalse(any(e[0] == "note_on" for e in out.events))

    def test_current_step_while_running(self):
        state = ProjectState.default()
        engine = IsobarEngine(state, DummyOutputDevice())
        engine.load(state)
        engine.start()
        time.sleep(0.2)
        step = engine.current_step()
        engine.stop()
        self.assertIsNotNone(step)
        self.assertGreaterEqual(step, 0)


if __name__ == "__main__":
    unittest.main()
