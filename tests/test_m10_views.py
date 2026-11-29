"""M10: Mixer/Clip/Device/Setup/Scale views, hold-vs-toggle, paging, scale re-quantize."""

import unittest
from unittest import mock

from pushgen.config import DEFAULT_LAUNCH_QUANTIZE_BEATS, HOLD_SECONDS
from pushgen.core.conductor import Conductor
from pushgen.core.events import ButtonPressed, ButtonReleased, EncoderRotated
from pushgen.core.state import ProjectState
from pushgen.core.views import view_for
from pushgen.engine.simple_engine import SimpleEngine
from pushgen.midi.output import DummyOutputDevice
from pushgen.transport import NullTransport
from pushgen.ui.display_model import HeaderCell
from pushgen.ui.modes import CLIP, DEVICE, MIXER, NOTE, SCALE, SESSION, SETUP
from pushgen.ui.render import Renderer


class RecordingEngine(SimpleEngine):
    def __init__(self, state, out):
        super().__init__(state, out, seed=1)
        self.launches = []

    def apply_launch(self, index, quantize=0.0):
        self.launches.append((index, quantize))


def make_conductor(state=None):
    state = state or ProjectState.default()
    out = DummyOutputDevice()
    engine = RecordingEngine(state, out)
    conductor = Conductor(state, engine, Renderer(), NullTransport())
    return conductor, engine, out, state


class TestMixerEncoderMap(unittest.TestCase):
    def test_track_encoders_set_each_device_volume_cc7(self):
        conductor, _, out, state = make_conductor()
        conductor.modes.set(MIXER)
        for index in range(8):
            before = state.devices[index].volume
            conductor.handle(EncoderRotated(f"Track{index + 1} Encoder", 5))
            device = state.devices[index]
            self.assertEqual(device.volume, before + 5)
            self.assertIn(
                ("control", 7, device.volume, device.channel), out.events
            )

    def test_device_volume_clamps(self):
        conductor, _, _, state = make_conductor()
        conductor.modes.set(MIXER)
        conductor.handle(EncoderRotated("Track1 Encoder", 10_000))
        self.assertEqual(state.devices[0].volume, 127)
        conductor.handle(EncoderRotated("Track1 Encoder", -10_000))
        self.assertEqual(state.devices[0].volume, 0)

    def test_master_encoder_sends_cc7_to_all_devices(self):
        conductor, _, out, state = make_conductor()
        conductor.modes.set(MIXER)
        out.clear()
        conductor.handle(EncoderRotated("Master Encoder", 10))
        self.assertEqual(state.master_volume, 110)
        controls = [e for e in out.events if e[0] == "control" and e[1] == 7]
        self.assertEqual(len(controls), len(state.devices))
        self.assertTrue(all(e[2] == 110 for e in controls))


class TestDeviceEncoderMap(unittest.TestCase):
    def test_track1_changes_channel_clamped(self):
        conductor, _, _, state = make_conductor()
        conductor.modes.set(DEVICE)
        device = state.devices[0]
        device.channel = 0
        conductor.handle(EncoderRotated("Track1 Encoder", 2))
        self.assertEqual(device.channel, 2)
        conductor.handle(EncoderRotated("Track1 Encoder", 100))
        self.assertEqual(device.channel, 15)

    def test_track2_cycles_color(self):
        conductor, _, _, state = make_conductor()
        conductor.modes.set(DEVICE)
        device = state.devices[0]
        device.color = "red"
        conductor.handle(EncoderRotated("Track2 Encoder", 1))
        self.assertNotEqual(device.color, "red")

    def test_unmapped_device_sends_generic_cc_and_keeps_channel(self):
        # M12: encoders 3-8 send CC parameters. A device without a bundled mapping uses
        # generic CC numbers (Track5 -> 3rd generic param -> CC 3), channel is untouched.
        conductor, _, out, state = make_conductor()
        conductor.modes.set(DEVICE)
        before = state.devices[0].channel
        out.clear()
        conductor.handle(EncoderRotated("Track5 Encoder", 3))
        self.assertEqual(state.devices[0].channel, before)
        self.assertIn(("control", 3, 3, state.devices[0].channel), out.events)


