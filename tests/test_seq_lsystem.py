"""M8 acceptance: L-System expansion, golden note sequences, and scale lock."""

import unittest

from pushgen.config import (
    LSYSTEM_MAX_SENTENCE_LENGTH,
    LSYSTEM_PRESETS,
    LSYSTEM_STEPS,
    RATE_DIVISIONS,
)
from pushgen.core.scale import scale_pitch_classes
from pushgen.core.state import Clip, Device, ProjectState
from pushgen.sequencers import get_sequencer
from pushgen.sequencers.lsystem import (
    LSystemSequencer,
    expand_sentence,
    generation_for,
    lsystem_sequence,
    preset,
    preset_for,
    scale_notes,
    sentence_notes,
)


class P:
    def __init__(self, root=0, scale="major"):
        self.root = root
        self.scale = scale


SEQ = get_sequencer("lsystem")

# Golden sentences at one representative generation per rule set.
GOLDEN_SENTENCES = {
    ("daisy", 0): "F++F++F++F++F++F",
    ("bush", 1): "FF+[+F-F-F]-[-F+F+F]",
    ("sierpinski", 1): "F--F--F--G--F--F--F--G--F--F--F--G",
    ("levy", 2): "--F++F-++-F++F--",
    ("hilbert", 1): "+YF-XFX-FY+",
    ("abop", 1): "G[+F]G[-F]+F",
    ("staghorn", 0): "F[!A][!A]",
    ("minimal", 3): "F+F+F+F+F+F+F+F",
}

# Golden string-to-note sequences (seed 0, C major) for every generation.
GOLDEN_NOTES = {
    "daisy": {
        0: [69, 76, 83, 48, 55, 62],
        1: [69, 76, 83, 83, 79, 86, 52, 59, 65, 65, 62, 69, 76, 83, 48, 48, 86, 52,
            59, 65, 72, 72, 69, 76, 83, 48, 55, 55, 52, 59, 65, 72, 79, 79, 76, 83],
        2: [69, 76, 83, 83, 79, 86, 52, 59, 65, 65, 62, 69, 76, 83, 48, 48, 86, 52,
            52, 59, 65, 65, 62, 69, 65, 72, 79, 79, 76, 83, 48, 55, 62, 62, 59, 65,
            72, 79, 86, 86, 83, 48, 55, 62, 69, 69, 65, 72, 79, 86, 52, 52, 48, 55,
            55, 62, 69, 69, 65, 72, 69, 76, 83, 83, 79, 86, 52, 59, 65, 65, 62, 69,
            76, 83, 48, 48, 86, 52, 59, 65, 72, 72, 69, 76, 83, 48, 55, 55, 52, 59,
            59, 65, 72, 72, 69, 76, 72, 79, 86, 86, 83, 48, 55, 62, 69, 69, 65, 72,
            79, 86, 52, 52, 48, 55, 62],
    },
    "bush": {
        0: [69],
        1: [69, 69, 76, 72, 69, 65, 69, 72],
        2: [69, 69, 76, 72, 69, 65, 69, 72, 69, 69, 76, 72, 69, 65, 69, 72, 76, 76,
            83, 79, 76, 72, 76, 79, 72, 72, 79, 76, 72, 69, 72, 76, 69, 69, 76, 72,
            69, 65, 69, 72, 65, 65, 72, 69, 65, 62, 65, 69, 69, 69, 76, 72, 69, 65,
            69, 72, 72, 72, 79, 76, 72, 69, 72, 76],
    },
    "sierpinski": {
        0: [69, 55, 83],
        1: [69, 55, 83, None, 55, 83, 69, None, 83, 69, 55, None],
        2: [69, 55, 83, None, 55, 83, 69, None, 83, 69, 55, None, None, None, 55, 83,
            69, None, 83, 69, 55, None, 69, 55, 83, None, None, None, 83, 69, 55, None,
            69, 55, 83, None, 55, 83, 69, None, None, None],
    },
    "levy": {
        0: [69],
        1: [64, 74],
        2: [59, 69, 69, 79],
        3: [53, 64, 64, 74, 64, 74, 74, 84],
        4: [48, 59, 59, 69, 59, 69, 69, 79, 59, 69, 69, 79, 69, 79, 79, 48],
    },
    "hilbert": {
        0: [],
        1: [77, 69, 60],
        2: [69, 77, 86, 77, 77, 69, 60, 69, 77, 69, 60, 60, 52, 60, 69],
        3: [77, 69, 60, 69, 69, 77, 86, 77, 69, 77, 86, 86, 53, 86, 77, 77, 69, 77,
            86, 77, 77, 69, 60, 69, 77, 69, 60, 60, 52, 60, 69, 69, 69, 77, 86, 77,
            77, 69, 60, 69, 77, 69, 60, 60, 52, 60, 69, 60, 60, 52, 84, 52, 52, 60,
            69, 60, 52, 60, 69, 69, 77, 69, 60],
    },
    "abop": {
        0: [69],
        1: [None, 72, None, 65, 72],
        2: [None, None, None, 76, None, 69, 76, None, None, None, 69, None, 62, 69,
            None, 76, None, 69, 76],
        3: [None, None, None, None, None, None, None, 79, None, 72, 79, None, None,
            None, 72, None, 65, 72, None, 79, None, 72, 79, None, None, None, None,
            None, None, None, 72, None, 65, 72, None, None, None, 65, None, 59, 65,
            None, 72, None, 65, 72, None, None, None, 79, None, 72, 79, None, None,
            None, 72, None, 65, 72, None, 79, None, 72, 79],
    },
    "staghorn": {
        0: [69],
        1: [69, 76, 81, 81, 81, 72, 84, 84, 84],
        2: [69, 76, 77, 84, 84, 84, 81, 52, 52, 52, 81, 81, 77, 86, 81, 81, 86, 62,
            60, 72, 72, 72, 64, 64, 64, 64, 64, 64, 67, 60, 64, 72, 69],
    },
}


