import unittest

from pushgen.config import TURING_DEFAULT_OCTAVES
from pushgen.core.parameters import edit_param, params_for
from pushgen.core.state import Clip, Device, ProjectState
from pushgen.ui.controls import TRACK_ENCODERS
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


class TestEncoderHeaderAlignment(unittest.TestCase):
    def test_parameter_page_matches_header_columns(self):
        for clip in (euclid_clip(), arp_clip(), turing_clip()):
            with self.subTest(sequencer=clip.sequencer):
                state = state_with(clip)
                header = build_display_model(state, "note", playhead=0).header
                params = params_for(clip)
                self.assertEqual(
                    [param.label for param in params],
                    [cell.label for cell in header[: len(params)]],
                )

    def test_track_encoder_edits_parameter_in_same_column(self):
        for clip in (euclid_clip(), arp_clip(), turing_clip()):
            with self.subTest(sequencer=clip.sequencer):
                state = state_with(clip)
                params = params_for(clip)
                header = build_display_model(state, "note", playhead=0).header
                for slot, name in enumerate(TRACK_ENCODERS[: len(params)]):
                    before = header[slot].value
                    self.assertTrue(edit_param(clip, slot, 1), name)
                    header = build_display_model(state, "note", playhead=0).header
                    self.assertNotEqual(
                        header[slot].value,
                        before,
                        f"{name} should edit header column {slot} ({header[slot].label})",
                    )

    def test_header_only_contains_encoder_parameters(self):
        for clip in (euclid_clip(), arp_clip(), turing_clip()):
            with self.subTest(sequencer=clip.sequencer):
                state = state_with(clip)
                header = build_display_model(state, "note", playhead=0).header
                for cell in header[len(params_for(clip)):]:
                    self.assertEqual((cell.label, cell.value), ("", ""))

    def test_turing_octaves_default_matches_engine(self):
        clip = turing_clip()
        del clip.params["octaves"]
        state = state_with(clip)
        header = build_display_model(state, "note", playhead=0).header
        self.assertEqual(header[3].label, "Oct")
        self.assertEqual(header[3].value, str(TURING_DEFAULT_OCTAVES))
        self.assertTrue(edit_param(clip, 3, 1))
        self.assertEqual(clip.params["octaves"], TURING_DEFAULT_OCTAVES + 1)


if __name__ == "__main__":
    unittest.main()
