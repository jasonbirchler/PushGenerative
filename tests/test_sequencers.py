import random
import unittest

from pushgen.config import NUM_STEPS
from pushgen.core.state import Clip, Device, ProjectState
from pushgen.sequencers import SEQUENCERS, get_sequencer
from pushgen.ui.display_model import build_display_model


class TestSequencerRegistry(unittest.TestCase):
    def test_all_prd_types_registered(self):
        self.assertEqual(set(SEQUENCERS), {"euclid", "arp", "turing", "vector", "lsystem"})

    def test_stub_types_emit_nothing(self):
        state = ProjectState.default()
        clip = Clip(col=0, row=0, sequencer="arp")
        device = Device(name="d", color="red")
        self.assertEqual(get_sequencer("arp").notes(clip, 0, device, state, random.Random(1)), [])
        self.assertEqual(get_sequencer("arp").length(clip), NUM_STEPS)


class TestDisplayModel(unittest.TestCase):
    def test_model_reflects_state(self):
        state = ProjectState.default()
        model = build_display_model(state, "note", playhead=2)
        self.assertEqual(model.title, "Note")
        self.assertEqual(model.playhead, 2)
        self.assertEqual(len(model.footer), 8)
        self.assertTrue(model.footer[0].active)
        self.assertFalse(model.footer[1].active)


if __name__ == "__main__":
    unittest.main()
