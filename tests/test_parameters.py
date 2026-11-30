import unittest

from pushgen.config import MAX_SWING, TURING_DEFAULT_OCTAVES
from pushgen.core.parameters import edit_encoder, params_for
from pushgen.core.state import Clip, Device, ProjectState
from pushgen.ui.controls import SWING_ENCODER, TRACK_ENCODERS
from pushgen.ui.display_model import build_display_model


def state_with(clip):
    state = ProjectState(devices=[Device(name="d", color="red", clips=[clip])])
    state.devices[0].active_row = clip.row
    return state


def euclid_clip():
    return Clip(
        col=0,
        row=0,
        sequencer="euclid",
        params={
            "type": "lead",
            "pulses": 4,
            "steps": 8,
            "rate": "1/16",
            "notes": [60, 62],
        },
    )


def arp_clip():
    return Clip(
        col=0,
        row=0,
        sequencer="arp",
        params={"notes": [60, 64], "direction": "up", "octaves": 1, "rate": "1/16"},
    )


def turing_clip():
    return Clip(
        col=0,
        row=0,
        sequencer="turing",
        params={
            "probability": 50,
            "length": 8,
            "rate": "1/16",
            "octaves": 2,
            "seed": 0,
        },
    )


CLIPS = (euclid_clip, arp_clip, turing_clip)


class TestHeaderAndEncoderAlignment(unittest.TestCase):
    def test_header_labels_follow_parameter_order(self):
        for make in CLIPS:
            clip = make()
            with self.subTest(sequencer=clip.sequencer):
                header = build_display_model(state_with(clip), "note", playhead=0).header
                self.assertEqual(
                    [param.label for param in params_for(clip)],
                    [cell.label for cell in header[: len(params_for(clip))]],
                )

    def test_track_encoder_edits_the_track_cell_in_its_column(self):
        for make in CLIPS:
            clip = make()
            with self.subTest(sequencer=clip.sequencer):
                state = state_with(clip)
                track_params = [p for p in params_for(clip) if p.track]
                for slot, param in enumerate(track_params):
                    before = build_display_model(state, "note", playhead=0).header[slot].value
                    self.assertTrue(edit_encoder(clip, TRACK_ENCODERS[slot], 1), param.key)
                    after = build_display_model(state, "note", playhead=0).header[slot].value
                    self.assertNotEqual(after, before, f"{param.key} cell did not change")

    def test_swing_is_edited_only_by_the_swing_encoder(self):
        for make in CLIPS:
            clip = make()
            with self.subTest(sequencer=clip.sequencer):
                swing_column = len(params_for(clip)) - 1
                for name in TRACK_ENCODERS:
                    edit_encoder(clip, name, 1)
                self.assertEqual(clip.swing, 0)
                self.assertTrue(edit_encoder(clip, SWING_ENCODER, 5))
                self.assertEqual(clip.swing, 5)
                header = build_display_model(state_with(clip), "note", playhead=0).header
                self.assertEqual(header[swing_column].label, "Swing")
                self.assertEqual(header[swing_column].value, "5")

    def test_header_only_contains_encoder_parameters(self):
        for make in CLIPS:
            clip = make()
            with self.subTest(sequencer=clip.sequencer):
                header = build_display_model(state_with(clip), "note", playhead=0).header
                for cell in header[len(params_for(clip)):]:
                    self.assertEqual((cell.label, cell.value), ("", ""))


class TestEditReportsRealChanges(unittest.TestCase):
    def test_clamped_turn_reports_no_change(self):
        clip = euclid_clip()
        clip.params["pulses"] = 0
        self.assertFalse(edit_encoder(clip, TRACK_ENCODERS[0], -1))
        self.assertEqual(clip.params["pulses"], 0)

    def test_swing_at_its_bound_reports_no_change(self):
        clip = arp_clip()
        clip.swing = MAX_SWING
        self.assertFalse(edit_encoder(clip, SWING_ENCODER, 1))
        self.assertEqual(clip.swing, MAX_SWING)

    def test_unmapped_encoder_and_zero_delta_are_no_ops(self):
        clip = turing_clip()
        self.assertFalse(edit_encoder(clip, "Tempo Encoder", 1))
        self.assertFalse(edit_encoder(clip, TRACK_ENCODERS[0], 0))

    def test_non_editable_sequencer_and_missing_clip_are_no_ops(self):
        self.assertFalse(edit_encoder(None, TRACK_ENCODERS[0], 1))
        lsystem = Clip(col=0, row=0, sequencer="lsystem")
        self.assertFalse(edit_encoder(lsystem, TRACK_ENCODERS[0], 1))

    def test_rhythm_euclid_keeps_swing_but_not_pulses(self):
        clip = euclid_clip()
        clip.params["type"] = "rhythm"
        self.assertFalse(edit_encoder(clip, TRACK_ENCODERS[0], 1))
        self.assertTrue(edit_encoder(clip, SWING_ENCODER, 1))


class TestTuringDefaults(unittest.TestCase):
    def test_missing_octaves_edit_from_the_displayed_default(self):
        clip = turing_clip()
        del clip.params["octaves"]
        state = state_with(clip)
        header = build_display_model(state, "note", playhead=0).header
        self.assertEqual(header[3].label, "Oct")
        self.assertEqual(header[3].value, str(TURING_DEFAULT_OCTAVES))
        self.assertTrue(edit_encoder(clip, TRACK_ENCODERS[3], 1))
        self.assertEqual(clip.params["octaves"], TURING_DEFAULT_OCTAVES + 1)


if __name__ == "__main__":
    unittest.main()
