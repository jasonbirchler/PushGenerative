"""M5 acceptance: Arp sequencer golden sequences, scale lock, and Note-view wiring."""

import unittest

from pushgen.config import RATE_DIVISIONS
from pushgen.core.conductor import Conductor
from pushgen.core.events import EncoderRotated, PadPressed
from pushgen.core.scale import scale_pitch_classes
from pushgen.core.state import Clip, Device, ProjectState
from pushgen.engine.simple_engine import SimpleEngine
from pushgen.sequencers import get_sequencer
from pushgen.sequencers.arp import arp_notes
from pushgen.ui.display_model import build_display_model
from pushgen.ui.modes import NOTE
from pushgen.ui.render import Renderer


class P:
    def __init__(self, root=0, scale="major"):
        self.root = root
        self.scale = scale


def arp_clip(params):
    return Clip(col=0, row=0, sequencer="arp", params=params)


SEQ = get_sequencer("arp")


class TestArpOrdering(unittest.TestCase):
    def test_up(self):
        params = {"notes": [60, 62, 64], "direction": "up", "octaves": 1}
        self.assertEqual(arp_notes(params, P()), [60, 62, 64])

    def test_down(self):
        params = {"notes": [60, 62, 64], "direction": "down", "octaves": 1}
        self.assertEqual(arp_notes(params, P()), [64, 62, 60])

    def test_updown_skips_repeated_turning_points(self):
        params = {"notes": [60, 62, 64], "direction": "updown", "octaves": 1}
        self.assertEqual(arp_notes(params, P()), [60, 62, 64, 62])

    def test_updown_two_notes_alternates(self):
        params = {"notes": [60, 64], "direction": "updown", "octaves": 1}
        self.assertEqual(arp_notes(params, P()), [60, 64])

    def test_updown_single_note_does_not_repeat(self):
        params = {"notes": [60], "direction": "updown", "octaves": 1}
        self.assertEqual(arp_notes(params, P()), [60])

    def test_notes_are_sorted_before_ordering(self):
        params = {"notes": [64, 60, 62], "direction": "up", "octaves": 1}
        self.assertEqual(arp_notes(params, P()), [60, 62, 64])


class TestOctaves(unittest.TestCase):
    def test_octave_expansion_up(self):
        params = {"notes": [60, 62, 64], "direction": "up", "octaves": 2}
        self.assertEqual(arp_notes(params, P()), [60, 62, 64, 72, 74, 76])

    def test_octave_expansion_down_starts_at_top(self):
        params = {"notes": [60, 64], "direction": "down", "octaves": 2}
        self.assertEqual(arp_notes(params, P()), [76, 72, 64, 60])

    def test_each_octave_count(self):
        for octaves in (1, 2, 3, 4):
            params = {"notes": [60, 62, 64], "direction": "up", "octaves": octaves}
            self.assertEqual(len(arp_notes(params, P())), 3 * octaves)

    def test_octaves_clamped_to_range(self):
        self.assertEqual(arp_notes({"notes": [60], "octaves": 0}, P()), [60])
        self.assertEqual(len(arp_notes({"notes": [60], "octaves": 9}, P())), 4)

    def test_unknown_direction_falls_back_to_up(self):
        params = {"notes": [60, 62], "direction": "sideways", "octaves": 1}
        self.assertEqual(arp_notes(params, P()), [60, 62])


class TestDefaultsAndRate(unittest.TestCase):
    def test_default_params_produce_a_lane(self):
        device = Device(name="d", color="red", channel=2)
        lanes = SEQ.lanes(arp_clip({}), device, P())
        self.assertEqual(len(lanes), 1)
        self.assertEqual(lanes[0].channel, 2)
        self.assertTrue(lanes[0].notes)

    def test_empty_selection_is_silent(self):
        device = Device(name="d", color="red")
        self.assertEqual(SEQ.lanes(arp_clip({"notes": []}), device, P()), [])

    def test_rate_sets_division(self):
        for rate, division in RATE_DIVISIONS.items():
            params = {"notes": [60], "rate": rate}
            lane = SEQ.lanes(arp_clip(params), Device(name="d", color="red"), P())[0]
            self.assertEqual(lane.division, division)
            self.assertEqual(lane.step_beats, division * 0.25)

    def test_rate_gates_steps(self):
        clip = arp_clip({"notes": [60, 62, 64], "rate": "1/8"})
        device = Device(name="d", color="red")
        emitted = {s: [n.note for n in SEQ.notes(clip, s, device, P(), None)] for s in range(4)}
        self.assertEqual(emitted, {0: [60], 1: [], 2: [62], 3: []})


