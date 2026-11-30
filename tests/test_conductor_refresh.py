"""Owner-thread refresh policy: dirty flags, coalesced LEDs, no-op turns, cursor-clip views."""

import unittest
from unittest import mock

from fakes import RecordingEngine

from pushgen.core.conductor import Conductor
from pushgen.core.events import EncoderRotated, make_queue
from pushgen.core.state import Clip, ProjectState, default_euclid_params
from pushgen.core.views import VIEWS
from pushgen.midi.output import DummyOutputDevice
from pushgen.transport import NullTransport
from pushgen.ui.controls import SWING_ENCODER, TRACK_ENCODERS
from pushgen.ui.display_model import build_display_model
from pushgen.ui.modes import CLIP, MIXER, NOTE
from pushgen.ui.render import Renderer


class CountingTransport(NullTransport):
    def __init__(self):
        self.pad_writes = 0
        self.button_writes = 0
        self.frames = 0
        self.cc = []

    def set_pad_color(self, i, j, color):
        self.pad_writes += 1

    def set_button_color(self, name, color):
        self.button_writes += 1

    def display(self, frame):
        self.frames += 1


def make(state=None):
    state = state or ProjectState.default()
    engine = RecordingEngine(state, DummyOutputDevice())
    transport = CountingTransport()
    conductor = Conductor(state, engine, Renderer(), transport)
    conductor.refresh()
    return conductor, engine, transport, state


class TestPlayheadRefreshIsFrameOnly(unittest.TestCase):
    def test_playhead_advance_renders_without_pad_or_button_work(self):
        conductor, engine, transport, _ = make()
        pads, buttons, frames = transport.pad_writes, transport.button_writes, transport.frames
        engine.step = 3
        self.assertTrue(conductor.refresh())
        self.assertEqual(transport.pad_writes, pads)
        self.assertEqual(transport.button_writes, buttons)
        self.assertEqual(transport.frames, frames + 1)

    def test_static_tick_does_nothing(self):
        conductor, _, transport, _ = make()
        before = (transport.pad_writes, transport.button_writes, transport.frames)
        self.assertFalse(conductor.refresh())
        self.assertEqual((transport.pad_writes, transport.button_writes, transport.frames),
                         before)

    def test_header_is_built_once_per_refresh(self):
        conductor, _, _, _ = make()
        conductor.modes.set(NOTE)
        conductor.mark_changed()
        view = VIEWS[NOTE]
        with mock.patch.object(view, "header_cells", wraps=view.header_cells) as header:
            conductor.refresh()
        self.assertEqual(header.call_count, 1)


class TestNoOpEncodersDoNothing(unittest.TestCase):
    def test_clamped_pulse_turn_does_not_dirty_or_relaunch(self):
        state = ProjectState.default()
        state.devices[0].clips[0].params["pulses"] = 0
        conductor, engine, transport, _ = make(state)
        conductor.handle(EncoderRotated(TRACK_ENCODERS[0], -1))
        frames = transport.frames
        self.assertFalse(conductor.refresh())
        self.assertEqual(transport.frames, frames)
        self.assertEqual(engine.launches, [])

    def test_clamped_device_channel_does_not_relaunch(self):
        state = ProjectState.default()
        state.devices[0].channel = 0
        conductor, engine, _, _ = make(state)
        conductor.modes.set("device")
        conductor.handle(EncoderRotated(TRACK_ENCODERS[0], -1))
        self.assertEqual(engine.launches, [])
        self.assertFalse(conductor.refresh())

    def test_channel_change_syncs_lane_without_recomputing_pad_leds(self):
        conductor, engine, transport, state = make()
        conductor.modes.set("device")
        conductor.mark_changed(pads=True, buttons=True)
        conductor.refresh()
        pads = transport.pad_writes
        conductor.handle(EncoderRotated(TRACK_ENCODERS[0], 1))
        conductor.drain(make_queue())
        self.assertEqual(state.devices[0].channel, 1)
        self.assertEqual(engine.launches, [(0, 0.0)])
        conductor.refresh()
        self.assertEqual(transport.pad_writes, pads)

    def test_clamped_mixer_volume_sends_no_cc7(self):
        state = ProjectState.default()
        state.devices[0].volume = 127
        conductor, _, _, _ = make(state)
        conductor.modes.set(MIXER)
        sent = []
        with mock.patch.object(conductor, "send_cc7", lambda *a: sent.append(a)):
            conductor.handle(EncoderRotated(TRACK_ENCODERS[0], 3))
        self.assertEqual(sent, [])

    def test_real_swing_turn_dirties_the_display(self):
        conductor, _, transport, state = make()
        frames = transport.frames
        conductor.handle(EncoderRotated(SWING_ENCODER, 5))
        self.assertEqual(state.devices[0].clips[0].swing, 5)
        self.assertTrue(conductor.refresh())
        self.assertEqual(transport.frames, frames + 1)


class TestClipViewFollowsCursor(unittest.TestCase):
    def test_display_and_encoders_target_the_cursor_clip_not_the_playing_one(self):
        state = ProjectState.default()
        device = state.devices[0]
        device.clips.append(Clip(col=0, row=1, params=default_euclid_params()))
        device.active_row = 0  # row 0 is playing
        conductor, _, _, _ = make(state)
        conductor.set_cursor(0, 1)  # focus row 1
        conductor.modes.set(CLIP)

        with mock.patch("pushgen.core.conductor.build_display_model",
                        wraps=build_display_model) as build:
            conductor.refresh()
        self.assertEqual(build.call_args.kwargs["row"], 1)

        conductor.handle(EncoderRotated(TRACK_ENCODERS[0], 2))
        self.assertEqual(device.clips[1].params["pulses"], 4 + 2)
        self.assertEqual(device.clips[0].params["pulses"], 4)


if __name__ == "__main__":
    unittest.main()
