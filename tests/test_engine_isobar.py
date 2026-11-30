"""Isobar engine behaviour.

Most assertions drive the clock deterministically with clock.tick(); the real background
thread is exercised only in lifecycle tests, and those wait for an observable event with
a bounded timeout instead of sleeping for a fixed time.
"""

import unittest

from fakes import tick_to, wait_until

from pushgen.core.state import ProjectState
from pushgen.midi.output import DummyOutputDevice

try:
    from pushgen.engine.isobar_engine import IsobarEngine

    HAVE_ISOBAR = True
except Exception:
    HAVE_ISOBAR = False


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestIsobarLifecycle(unittest.TestCase):
    """Real-thread smoke tests: bounded waits on observable events, no fixed sleeps."""

    def test_plays_and_rebuilds_while_running(self):
        state = ProjectState.default()
        out = DummyOutputDevice()
        engine = IsobarEngine(state, out)
        engine.load(state)
        engine.start()
        try:
            self.assertTrue(wait_until(lambda: any(e[0] == "note_on" for e in out.events)))
            engine.load(state)  # rebuild while running must not stop playback
            self.assertTrue(engine.is_running())
        finally:
            engine.stop()
        self.assertIn(("all_notes_off",), out.events)

    def test_current_step_advances_while_running(self):
        state = ProjectState.default()
        engine = IsobarEngine(state, DummyOutputDevice())
        engine.load(state)
        engine.start()
        try:
            self.assertTrue(wait_until(lambda: (engine.current_step() or 0) > 0))
        finally:
            engine.stop()


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestIsobarEngineDeterministic(unittest.TestCase):
    def test_muted_device_is_skipped(self):
        state = ProjectState.default()
        state.devices[0].muted = True
        out = DummyOutputDevice()
        engine = IsobarEngine(state, out)
        engine.load(state)
        tick_to(engine, 8.0)
        self.assertFalse(any(e[0] == "note_on" for e in out.events))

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
