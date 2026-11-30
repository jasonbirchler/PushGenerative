"""Differential tests: each optimised routine must equal the original algorithm.

The oracles below are verbatim copies of the pre-refactor implementations. They are the
specification for seeded output: any divergence changes what the user hears or sees.
"""

import itertools
import random
import unittest
from unittest.mock import patch

from pushgen.config import LSYSTEM_PRESETS, SCALES, TURING_NOTE_BASE
from pushgen.core.scale import scale_pitch_classes, snap_to_scale
from pushgen.core.state import Clip, Device
from pushgen.sequencers.lsystem import _random_angles, expand_sentence
from pushgen.sequencers.turing import turing_sequence


class _Project:
    def __init__(self, root, scale):
        self.root = root
        self.scale = scale


# --- Turing: original list-based register -----------------------------------------------

def _oracle_turing(length, pct, octaves, seed, root, scale, steps):
    def clamp(v, lo, hi):
        return max(lo, min(hi, v))

    rng = random.Random(seed)
    register = [rng.randint(0, 1) for _ in range(length)]
    flip_chance = pct / 100.0
    span = octaves * 12
    max_value = (1 << length) - 1
    notes = []
    for _ in range(steps):
        value = 0
        for bit in register:
            value = (value << 1) | bit
        raw = TURING_NOTE_BASE + round(span * value / max_value)
        notes.append(clamp(snap_to_scale(raw, root, scale), 0, 127))
        outgoing = register.pop(0)
        injected = outgoing ^ (1 if rng.random() < flip_chance else 0)
        register.append(injected)
    return notes


class TestTuringRegister(unittest.TestCase):
    def test_matches_original_across_seeds_lengths_and_probabilities(self):
        rng = random.Random(1234)
        for _ in range(400):
            length = rng.randint(2, 16)
            pct = rng.choice([0, 1, 50, 99, 100, rng.randint(0, 100)])
            octaves = rng.randint(1, 4)
            seed = rng.randint(0, 10_000)
            root = rng.randint(0, 11)
            scale = rng.choice(sorted(SCALES))
            steps = rng.randint(1, 80)
            params = {"length": length, "probability": pct, "octaves": octaves, "seed": seed}
            with self.subTest(length=length, pct=pct, seed=seed, steps=steps):
                self.assertEqual(
                    turing_sequence(params, _Project(root, scale), steps=steps),
                    _oracle_turing(length, pct, octaves, seed, root, scale, steps),
                )

    def test_memoised_result_is_stable_and_defensive(self):
        params = {"length": 8, "probability": 50, "octaves": 2, "seed": 3}
        first = turing_sequence(params, _Project(0, "major"))
        first.append(999)  # callers mutating their copy must not poison the cache
        self.assertEqual(turing_sequence(params, _Project(0, "major")),
                         _oracle_turing(8, 50, 2, 3, 0, "major", 8))


# --- L-system: original rewrite-then-truncate ----------------------------------------------

def _oracle_expand(axiom, rules, generations, max_length):
    rule_map = dict(rules)
    sentence = axiom
    for _ in range(max(0, int(generations))):
        sentence = "".join(rule_map.get(char, char) for char in sentence)
        if len(sentence) >= max_length:
            sentence = sentence[:max_length]
            break
    return sentence


class TestLSystemExpansion(unittest.TestCase):
    def test_capped_prefix_build_equals_full_rewrite_then_truncate(self):
        for name, preset in LSYSTEM_PRESETS.items():
            rules = preset["rules"]
            for generations in range(0, preset["max_generations"] + 3):
                for max_length in (1, 2, 5, 17, 64, 300):
                    with self.subTest(preset=name, gen=generations, cap=max_length):
                        self.assertEqual(
                            expand_sentence(preset["axiom"], rules, generations, max_length),
                            _oracle_expand(preset["axiom"], rules, generations, max_length),
                        )

    def test_generation_zero_is_the_axiom_even_when_longer_than_cap(self):
        self.assertEqual(expand_sentence("ABCDEF", (), 0, 3), "ABCDEF")
        self.assertEqual(_oracle_expand("ABCDEF", (), 0, 3), "ABCDEF")


class TestLazyRandomAngles(unittest.TestCase):
    def test_on_demand_stream_equals_original_eager_list(self):
        import math

        from pushgen.config import LSYSTEM_RANDOM_ANGLE_MAX
        for seed in range(25):
            rng = random.Random(seed)
            eager = [
                math.radians(rng.uniform(0, LSYSTEM_RANDOM_ANGLE_MAX) * rng.choice((-1, 1)))
                for _ in range(40)
            ]
            stream = _random_angles(seed)
            with self.subTest(seed=seed):
                self.assertEqual([next(stream) for _ in range(40)], eager)


# --- Free-row selection: original list-based version ---------------------------------------

def _oracle_free_row(used_rows):
    from pushgen.config import GRID
    used = set(used_rows)
    free = [row for row in range(GRID) if row not in used]
    if not free:
        return None
    last = max(used) if used else -1
    after = [row for row in free if row > last]
    return after[0] if after else free[0]


class TestNextFreeRow(unittest.TestCase):
    def test_matches_original_for_every_occupancy_subset(self):
        from pushgen.config import GRID
        for mask in range(1 << GRID):
            used = [row for row in range(GRID) if mask >> row & 1]
            device = Device(name="d", color="red",
                            clips=[Clip(col=0, row=row) for row in used])
            with self.subTest(used=used):
                self.assertEqual(device.next_free_row(), _oracle_free_row(used))


# --- Scale pitch classes: memoised, same set --------------------------------------------

class TestScaleMemo(unittest.TestCase):
    def test_memoised_sets_equal_direct_computation(self):
        for root, name in itertools.product(range(12), sorted(SCALES)):
            direct = frozenset((root + d) % 12 for d in SCALES[name])
            with self.subTest(root=root, scale=name):
                self.assertEqual(scale_pitch_classes(root, name), direct)
        self.assertIs(scale_pitch_classes(0, "major"), scale_pitch_classes(0, "major"))

    def test_changed_scale_definition_changes_cache_key(self):
        before = scale_pitch_classes(0, "major")
        with patch.dict(SCALES, {"major": (0, 1, 3, 5, 6, 8, 10)}):
            self.assertEqual(scale_pitch_classes(0, "major"), frozenset({0, 1, 3, 5, 6, 8, 10}))
        self.assertEqual(scale_pitch_classes(0, "major"), before)


if __name__ == "__main__":
    unittest.main()