class TestScaleLock(unittest.TestCase):
    def test_every_arp_note_is_in_scale(self):
        selected = list(range(30, 90))
        for root in (0, 2, 7, 11):
            for scale in ("major", "minor"):
                pcs = scale_pitch_classes(root, scale)
                params = {"notes": selected, "direction": "updown", "octaves": 4}
                for note in arp_notes(params, P(root, scale)):
                    self.assertIn(note % 12, pcs)


class TestNoteView(unittest.TestCase):
    def make_conductor(self, params):
        state = ProjectState.default()
        clip = arp_clip(params)
        state.devices[0].clips = [clip]
        state.devices[0].active_row = 0
        conductor = Conductor(state, SimpleEngine(state), Renderer())
        conductor.modes.set(NOTE)
        return conductor, clip

    def test_pad_toggles_selected_notes(self):
        conductor, clip = self.make_conductor({"notes": []})
        conductor.handle(PadPressed(4, 4, 100))  # pad note 60
        self.assertEqual(clip.params["notes"], [60])
        conductor.handle(PadPressed(4, 4, 100))
        self.assertEqual(clip.params["notes"], [])

    def test_pad_colors_root_scale_and_off_scale(self):
        conductor, _ = self.make_conductor({"notes": []})
        self.assertEqual(conductor.pad_color_name(4, 4), "red")  # C root -> track color
        self.assertEqual(conductor.pad_color_name(6, 4), "white")  # D -> scale white
        self.assertEqual(conductor.pad_color_name(5, 4), "black")  # C# -> off scale

    def test_selected_note_uses_track_color(self):
        conductor, _ = self.make_conductor({"notes": [62]})
        self.assertEqual(conductor.pad_color_name(6, 4), "red")

    def test_encoders_edit_direction_octave_and_rate(self):
        conductor, clip = self.make_conductor({})
        conductor.handle(EncoderRotated("Track1 Encoder", 1))
        conductor.handle(EncoderRotated("Track2 Encoder", 2))
        conductor.handle(EncoderRotated("Track3 Encoder", 1))
        self.assertEqual(clip.params["direction"], "down")
        self.assertEqual(clip.params["octaves"], 3)
        self.assertEqual(clip.params["rate"], "1/8")

    def test_encoder_clamps_at_ends(self):
        conductor, clip = self.make_conductor({"direction": "up", "octaves": 1,
                                               "rate": "1/16"})
        conductor.handle(EncoderRotated("Track1 Encoder", -1))
        conductor.handle(EncoderRotated("Track2 Encoder", -1))
        conductor.handle(EncoderRotated("Track3 Encoder", -1))
        self.assertEqual(clip.params["direction"], "up")
        self.assertEqual(clip.params["octaves"], 1)
        self.assertEqual(clip.params["rate"], "1/16")

    def test_display_header_shows_arp_params(self):
        state = ProjectState.default()
        clip = arp_clip({"notes": [60, 64], "direction": "updown", "octaves": 3,
                         "rate": "1/8"})
        state.devices[0].clips = [clip]
        state.devices[0].active_row = 0
        model = build_display_model(state, NOTE, playhead=0, device_index=0)
        self.assertEqual([cell.label for cell in model.header[:3]], ["Dir", "Oct", "Rate"])
        self.assertEqual([cell.value for cell in model.header[:3]], ["Updown", "3", "1/8"])
        self.assertEqual(model.notes, (60, 64))


if __name__ == "__main__":
    unittest.main()
