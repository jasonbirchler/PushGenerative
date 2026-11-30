import unittest

from fakes import wait_until

from pushgen.config import NUM_STEPS
from pushgen.core.events import StepAdvanced, make_queue
from pushgen.core.state import ProjectState
from pushgen.engine.simple_engine import SimpleEngine, euclidean
from pushgen.midi.output import DummyOutputDevice


def silence(state):
    clip = state.devices[0].clips[0]
    clip.params["pulses"] = 0
    return clip


class TestEuclidean(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(sum(euclidean(3, 8)), 3)
        self.assertEqual(len(euclidean(5, 16)), 16)
        self.assertEqual(euclidean(0, 8), [0] * 8)
        self.assertEqual(euclidean(8, 8), [1] * 8)


class TestDummyOutput(unittest.TestCase):
    def test_records(self):
        out = DummyOutputDevice()
        out.note_on(note=60, velocity=100, channel=0)
        out.note_off(note=60, channel=0)
        self.assertEqual(out.events[0], ("note_on", 60, 100, 0))
        self.assertEqual(out.events[1][0], "note_off")


class TestSimpleEngine(unittest.TestCase):
    """Lifecycle tests wait for observable events; silence/mute checks are deterministic."""

    def test_emits(self):
        out = DummyOutputDevice()
        engine = SimpleEngine(ProjectState.default(), out, seed=1)
        engine.start()
        try:
            self.assertTrue(wait_until(lambda: any(e[0] == "note_on" for e in out.events)))
        finally:
            engine.stop()

    def test_zero_pulses_is_silent(self):
        state = ProjectState.default()
        silence(state)
        out = DummyOutputDevice()
        engine = SimpleEngine(state, out, seed=1)
        for step in range(NUM_STEPS):
            engine._emit(step, step * 0.1)
        self.assertFalse(any(e[0] == "note_on" for e in out.events))

    def test_muted_device_is_silent(self):
        state = ProjectState.default()
        state.devices[0].muted = True
        out = DummyOutputDevice()
        engine = SimpleEngine(state, out, seed=1)
        for step in range(NUM_STEPS):
            engine._emit(step, step * 0.1)
        self.assertFalse(any(e[0] == "note_on" for e in out.events))

    def test_deterministic_output(self):
        def run():
            state = ProjectState.default()
            out = DummyOutputDevice()
            engine = SimpleEngine(state, out, seed=7)
            for step in range(NUM_STEPS):
                engine._emit(step, step * 0.1)
            return out.events

        self.assertEqual(run(), run())

    def test_step_events_enqueued(self):
        events = make_queue()
        engine = SimpleEngine(ProjectState.default(), DummyOutputDevice(),
                              seed=1, events=events)
        seen = []

        def drain_steps():
            while not events.empty():
                event = events.get_nowait()
                if isinstance(event, StepAdvanced):
                    seen.append(event.step)
            return bool(seen)

        engine.start()
        try:
            self.assertTrue(wait_until(drain_steps))
        finally:
            engine.stop()
        drain_steps()
        self.assertEqual(engine.current_step(), seen[-1])

    def test_gate_release(self):
        out = DummyOutputDevice()
        engine = SimpleEngine(ProjectState.default(), out, seed=1)
        engine.start()
        try:
            self.assertTrue(wait_until(lambda: any(e[0] == "note_off" for e in out.events)))
        finally:
            engine.stop()


class TestProjectState(unittest.TestCase):
    def test_default_shape(self):
        state = ProjectState.default()
        self.assertEqual(len(state.devices), 8)
        clip = state.active_clip(state.devices[0])
        self.assertIsNotNone(clip)
        self.assertEqual(clip.params["steps"], NUM_STEPS)
        self.assertFalse(state.devices[0].muted)


if __name__ == "__main__":
    unittest.main()