class TestExpansion(unittest.TestCase):
    def test_every_preset_has_an_axiom_and_rules(self):
        for name, raw in LSYSTEM_PRESETS.items():
            self.assertTrue(raw["axiom"], name)
            self.assertTrue(raw["rules"], name)

    def test_golden_sentences(self):
        for (name, generation), expected in GOLDEN_SENTENCES.items():
            p = preset(name)
            self.assertEqual(expand_sentence(p.axiom, p.rules, generation), expected)

    def test_every_generation_is_deterministic_and_capped(self):
        for name in LSYSTEM_PRESETS:
            p = preset(name)
            for generation in range(p.max_generations + 1):
                first = expand_sentence(p.axiom, p.rules, generation)
                second = expand_sentence(p.axiom, p.rules, generation)
                self.assertEqual(first, second)
                self.assertLessEqual(len(first), LSYSTEM_MAX_SENTENCE_LENGTH)

    def test_generation_is_clamped_to_the_preset_range(self):
        p = preset("levy")
        self.assertEqual(generation_for(p, {"generation": -3}), 0)
        self.assertEqual(generation_for(p, {"generation": 99}), p.max_generations)
        self.assertEqual(generation_for(p, {"generation": "bad"}), 2)
        self.assertEqual(generation_for(p, {}), 2)

    def test_unknown_preset_falls_back_to_the_default(self):
        self.assertEqual(preset_for({"preset": "no-such-plant"}).name, "daisy")
        self.assertEqual(preset_for({}).name, "daisy")


