"""M6 acceptance: Turing machine reproducibility, lock, scale lock, and wiring."""

import unittest

from fakes import RecordingEngine

from pushgen.config import (
    NUM_STEPS,
    TURING_DEFAULT_LENGTH,
    TURING_DEFAULT_OCTAVES,
    TURING_DEFAULT_PROBABILITY,
    TURING_DEFAULT_RATE,
    TURING_MAX_LENGTH,
    TURING_MIN_LENGTH,
)
from pushgen.core.conductor import Conductor
from pushgen.core.events import EncoderRotated, PadPressed
from pushgen.core.scale import scale_pitch_classes
from pushgen.core.state import Clip, Device, ProjectState
from pushgen.engine.simple_engine import SimpleEngine
from pushgen.sequencers import get_sequencer
from pushgen.sequencers.turing import (
    probability,
    register_length,
    turing_sequence,
)
from pushgen.ui.display_model import build_display_model
from pushgen.ui.modes import NOTE
from pushgen.ui.render import Renderer


class P:
    def __init__(self, root=0, scale="major"):
        self.root = root
        self.scale = scale


def turing_clip(params):
    return Clip(col=0, row=0, sequencer="turing", params=params)


SEQ = get_sequencer("turing")


class TestReproducibility(unittest.TestCase):
    def test_fixed_seed_is_reproducible(self):
        params = {"seed": 7, "probability": TURING_DEFAULT_PROBABILITY, "length": 8}
        self.assertEqual(turing_sequence(params, P()), turing_sequence(params, P()))

    def test_different_seeds_differ_at_mid_probability(self):
        base = {"probability": 50, "length": 8}
        first = turing_sequence({**base, "seed": 1}, P())
        second = turing_sequence({**base, "seed": 2}, P())
        self.assertNotEqual(first, second)

    def test_sequence_has_one_note_per_step(self):
        params = {"seed": 0, "length": 8}
        self.assertEqual(len(turing_sequence(params, P())), 8)
        self.assertEqual(len(turing_sequence(params, P(), steps=20)), 20)


class TestLock(unittest.TestCase):
    def test_probability_zero_freezes_the_loop(self):
        length = 8
        params = {"seed": 3, "probability": 0, "length": length}
        sequence = turing_sequence(params, P(), steps=4 * length)
        self.assertEqual(sequence[: 2 * length], sequence[2 * length:])

    def test_probability_hundred_freezes_the_loop(self):
        length = 8
        params = {"seed": 3, "probability": 100, "length": length}
        sequence = turing_sequence(params, P(), steps=4 * length)
        self.assertEqual(sequence[: 2 * length], sequence[2 * length:])

    def test_mid_probability_evolves(self):
        length = 8
        params = {"seed": 3, "probability": 50, "length": length}
        sequence = turing_sequence(params, P(), steps=4 * length)
        self.assertNotEqual(sequence[: 2 * length], sequence[2 * length:])


class TestScaleLock(unittest.TestCase):
    def test_every_note_is_in_scale(self):
        for root in (0, 2, 7, 11):
            for scale in ("major", "minor"):
                pcs = scale_pitch_classes(root, scale)
                for prob in (0, 25, 50, 75, 100):
                    params = {"seed": 5, "probability": prob, "length": 12, "octaves": 4}
                    for note in turing_sequence(params, P(root, scale), steps=48):
                        self.assertIn(note % 12, pcs)

    def test_default_sequence_lane(self):
        device = Device(name="d", color="red", channel=2)
        lane = SEQ.lanes(turing_clip({}), device, P())[0]
        self.assertEqual(lane.channel, 2)
        self.assertEqual(len(lane.notes), TURING_DEFAULT_LENGTH)
        self.assertEqual(lane.division, 1)
        self.assertNotIn(None, lane.notes)


