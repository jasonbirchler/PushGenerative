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
        engine.load(state)
        time.sleep(0.3)
        engine.stop()
        self.assertTrue(any(e[0] == "note_on" for e in out.events))
        self.assertIn(("all_notes_off",), out.events)

    def test_muted_device_is_skipped(self):
        state = ProjectState.default()
        state.devices[0].muted = True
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


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestIsobarLaneSync(unittest.TestCase):
    def test_default_lead_is_one_named_track(self):
        state = ProjectState.default()
        engine = IsobarEngine(state, DummyOutputDevice())
        engine.load(state)
        self.assertEqual(engine.clock.keys(), {"0:lead"})

    def test_rhythm_lanes_become_tracks_and_mute_removes_them(self):
        state = ProjectState.default()
        clip = state.devices[0].clips[0]
        clip.params = {
            "type": "rhythm", "steps": 8, "rate": "1/16",
            "drums": [{"pulses": 4, "note": 36, "channel": 9},
                      {"pulses": 3, "note": 38, "channel": 10}],
        }
        engine = IsobarEngine(state, DummyOutputDevice())
        engine.load(state)
        self.assertEqual(engine.clock.keys(), {"0:drum0", "0:drum1"})
        state.devices[0].muted = True
        engine.load(state)
        self.assertEqual(engine.clock.keys(), set())


if __name__ == "__main__":
    unittest.main()