class TestSetupEncoderMap(unittest.TestCase):
    def test_track1_toggles_startup_setting(self):
        conductor, _, _, state = make_conductor()
        conductor.modes.set(SETUP)
        self.assertTrue(state.open_last_project)
        conductor.handle(EncoderRotated("Track1 Encoder", -1))
        self.assertFalse(state.open_last_project)
        conductor.handle(EncoderRotated("Track1 Encoder", 1))
        self.assertTrue(state.open_last_project)


class TestClipEncoderMap(unittest.TestCase):
    def test_clip_encoders_edit_euclid_params(self):
        conductor, _, _, state = make_conductor()
        conductor.modes.set(CLIP)
        clip = state.devices[0].clips[0]
        pulses = clip.params["pulses"]
        conductor.handle(EncoderRotated("Track1 Encoder", 1))
        self.assertEqual(clip.params["pulses"], min(pulses + 1, clip.params["steps"]))
        steps = clip.params["steps"]
        conductor.handle(EncoderRotated("Track2 Encoder", -1))
        self.assertEqual(clip.params["steps"], steps - 1)
        conductor.handle(EncoderRotated("Swing Encoder", 7))
        self.assertEqual(clip.swing, 7)


class TestScaleEncoderMap(unittest.TestCase):
    def test_root_change_requantizes_all_devices(self):
        conductor, engine, _, state = make_conductor()
        conductor.modes.set(SCALE)
        engine.launches.clear()
        conductor.handle(EncoderRotated("Track1 Encoder", 2))
        self.assertEqual(state.root, 2)
        self.assertEqual(
            sorted(engine.launches),
            [(i, DEFAULT_LAUNCH_QUANTIZE_BEATS) for i in range(len(state.devices))],
        )

    def test_scale_change_cycles_scales(self):
        conductor, _, _, state = make_conductor()
        conductor.modes.set(SCALE)
        self.assertEqual(state.scale, "major")
        conductor.handle(EncoderRotated("Track2 Encoder", 1))
        self.assertEqual(state.scale, "minor")
        conductor.handle(EncoderRotated("Track2 Encoder", 1))
        self.assertEqual(state.scale, "major")


class TestHoldVersusToggle(unittest.TestCase):
    def test_tap_mix_sticks_and_second_tap_releases(self):
        conductor, _, _, _ = make_conductor()
        conductor.handle(ButtonPressed("Mix", at=0.0))
        self.assertEqual(conductor.modes.current, MIXER)
        conductor.handle(ButtonReleased("Mix", at=0.1))
        self.assertEqual(conductor.modes.current, MIXER)

        conductor.handle(ButtonPressed("Mix", at=1.0))
        conductor.handle(ButtonReleased("Mix", at=1.1))
        self.assertEqual(conductor.modes.current, NOTE)

    def test_hold_returns_to_previous_view(self):
        conductor, _, _, _ = make_conductor()
        conductor.handle(ButtonPressed("Session"))
        self.assertEqual(conductor.modes.current, SESSION)

        conductor.handle(ButtonPressed("Device", at=10.0))
        self.assertEqual(conductor.modes.current, DEVICE)
        conductor.handle(ButtonReleased("Device", at=10.0 + HOLD_SECONDS + 0.1))
        self.assertEqual(conductor.modes.current, SESSION)

    def test_hold_does_not_become_sticky(self):
        conductor, _, _, _ = make_conductor()
        conductor.handle(ButtonPressed("Session"))
        conductor.handle(ButtonPressed("Clip", at=5.0))
        conductor.handle(ButtonReleased("Clip", at=6.0))
        # After a momentary hold, tapping again should just show it, not toggle off.
        conductor.handle(ButtonPressed("Clip", at=7.0))
        self.assertEqual(conductor.modes.current, CLIP)
        conductor.handle(ButtonReleased("Clip", at=7.1))
        self.assertEqual(conductor.modes.current, CLIP)

    def test_setup_toggles_without_release(self):
        conductor, _, _, _ = make_conductor()
        conductor.handle(ButtonPressed("Setup"))
        self.assertEqual(conductor.modes.current, SETUP)
        conductor.handle(ButtonPressed("Setup"))
        self.assertEqual(conductor.modes.current, NOTE)

    def test_switching_sticky_views_replaces_previous(self):
        conductor, _, _, _ = make_conductor()
        conductor.handle(ButtonPressed("Mix", at=0.0))
        conductor.handle(ButtonReleased("Mix", at=0.05))
        self.assertEqual(conductor.modes.current, MIXER)
        conductor.handle(ButtonPressed("Clip", at=1.0))
        conductor.handle(ButtonReleased("Clip", at=1.05))
        self.assertEqual(conductor.modes.current, CLIP)
        conductor.handle(ButtonPressed("Clip", at=2.0))
        conductor.handle(ButtonReleased("Clip", at=2.05))
        self.assertEqual(conductor.modes.current, NOTE)

    def test_hold_switch_clears_stale_toggle(self):
        conductor, _, _, _ = make_conductor()
        # Sticky Mix is on.
        conductor.handle(ButtonPressed("Mix", at=0.0))
        conductor.handle(ButtonReleased("Mix", at=0.05))
        self.assertEqual(conductor.modes.current, MIXER)
        # Momentary hold of Clip should dismiss Mix and revert to base on release.
        conductor.handle(ButtonPressed("Clip", at=1.0))
        conductor.handle(ButtonReleased("Clip", at=1.0 + HOLD_SECONDS + 0.1))
        self.assertEqual(conductor.modes.current, NOTE)
        # Mix must still be able to turn on again (no leftover sticky state).
        conductor.handle(ButtonPressed("Mix", at=3.0))
        self.assertEqual(conductor.modes.current, MIXER)
        conductor.handle(ButtonReleased("Mix", at=3.05))
        self.assertEqual(conductor.modes.current, MIXER)

    def test_add_device_cancels_sticky_view(self):
        state = ProjectState.default()
        state.devices = state.devices[:1]
        conductor, _, _, _ = make_conductor(state)
        conductor.handle(ButtonPressed("Mix", at=0.0))
        conductor.handle(ButtonReleased("Mix", at=0.05))
        self.assertEqual(conductor.modes.current, MIXER)
        conductor.handle(ButtonPressed("Add Device"))
        self.assertEqual(conductor.modes.current, "add_device")
        conductor.handle(ButtonPressed("Add Device"))
        self.assertEqual(conductor.modes.current, NOTE)
        conductor.handle(ButtonPressed("Mix", at=1.0))
        self.assertEqual(conductor.modes.current, MIXER)

    def test_stray_release_is_ignored(self):
        conductor, _, _, _ = make_conductor()
        conductor.handle(ButtonReleased("Clip", at=0.1))
        self.assertEqual(conductor.modes.current, NOTE)


