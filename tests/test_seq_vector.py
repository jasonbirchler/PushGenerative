"""M7 acceptance: Vector sequencer golden output and VictorVector pad layout."""

import unittest

from pushgen.config import NUM_STEPS, RATE_DIVISIONS, VECTOR_STEPS
from pushgen.core.scale import scale_pitch_classes
from pushgen.core.state import Clip, Device, ProjectState
from pushgen.sequencers import get_sequencer
from pushgen.sequencers.vector import cell_at_pad, vector_cells, vector_sequence


class P:
    def __init__(self, root=0, scale="major"):
        self.root = root
        self.scale = scale


def empty_cells():
    return [
        [
            {"note": 60, "active": False, "event": "none", "xt": 1, "x": 1, "yt": 1, "y": 0}
            for _ in range(5)
        ]
        for _ in range(5)
    ]


SEQ = get_sequencer("vector")

# VictorVector draws its 5x5 cells at 1-based grid columns/rows 3-7.
PAD_TABLE = {
    (2, 2): (0, 0), (3, 2): (1, 0), (4, 2): (2, 0), (5, 2): (3, 0), (6, 2): (4, 0),
    (2, 3): (0, 1), (3, 3): (1, 1), (4, 3): (2, 1), (5, 3): (3, 1), (6, 3): (4, 1),
    (2, 4): (0, 2), (3, 4): (1, 2), (4, 4): (2, 2), (5, 4): (3, 2), (6, 4): (4, 2),
    (2, 5): (0, 3), (3, 5): (1, 3), (4, 5): (2, 3), (5, 5): (3, 3), (6, 5): (4, 3),
    (2, 6): (0, 4), (3, 6): (1, 4), (4, 6): (2, 4), (5, 6): (3, 4), (6, 6): (4, 4),
}


class TestPadLayout(unittest.TestCase):
    def test_every_pad_matches_the_victorvector_table(self):
        for col in range(8):
            for row in range(8):
                self.assertEqual(cell_at_pad(col, row), PAD_TABLE.get((col, row)))

    def test_reference_corners(self):
        self.assertEqual(cell_at_pad(2, 2), (0, 0))
        self.assertEqual(cell_at_pad(6, 6), (4, 4))
        self.assertEqual(cell_at_pad(2, 6), (0, 4))
        self.assertEqual(cell_at_pad(6, 2), (4, 0))

    def test_outside_grid_is_ignored(self):
        for pad in ((0, 0), (1, 1), (7, 7), (7, 2), (2, 7)):
            self.assertIsNone(cell_at_pad(*pad))


class TestDefaults(unittest.TestCase):
    def test_default_cells_match_the_victorvector_initializer(self):
        cells = vector_cells({})
        for x in range(5):
            for y in range(5):
                cell = cells[x][y]
                self.assertEqual(cell["note"], min(96, max(24, 36 + 12 * x + 2 * y)))
                self.assertEqual(cell["active"], ((x + 1) + (y + 1)) % 3 != 0)
                self.assertEqual(
                    (cell["xt"], cell["x"], cell["yt"], cell["y"]), (1, 1, 1, 0)
                )
                self.assertEqual(cell["event"], "none")

    def test_default_golden_sequence(self):
        self.assertEqual(
            vector_sequence({}, P(), steps=8),
            [None, 60, 72, None, 36, None, 60, 72],
        )


class TestPlayback(unittest.TestCase):
    def test_steps_limit_the_capture(self):
        self.assertEqual(len(vector_sequence({}, P(), steps=3)), 3)
        self.assertEqual(len(vector_sequence({}, P())), VECTOR_STEPS)

    def test_move_vectors_wrap_around_the_grid(self):
        cells = empty_cells()
        cells[0][0].update(active=True, note=60)
        cells[4][0].update(active=True, note=67)
        self.assertEqual(
            vector_sequence({"cells": cells}, P(), steps=8),
            [None, None, None, 67, 60, None, None, None],
        )

    def test_inactive_cells_are_rests(self):
        cells = empty_cells()
        cells[0][0].update(active=True, note=60, x=0, y=0)
        cells[1][0].update(active=False, note=62)
        self.assertEqual(vector_sequence({"cells": cells}, P(), steps=3), [60, 60, 60])

    def test_clock_vectors_gate_movement(self):
        cells = empty_cells()
        for x in range(5):
            cells[x][0].update(active=True, note=(60, 62, 64, 65, 67)[x])
        cells[0][0].update(xt=2, x=1)
        # Cell (0,0) moves only on even ticks, so the walk lingers there at tick 7.
        self.assertEqual(
            vector_sequence({"cells": cells}, P(), steps=8),
            [60, 62, 64, 65, 67, 60, 60, 62],
        )

    def test_reset_event_returns_to_the_reset_position(self):
        cells = empty_cells()
        cells[0][0].update(active=True, note=60)
        cells[1][0].update(active=True, note=62)
        cells[2][0].update(event="reset")
        self.assertEqual(
            vector_sequence({"cells": cells}, P(), steps=6),
            [62, None, 62, None, 62, None],
        )

    def test_random_step_is_reproducible_for_a_seed(self):
        cells = empty_cells()
        cells[0][0].update(active=True, note=60, x=0, y=0, event="random step")
        params = {"cells": cells, "seed": 1}
        first = vector_sequence(params, P(), steps=16)
        self.assertEqual(first, vector_sequence(params, P(), steps=16))
        self.assertNotEqual(first, vector_sequence({**params, "seed": 2}, P(), steps=16))


class TestScaleLock(unittest.TestCase):
    def test_every_emitted_note_is_in_scale(self):
        cells = empty_cells()
        for x in range(5):
            for y in range(5):
                cells[x][y].update(active=True, note=(x * 25 + y * 5) % 128)
        for root in (0, 2, 7, 11):
            for scale in ("major", "minor"):
                pcs = scale_pitch_classes(root, scale)
                project = P(root, scale)
                for note in vector_sequence({"cells": cells}, project):
                    if note is not None:
                        self.assertIn(note % 12, pcs)


class TestLane(unittest.TestCase):
    def test_lane_covers_the_capture_on_the_device_channel(self):
        device = Device(name="d", color="red", channel=3)
        clip = Clip(col=0, row=0, sequencer="vector")
        lanes = SEQ.lanes(clip, device, P())
        self.assertEqual(len(lanes), 1)
        self.assertEqual(lanes[0].channel, 3)
        self.assertEqual(len(lanes[0].notes), VECTOR_STEPS)
        self.assertEqual(lanes[0].division, RATE_DIVISIONS["1/16"])
        self.assertEqual(SEQ.length(clip), VECTOR_STEPS)
        self.assertNotEqual(SEQ.length(clip), NUM_STEPS)

    def test_rate_sets_division(self):
        device = Device(name="d", color="red")
        clip = Clip(col=0, row=0, sequencer="vector", params={"rate": "1/8"})
        self.assertEqual(SEQ.lanes(clip, device, P())[0].division, RATE_DIVISIONS["1/8"])

    def test_default_project_state_is_usable(self):
        state = ProjectState.default()
        notes = vector_sequence({}, state, steps=8)
        self.assertTrue(any(note is not None for note in notes))


if __name__ == "__main__":
    unittest.main()