class TestParams(unittest.TestCase):
    def test_length_is_clamped(self):
        self.assertEqual(register_length({"length": 0}), TURING_MIN_LENGTH)
        self.assertEqual(register_length({"length": 99}), TURING_MAX_LENGTH)

    def test_probability_is_clamped(self):
        self.assertEqual(probability({"probability": -5}), 0)
        self.assertEqual(probability({"probability": 500}), 100)

    def test_rate_sets_division(self):
        lane = SEQ.lanes(
            turing_clip({"rate": "1/8"}), Device(name="d", color="red"), P()
        )[0]
        self.assertEqual(lane.division, 2)

    def test_length_controls_step_count(self):
        clip = turing_clip({"length": 12})
        self.assertEqual(SEQ.length(clip), 12)
        self.assertEqual(len(SEQ.lanes(clip, Device(name="d", color="red"), P())[0].notes), 12)


class TestNoteView(unittest.TestCase):
    def make_conductor(self, params):
        state = ProjectState.default()
        clip = turing_clip(params)
        state.devices[0].clips = [clip]
        state.devices[0].active_row = 0
        conductor = Conductor(state, RecordingEngine(state), Renderer())
        conductor.modes.set(NOTE)
        return conductor, clip

    def test_encoders_edit_probability_length_rate_octaves(self):
        conductor, clip = self.make_conductor({})
        conductor.handle(EncoderRotated("Track1 Encoder", 5))
        conductor.handle(EncoderRotated("Track2 Encoder", 2))
        conductor.handle(EncoderRotated("Track3 Encoder", 1))
        conductor.handle(EncoderRotated("Track4 Encoder", 1))
        self.assertEqual(clip.params["probability"], TURING_DEFAULT_PROBABILITY + 5)
        self.assertEqual(clip.params["length"], TURING_DEFAULT_LENGTH + 2)
        self.assertEqual(clip.params["rate"], "1/8")
        # Edits start from the same default the header displays (TURING_DEFAULT_OCTAVES).
        self.assertEqual(clip.params["octaves"], TURING_DEFAULT_OCTAVES + 1)

    def test_encoders_clamp_at_ends(self):
        conductor, clip = self.make_conductor(
            {"probability": 0, "length": TURING_MAX_LENGTH,
             "rate": TURING_DEFAULT_RATE, "octaves": 1}
        )
        conductor.handle(EncoderRotated("Track1 Encoder", -1))
        conductor.handle(EncoderRotated("Track2 Encoder", 1))
        conductor.handle(EncoderRotated("Track3 Encoder", -1))
        conductor.handle(EncoderRotated("Track4 Encoder", -1))
        self.assertEqual(clip.params["probability"], 0)
        self.assertEqual(clip.params["length"], TURING_MAX_LENGTH)
        self.assertEqual(clip.params["rate"], TURING_DEFAULT_RATE)
        self.assertEqual(clip.params["octaves"], 1)

    def test_pads_do_not_toggle_notes(self):
        conductor, clip = self.make_conductor({})
        conductor.handle(PadPressed(4, 4, 100))
        self.assertNotIn("notes", clip.params)

    def test_display_header_shows_turing_params(self):
        state = ProjectState.default()
        clip = turing_clip(
            {"probability": 80, "length": 6, "rate": "1/8", "octaves": 3, "seed": 1}
        )
        state.devices[0].clips = [clip]
        state.devices[0].active_row = 0
        model = build_display_model(state, NOTE, playhead=0, device_index=0)
        self.assertEqual([cell.label for cell in model.header[:4]], ["Prob", "Len", "Rate", "Oct"])
        self.assertEqual([cell.value for cell in model.header[:4]], ["80", "6", "1/8", "3"])
        self.assertEqual(len(model.notes), 6)


class TestEngineEmission(unittest.TestCase):
    def test_simple_engine_plays_turing_notes(self):
        state = ProjectState.default()
        device = state.devices[0]
        device.channel = 4
        device.clips = [turing_clip({"seed": 0, "length": NUM_STEPS})]
        device.active_row = 0

        class Out:
            def __init__(self):
                self.events = []

            def note_on(self, note, velocity, channel):
                self.events.append((note, channel))

            def note_off(self, note, channel):
                pass

        from pushgen.core.events import make_queue

        engine = SimpleEngine(state, Out(), seed=0, events=make_queue())
        engine._emit(0, 0.0)
        self.assertEqual(len(engine.output.events), 1)
        note, channel = engine.output.events[0]
        self.assertEqual(channel, 4)
        self.assertIn(note % 12, scale_pitch_classes(state.root, state.scale))


if __name__ == "__main__":
    unittest.main()
