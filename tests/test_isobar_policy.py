"""Isobar scheduling policy: lane diffing, restart requests, cached loop span, reaping.

Driven deterministically with clock.tick(); the playhead read is exercised with the
clock's running state and beat patched, so no thread or timing is involved.
"""

import unittest
from unittest import mock

from fakes import tick_to

from pushgen.core.state import ProjectState
from pushgen.engine.isobar_clock import IsobarClock
from pushgen.engine.isobar_engine import IsobarEngine
from pushgen.midi.output import DummyOutputDevice, FanoutOutputDevice, MidiOutputManager

try:
    import isobar  # noqa: F401

    HAVE_ISOBAR = True
except Exception:
    HAVE_ISOBAR = False


def rhythm_params(drum_pulses=(4, 3)):
    return {
        "type": "rhythm", "steps": 8, "rate": "1/16",
        "drums": [
            {"pulses": drum_pulses[0], "note": 36, "channel": 9},
            {"pulses": drum_pulses[1], "note": 38, "channel": 10},
        ],
    }


def make_engine(params=None):
    state = ProjectState.default()
    if params is not None:
        state.devices[0].clips[0].params = params
    engine = IsobarEngine(state, DummyOutputDevice())
    engine.load(state)
    return state, engine


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestClockRunState(unittest.TestCase):
    def test_clock_tracks_running_without_reading_timeline_attribute(self):
        clock = IsobarClock(120, DummyOutputDevice())
        self.assertFalse(clock.running)
        with mock.patch.object(clock.timeline, "start") as start, \
                mock.patch.object(clock.timeline, "stop") as stop:
            clock.start()
            self.assertTrue(clock.running)
            clock.start()  # idempotent
            start.assert_called_once_with()
            clock.stop()
            self.assertFalse(clock.running)
            clock.stop()  # idempotent
            stop.assert_called_once_with()


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestLaneDiff(unittest.TestCase):
    def test_unchanged_state_sync_launches_nothing(self):
        state, engine = make_engine(rhythm_params())
        with mock.patch.object(engine.clock, "launch") as launch:
            engine.apply_launch(0, 0.0)
        launch.assert_not_called()

    def test_changed_lane_only_is_relaunched(self):
        state, engine = make_engine(rhythm_params())
        state.devices[0].clips[0].params["drums"][1]["pulses"] = 5
        with mock.patch.object(engine.clock, "launch") as launch:
            engine.apply_launch(0, 0.0)
        self.assertEqual([c.args[0] for c in launch.call_args_list], ["0:drum1"])

    def test_explicit_restart_relaunches_unchanged_lanes(self):
        state, engine = make_engine(rhythm_params())
        with mock.patch.object(engine.clock, "launch") as launch:
            engine.apply_launch(0, 1.0, restart=True)
        self.assertEqual(sorted(c.args[0] for c in launch.call_args_list),
                         ["0:drum0", "0:drum1"])

    def test_output_target_change_relaunches_lanes(self):
        # Routed output: each project device gets its own slot target.
        state = ProjectState.default()
        manager = MidiOutputManager(count=8)
        engine = IsobarEngine(state, FanoutOutputDevice(manager))
        engine.load(state)
        state.devices[0].port = 3
        with mock.patch.object(engine.clock, "launch") as launch:
            engine.apply_launch(0, 0.0)
        self.assertEqual([c.args[0] for c in launch.call_args_list], ["0:lead"])

    def test_clamped_channel_is_a_no_op(self):
        state, engine = make_engine()
        state.devices[0].channel = 0
        with mock.patch.object(engine.clock, "launch") as launch:
            engine.apply_launch(0, 0.0)
        launch.assert_not_called()


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestPlayheadRead(unittest.TestCase):
    def _running(self, engine, beat):
        return (
            mock.patch.object(IsobarClock, "running", new_callable=mock.PropertyMock,
                              return_value=True),
            mock.patch.object(IsobarClock, "beat", new_callable=mock.PropertyMock,
                              return_value=beat),
        )

    def test_current_step_never_rebuilds_lanes(self):
        state, engine = make_engine()
        patches = self._running(engine, 3.0)
        with patches[0], patches[1], \
                mock.patch.object(engine, "_lanes_for", side_effect=AssertionError):
            for _ in range(50):
                engine.current_step()

    def test_step_wraps_on_cached_loop_span(self):
        state, engine = make_engine()  # 8-step euclid: span 8
        patches = self._running(engine, 3.0)  # 12 sixteenths
        with patches[0], patches[1]:
            self.assertEqual(engine.current_step(), 4)

    def test_longer_clip_sets_loop_span(self):
        state, engine = make_engine()
        state.devices[0].clips[0].params["steps"] = 16
        engine.apply_launch(0, 0.0)
        patches = self._running(engine, 3.0)
        with patches[0], patches[1]:
            self.assertEqual(engine.current_step(), 12)

    def test_stopped_clock_reports_no_step(self):
        state, engine = make_engine()
        self.assertIsNone(engine.current_step())


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestRetiringReap(unittest.TestCase):
    def test_stopped_lane_is_removed_once_its_boundary_passes(self):
        state, engine = make_engine()
        tick_to(engine, 1.5)
        state.devices[0].active_row = None  # stop on the next 1-beat boundary (beat 2.0)
        engine.apply_launch(0, 1.0, restart=True)
        self.assertEqual(engine.clock.keys(), {"0:lead"})  # silenced, not yet removed
        tick_to(engine, 2.5)
        patches = (
            mock.patch.object(IsobarClock, "running", new_callable=mock.PropertyMock,
                              return_value=True),
            mock.patch.object(IsobarClock, "beat", new_callable=mock.PropertyMock,
                              return_value=engine.clock.timeline.current_time),
        )
        with patches[0], patches[1]:
            engine.current_step()  # owner-thread tick reaps without any new launch
        self.assertEqual(engine.clock.keys(), set())


if __name__ == "__main__":
    unittest.main()