class TestPaging(unittest.TestCase):
    def test_page_buttons_and_master_encoder_paginate(self):
        conductor, _, _, _ = make_conductor()
        conductor.modes.set(SETUP)
        view = view_for(SETUP)
        cells = tuple(HeaderCell(f"L{i}", str(i)) for i in range(16))
        with mock.patch.object(view, "header_cells", return_value=cells):
            self.assertEqual(conductor.page_count(), 2)
            conductor.handle(ButtonPressed("Page Right"))
            self.assertEqual(conductor.page, 1)
            conductor.handle(ButtonPressed("Page Right"))
            self.assertEqual(conductor.page, 1)
            conductor.handle(ButtonPressed("Page Left"))
            self.assertEqual(conductor.page, 0)
            conductor.handle(EncoderRotated("Master Encoder", 1))
            self.assertEqual(conductor.page, 1)

    def test_single_page_stays_on_page_zero(self):
        conductor, _, _, _ = make_conductor()
        conductor.modes.set(SETUP)
        self.assertEqual(conductor.page_count(), 1)
        conductor.handle(ButtonPressed("Page Right"))
        self.assertEqual(conductor.page, 0)


class TestScaleReQuantizeNoStuckNote(unittest.TestCase):
    def test_scale_change_emits_scale_locked_notes_and_releases(self):
        state = ProjectState.default()
        out = DummyOutputDevice()
        engine = SimpleEngine(state, out, seed=1)
        conductor = Conductor(state, engine, Renderer(), NullTransport())
        conductor.set_scale(3, "minor")

        for step in range(8):
            engine._emit(step, 0.0)
        engine._release_due(1.0)

        from pushgen.core.scale import scale_pitch_classes

        allowed = scale_pitch_classes(3, "minor")
        note_ons = [e for e in out.events if e[0] == "note_on"]
        note_offs = [e for e in out.events if e[0] == "note_off"]
        self.assertTrue(note_ons)
        self.assertTrue(all(note % 12 in allowed for _, note, _, _ in note_ons))
        self.assertGreaterEqual(len(note_offs), len(note_ons))


if __name__ == "__main__":
    unittest.main()
