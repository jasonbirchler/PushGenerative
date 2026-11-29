import unittest
from unittest import mock

from pushgen.midi.output import DummyOutputDevice, FanoutOutputDevice, MidiOutputManager


def fake_message(*args, **kwargs):
    return {"type": args[0] if args else None, **kwargs}


class FakePort:
    def __init__(self, name):
        self.name = name
        self.sent = []
        self.closed = False

    def send(self, msg):
        if getattr(self, "fail", False):
            raise OSError("boom")
        self.sent.append(msg)

    def close(self):
        self.closed = True


def fake_mido(port_names):
    opened = {}

    def open_output(name):
        port = FakePort(name)
        opened[name] = port
        return port

    return mock.patch.multiple(
        "pushgen.midi.output.mido",
        get_output_names=lambda: list(port_names),
        open_output=open_output,
        Message=mock.MagicMock(side_effect=fake_message),
    ), opened


class TestManager(unittest.TestCase):
    def test_refresh_opens_slots(self):
        patch, opened = fake_mido(["A", "B", "C"])
        with patch:
            mgr = MidiOutputManager(count=8)
            available = mgr.refresh()
        self.assertEqual(available, ["A", "B", "C"])
        self.assertEqual(sum(s.present for s in mgr.slots), 3)
        self.assertEqual(len(opened), 3)

    def test_refresh_tolerates_open_failure(self):
        def broken(name):
            raise OSError("no")

        with mock.patch.multiple(
            "pushgen.midi.output.mido",
            get_output_names=lambda: ["A", "B"],
            open_output=broken,
            Message=mock.MagicMock(side_effect=fake_message),
        ):
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
        self.assertEqual(sum(s.present for s in mgr.slots), 0)

    def test_preferred_filter(self):
        patch, opened = fake_mido(["Synth 1", "Drum", "Synth 2"])
        with patch:
            mgr = MidiOutputManager(device_names=["synth"], count=8)
            mgr.refresh()
        self.assertEqual(sorted(opened), ["Synth 1", "Synth 2"])

    def test_refresh_reenumerates_and_closes(self):
        patch, opened = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            first = list(opened.values())
            mgr.refresh()
        self.assertTrue(all(p.closed for p in first))
        self.assertEqual(sum(s.present for s in mgr.slots), 2)


class TestFanout(unittest.TestCase):
    def test_broadcast_and_all_notes_off(self):
        patch, opened = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            fan = FanoutOutputDevice(mgr)
            fan.note_on(note=60, velocity=90, channel=0)
            self.assertEqual(len(opened["A"].sent), 1)
            self.assertEqual(len(opened["B"].sent), 1)
            fan.all_notes_off()
        self.assertEqual(len(opened["A"].sent), 1 + 1 + 16)
        self.assertEqual(fan._active, set())

    def test_bad_port_does_not_break_fanout(self):
        patch, opened = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            opened["A"].fail = True
            fan = FanoutOutputDevice(mgr)
            fan.note_on(note=61, velocity=90, channel=0)
        self.assertEqual(len(opened["B"].sent), 1)

    def test_missing_device_sends_nothing(self):
        with mock.patch.multiple(
            "pushgen.midi.output.mido",
            get_output_names=lambda: [],
            open_output=mock.MagicMock(),
            Message=mock.MagicMock(side_effect=fake_message),
        ):
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            fan = FanoutOutputDevice(mgr)
            fan.note_on(note=60, channel=0)
        self.assertEqual(fan._active, {(0, 60)})


class TestDummy(unittest.TestCase):
    def test_all_notes_off_recorded(self):
        out = DummyOutputDevice()
        out.all_notes_off()
        self.assertEqual(out.events, [("all_notes_off",)])


if __name__ == "__main__":
    unittest.main()