class TestGoldenNotes(unittest.TestCase):
    def test_golden_sequences_for_every_rule_set_and_generation(self):
        project = P()
        for name, by_generation in GOLDEN_NOTES.items():
            p = preset(name)
            for generation, expected in by_generation.items():
                sentence = expand_sentence(p.axiom, p.rules, generation)
                self.assertEqual(
                    sentence_notes(sentence, p, project, seed=0),
                    expected,
                    f"{name} generation {generation}",
                )

    def test_minimal_preset_for_every_generation(self):
        p = preset("minimal")
        for generation in range(p.max_generations + 1):
            sentence = expand_sentence(p.axiom, p.rules, generation)
            notes = sentence_notes(sentence, p, P(), seed=0)
            self.assertEqual(notes, [69] * sentence.count("F"))

    def test_sequence_repeats_into_a_fixed_length_lane(self):
        params = {"preset": "levy", "generation": 2}
        expected = [59, 69, 69, 79]
        notes = lsystem_sequence(params, P(), steps=10)
        self.assertEqual(notes, (expected * 3)[:10])

    def test_sequence_starts_with_the_sentence_and_is_full_length(self):
        notes = lsystem_sequence({"preset": "bush", "generation": 1}, P(), steps=5)
        self.assertEqual(notes, [69, 69, 76, 72, 69])

    def test_empty_sentence_captures_as_rests(self):
        self.assertEqual(lsystem_sequence({"preset": "hilbert", "generation": 0}, P(),
                                          steps=4), [None] * 4)

    def test_seed_makes_random_angles_reproducible(self):
        params = {"preset": "staghorn", "generation": 2, "seed": 7}
        self.assertEqual(lsystem_sequence(params, P()), lsystem_sequence(params, P()))
        self.assertNotEqual(
            lsystem_sequence(params, P()),
            lsystem_sequence({**params, "seed": 8}, P()),
        )

    def test_note_scalar_scales_the_angle_step(self):
        sentence = "F+F"
        p = preset("daisy")
        low = sentence_notes(sentence, p, P(), note_scalar=0)
        high = sentence_notes(sentence, p, P(), note_scalar=10)
        self.assertEqual(low, [69, 69])
        self.assertNotEqual(low, high)


class TestScaleLock(unittest.TestCase):
    def test_every_emitted_note_is_in_the_project_scale(self):
        for name in LSYSTEM_PRESETS:
            p = preset(name)
            sentence = expand_sentence(p.axiom, p.rules, p.max_generations)
            for root in (0, 2, 7, 11):
                for scale in ("major", "minor"):
                    pitch_classes = scale_pitch_classes(root, scale)
                    for note in sentence_notes(sentence, p, P(root, scale), seed=0):
                        if note is not None:
                            self.assertIn(note % 12, pitch_classes)

    def test_scale_run_follows_project_root_and_scale(self):
        self.assertEqual(scale_notes(P(0, "major"))[:3], (48, 50, 52))
        self.assertEqual(scale_notes(P(0, "minor"))[:3], (48, 50, 51))
        self.assertEqual(scale_notes(P(7, "major"))[:3], (55, 57, 59))
        self.assertEqual(len(scale_notes(P())), 24)

    def test_notes_stay_inside_the_scale_run(self):
        notes = [n for n in lsystem_sequence({"preset": "daisy"}, P()) if n is not None]
        low, high = min(notes), max(notes)
        self.assertGreaterEqual(low, 48)
        self.assertLessEqual(high, 88)


class TestLane(unittest.TestCase):
    def test_lsystem_is_registered(self):
        self.assertIsInstance(SEQ, LSystemSequencer)
        self.assertEqual(SEQ.key, "lsystem")

    def test_lane_covers_the_capture_on_the_device_channel(self):
        device = Device(name="d", color="red", channel=3)
        clip = Clip(col=0, row=0, sequencer="lsystem")
        lanes = SEQ.lanes(clip, device, P())
        self.assertEqual(len(lanes), 1)
        self.assertEqual(lanes[0].name, "lsystem")
        self.assertEqual(lanes[0].channel, 3)
        self.assertEqual(len(lanes[0].notes), LSYSTEM_STEPS)
        self.assertEqual(lanes[0].division, RATE_DIVISIONS["1/16"])
        self.assertEqual(SEQ.length(clip), LSYSTEM_STEPS)

    def test_rate_sets_division(self):
        device = Device(name="d", color="red")
        clip = Clip(col=0, row=0, sequencer="lsystem", params={"rate": "1/8"})
        self.assertEqual(SEQ.lanes(clip, device, P())[0].division, RATE_DIVISIONS["1/8"])

    def test_default_project_params_emit_notes(self):
        state = ProjectState.default()
        notes = lsystem_sequence({}, state, steps=8)
        self.assertTrue(any(note is not None for note in notes))


if __name__ == "__main__":
    unittest.main()
