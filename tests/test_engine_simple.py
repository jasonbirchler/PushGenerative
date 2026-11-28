import time
import unittest

from pushgen.config import NUM_STEPS
from pushgen.core.events import StepAdvanced, make_queue
from pushgen.core.state import ProjectState
from pushgen.engine.simple_engine import SimpleEngine, euclidean
from pushgen.midi.output import DummyOutputDevice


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
    def test_emits(self):
        state = ProjectState.default()
        state.tracks[0].steps[0].on = True
        out = DummyOutputDevice()
        engine = SimpleEngine(state, out, seed=1)
        engine.start()
        time.sleep(0.35)
        engine.stop()
        self.assertTrue(any(e[0] == "note_on" for e in out.events))

    def test_probability_zero_is_silent(self):
        state = ProjectState.default()
        for track in state.tracks:
            for s in track.steps:
                s.on = False
        state.tracks[0].steps[0].on = True
        state.tracks[0].steps[0].probability = 0.0
        out = DummyOutputDevice()
        engine = SimpleEngine(state, out, seed=1)
        engine.start()
        time.sleep(0.35)
        engine.stop()
        self.assertFalse(any(e[0] == "note_on" for e in out.events))

    def test_muted_track_is_silent(self):
        state = ProjectState.default()
        for track in state.tracks:
            for s in track.steps:
                s.on = False
        state.tracks[0].steps[0].on = True
        state.tracks[0].muted = True
        out = DummyOutputDevice()
        engine = SimpleEngine(state, out, seed=1)
        engine.start()
        time.sleep(0.35)
        engine.stop()
        self.assertFalse(any(e[0] == "note_on" for e in out.events))

    def test_seeded_determinism(self):
        def run(seed):
            state = ProjectState.default()
            for track in state.tracks:
                for s in track.steps:
                    s.on = True
                    s.probability = 0.5
            out = DummyOutputDevice()
            engine = SimpleEngine(state, out, seed=seed)
            for step in range(NUM_STEPS):
                engine._emit(step, step * 0.1)
            return out.events

        self.assertEqual(run(7), run(7))
        self.assertNotEqual(run(7), run(8))

    def test_step_events_enqueued(self):
        events = make_queue()
        engine = SimpleEngine(ProjectState.default(), DummyOutputDevice(),
                              seed=1, events=events)
        engine.start()
        time.sleep(0.35)
        engine.stop()
        seen = []
        while not events.empty():
            ev = events.get_nowait()
            if isinstance(ev, StepAdvanced):
                seen.append(ev.step)
        self.assertTrue(seen)
        self.assertEqual(engine.current_step(), seen[-1])

    def test_gate_release(self):
        state = ProjectState.default()
        for track in state.tracks:
            for s in track.steps:
                s.on = False
        state.tracks[0].steps[0].on = True
        out = DummyOutputDevice()
        engine = SimpleEngine(state, out, seed=1)
        engine.start()
        time.sleep(0.5)
        engine.stop()
        self.assertTrue(any(e[0] == "note_off" for e in out.events))


class TestProjectState(unittest.TestCase):
    def test_default_shape(self):
        state = ProjectState.default()
        self.assertEqual(len(state.tracks), 8)
        self.assertEqual(len(state.tracks[0].steps), NUM_STEPS)
        self.assertFalse(state.tracks[0].muted)


if __name__ == "__main__":
    unittest.main()
