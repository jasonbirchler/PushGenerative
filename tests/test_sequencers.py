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
        for key in ("turing", "vector", "lsystem"):
            clip = Clip(col=0, row=0, sequencer=key)
            device = Device(name="d", color="red")
            self.assertEqual(
                get_sequencer(key).notes(clip, 0, device, state, random.Random(1)), []
            )
            self.assertEqual(get_sequencer(key).length(clip), NUM_STEPS)


class TestDisplayModel(unittest.TestCase):
    def test_model_reflects_state(self):
        state = ProjectState.default()
        model = build_display_model(state, "note", playhead=2)
        self.assertEqual(model.title, "Note")
        self.assertEqual(model.playhead, 2)
        self.assertEqual(len(model.header), 8)
        self.assertEqual(model.header[0].label, "Type")
        self.assertEqual(len(model.footer), 8)
        self.assertTrue(model.footer[0].active)
        self.assertFalse(model.footer[1].active)

    def test_model_shows_active_clip_notes_and_device_accent(self):
        state = ProjectState.default()
        model = build_display_model(state, "note", playhead=0, device_index=0)
        self.assertEqual(model.notes, tuple(state.devices[0].clips[0].params["notes"]))
        self.assertEqual(model.accent, state.devices[0].color)


if __name__ == "__main__":
    unittest.main()
