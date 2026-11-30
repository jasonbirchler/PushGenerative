"""M9: Device view, per-device output routing, virtual ports and hot-plug."""

import unittest
from unittest import mock

from fakes import RecordingEngine

from pushgen.config import DEVICE_COLORS
from pushgen.core.conductor import Conductor
from pushgen.core.events import ButtonPressed, EncoderRotated
from pushgen.core.state import Clip, ProjectState, default_euclid_params
from pushgen.engine.simple_engine import SimpleEngine
from pushgen.midi.output import FanoutOutputDevice, MidiOutputManager
from pushgen.transport import NullTransport
from pushgen.ui.render import Renderer

try:
    from pushgen.engine.isobar_engine import IsobarEngine

    HAVE_ISOBAR = True
except Exception:
    HAVE_ISOBAR = False


def fake_message(*args, **kwargs):
    return {"type": args[0] if args else None, **kwargs}


class FakePort:
    def __init__(self, name, virtual=False):
        self.name = name
        self.virtual = virtual
        self.sent = []

    def send(self, msg):
        self.sent.append(msg)

    def close(self):
        pass


def patch_mido(names):
    opened = {}

    def open_output(name, virtual=False):
        port = FakePort(name, virtual=virtual)
        opened[name] = port
        return port

    patcher = mock.patch.multiple(
        "pushgen.midi.output.mido",
        get_output_names=lambda: list(names),
        open_output=open_output,
        Message=mock.MagicMock(side_effect=fake_message),
    )
    return patcher, opened


class FakeManager:
    def __init__(self, options):
        self.options = list(options)
        self.assigned = []
        self.released = []

    def port_options(self):
        return list(self.options)

    def assign(self, index, name, virtual=False):
        self.assigned.append((index, name, virtual))

    def release_name(self, name, keep_slot=None):
        self.released.append((name, keep_slot))


def make_conductor(state, manager):
    engine = RecordingEngine(state, None)
    conductor = Conductor(
        state, engine, Renderer(), NullTransport(), midi_manager=manager
    )
    return conductor


class TestAddDeviceView(unittest.TestCase):
    def setUp(self):
        self.state = ProjectState.default()
        self.state.devices = self.state.devices[:1]
        self.manager = FakeManager(["Synth A", "Drum B"])
        self.conductor = make_conductor(self.state, self.manager)

    def test_add_device_button_enters_view(self):
        self.conductor.handle(ButtonPressed("Add Device"))
        self.assertEqual(self.conductor.modes.current, "add_device")
        self.assertEqual(
            self.conductor.add_device_options(),
            ["Synth A", "Drum B", "Virtual: PushGen 2"],
        )

    def test_selected_port_and_color_add_device(self):
        self.conductor.handle(ButtonPressed("Add Device"))
        self.conductor.handle(EncoderRotated("Track1 Encoder", 1))
        self.conductor.handle(EncoderRotated("Track2 Encoder", 2))
        self.conductor.handle(ButtonPressed("Lower Row 1"))
        device = self.state.devices[1]
        self.assertEqual(device.name, "Drum B")
        self.assertEqual(device.port, 1)
        self.assertEqual(device.color, DEVICE_COLORS[2])
        self.assertEqual(self.manager.assigned, [(1, "Drum B", False)])
        self.assertEqual(self.conductor.modes.current, "session")

    def test_virtual_port_option_adds_virtual_device(self):
        self.conductor.handle(ButtonPressed("Add Device"))
        self.conductor.handle(EncoderRotated("Track1 Encoder", 2))
        self.conductor.handle(ButtonPressed("Lower Row 2"))
        device = self.state.devices[1]
        self.assertEqual(device.name, "PushGen 2")
        self.assertEqual(self.manager.assigned, [(1, "PushGen 2", True)])

    def test_full_project_ignores_add_device(self):
        self.state.devices = ProjectState.default().devices
        self.conductor.handle(ButtonPressed("Add Device"))
        self.assertEqual(self.conductor.modes.current, "note")

    def test_display_lines_mark_selection(self):
        self.conductor.handle(ButtonPressed("Add Device"))
        self.conductor.handle(EncoderRotated("Track1 Encoder", 1))
        lines = self.conductor.add_device_lines()
        self.assertIn("> Drum B", lines)

    def test_add_device_view_renders(self):
        self.conductor.handle(ButtonPressed("Add Device"))
        self.assertTrue(self.conductor.refresh())


class TestEngineRouting(unittest.TestCase):
    def make_state(self):
        state = ProjectState.default()
        state.devices = state.devices[:2]
        second = state.devices[1]
        second.clips.append(
            Clip(
                col=1,
                row=0,
                params={**default_euclid_params(), "notes": [72]},
            )
        )
        second.active_row = 0
        return state

    def test_simple_engine_routes_each_device_to_its_port(self):
        patch, opened = patch_mido(["A", "B"])
        state = self.make_state()
        with patch:
            manager = MidiOutputManager(count=8)
            manager.refresh()
            engine = SimpleEngine(state, FanoutOutputDevice(manager), seed=1)
            engine._emit(1, 0.0)
            engine._release_due(1.0)
        notes_a = [m["note"] for m in opened["A"].sent if m["type"] == "note_on"]
        notes_b = [m["note"] for m in opened["B"].sent if m["type"] == "note_on"]
        self.assertTrue(notes_a)
        self.assertTrue(notes_b)
        self.assertNotIn(72, notes_a)
        self.assertEqual(set(notes_b), {72})
        self.assertTrue(any(m["type"] == "note_off" for m in opened["A"].sent))
        self.assertTrue(any(m["type"] == "note_off" for m in opened["B"].sent))

    def test_unassigned_device_is_silent(self):
        patch, opened = patch_mido(["A"])
        state = self.make_state()
        with patch:
            manager = MidiOutputManager(count=8)
            manager.refresh()
            state.devices[1].port = None
            engine = SimpleEngine(state, FanoutOutputDevice(manager), seed=1)
            engine._emit(1, 0.0)
        notes = [m["note"] for m in opened["A"].sent if m["type"] == "note_on"]
        self.assertTrue(notes)
        self.assertNotIn(72, notes)

    @unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
    def test_isobar_tracks_use_per_device_outputs(self):
        patch, _ = patch_mido(["A", "B"])
        state = self.make_state()
        with patch:
            manager = MidiOutputManager(count=8)
            manager.refresh()
            router = FanoutOutputDevice(manager)
            engine = IsobarEngine(state, router)
            engine.load(state)
            engine.apply_launch(1, 0.0)
            self.assertIs(
                engine.clock._track("0:lead").output_device, router.for_device(0)
            )
            self.assertIs(
                engine.clock._track("1:lead").output_device, router.for_device(1)
            )
            engine.stop()


if __name__ == "__main__":
    unittest.main()
