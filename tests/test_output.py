import unittest
from unittest import mock

from pushgen.midi.output import (
    DummyOutputDevice,
    FanoutOutputDevice,
    MidiOutputManager,
    output_for,
)


def fake_message(*args, **kwargs):
    return {"type": args[0] if args else None, **kwargs}


class FakePort:
    def __init__(self, name, virtual=False):
        self.name = name
        self.virtual = virtual
        self.sent = []
        self.closed = False

    def send(self, msg):
        if getattr(self, "fail", False):
            raise OSError("boom")
        self.sent.append(msg)

    def close(self):
        self.closed = True


def fake_mido(port_names):
    names = list(port_names)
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
    return patcher, opened, names


class TestManager(unittest.TestCase):
    def test_refresh_opens_slots(self):
        patch, opened, _ = fake_mido(["A", "B", "C"])
        with patch:
            mgr = MidiOutputManager(count=8)
            available = mgr.refresh()
        self.assertEqual(available, ["A", "B", "C"])
        self.assertEqual(sum(s.present for s in mgr.slots), 3)
        self.assertEqual(sorted(opened), ["A", "B", "C"])
        self.assertEqual([s.name for s in mgr.slots[:3]], ["A", "B", "C"])

    def test_refresh_tolerates_open_failure(self):
        def broken(name, virtual=False):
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
        patch, opened, _ = fake_mido(["Synth 1", "Drum", "Synth 2"])
        with patch:
            mgr = MidiOutputManager(device_names=["synth"], count=8)
            mgr.refresh()
        self.assertEqual(sorted(opened), ["Synth 1", "Synth 2"])

    def test_refresh_keeps_stable_ports_open(self):
        patch, opened, _ = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            first = list(opened.values())
            mgr.refresh()
        self.assertFalse(any(p.closed for p in first))
        self.assertEqual(sum(s.present for s in mgr.slots), 2)

    def test_virtual_port_unsupported_backend_reports_error(self):
        def broken(name, virtual=False):
            raise NotImplementedError("virtual ports unsupported")

        with mock.patch.multiple(
            "pushgen.midi.output.mido",
            get_output_names=lambda: [],
            open_output=broken,
            Message=mock.MagicMock(side_effect=fake_message),
        ):
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            slot = mgr.assign(0, "PushGen 1", virtual=True)
        self.assertFalse(slot.present)
        self.assertIsNotNone(slot.error)

    def test_hotplug_keeps_assignment_by_name(self):
        patch, opened, names = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            self.assertEqual(mgr.slots[1].name, "B")
            names[:] = ["A"]
            mgr.refresh()
            self.assertFalse(mgr.slots[1].present)
            self.assertEqual(mgr.slots[1].name, "B")
            names[:] = ["A", "B"]
            mgr.refresh()
        self.assertTrue(mgr.slots[1].present)
        self.assertEqual(mgr.slots[1].name, "B")

    def test_assign_virtual_port(self):
        patch, opened, _ = fake_mido([])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            slot = mgr.assign(3, "PushGen 4", virtual=True)
        self.assertTrue(slot.present)
        self.assertTrue(opened["PushGen 4"].virtual)
        self.assertEqual(slot.name, "PushGen 4")

    def test_port_options_lists_available(self):
        patch, _, _ = fake_mido(["A", "B", "C"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
        self.assertEqual(mgr.port_options(), ["A", "B", "C"])


class TestRouting(unittest.TestCase):
    def test_each_device_routes_to_its_own_port(self):
        patch, opened, _ = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            router = FanoutOutputDevice(mgr)
            router.for_device(0).note_on(note=60, velocity=90, channel=0)
            router.for_device(1).note_on(note=36, velocity=90, channel=9)
        self.assertEqual(len(opened["A"].sent), 1)
        self.assertEqual(opened["A"].sent[0]["note"], 60)
        self.assertEqual(len(opened["B"].sent), 1)
        self.assertEqual(opened["B"].sent[0]["note"], 36)

    def test_all_notes_off_clears_every_slot(self):
        patch, opened, _ = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            router = FanoutOutputDevice(mgr)
            router.for_device(0).note_on(note=60, channel=0)
            router.for_device(1).note_on(note=36, channel=1)
            router.all_notes_off()
        self.assertEqual(len(opened["A"].sent), 1 + 1 + 16)
        self.assertEqual(len(opened["B"].sent), 1 + 1 + 16)
        self.assertEqual(router.for_device(0)._active, set())

    def test_direct_fanout_still_broadcasts(self):
        patch, opened, _ = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            fan = FanoutOutputDevice(mgr)
            fan.note_on(note=60, velocity=90, channel=0)
        self.assertEqual(len(opened["A"].sent), 1)
        self.assertEqual(len(opened["B"].sent), 1)

    def test_bad_port_does_not_break_routing(self):
        patch, opened, _ = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            opened["A"].fail = True
            router = FanoutOutputDevice(mgr)
            router.for_device(0).note_on(note=61, velocity=90, channel=0)
            router.for_device(1).note_on(note=62, velocity=90, channel=0)
        self.assertEqual(len(opened["B"].sent), 1)
        self.assertEqual(opened["B"].sent[0]["note"], 62)

    def test_missing_device_sends_nothing(self):
        with mock.patch.multiple(
            "pushgen.midi.output.mido",
            get_output_names=lambda: [],
            open_output=mock.MagicMock(),
            Message=mock.MagicMock(side_effect=fake_message),
        ):
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            router = FanoutOutputDevice(mgr)
            device = router.for_device(0)
            device.note_on(note=60, channel=0)
        self.assertEqual(device._active, {(0, 60)})

    def test_output_for_dummy_falls_back(self):
        out = DummyOutputDevice()
        self.assertIs(output_for(out, 3), out)
        self.assertIsNone(output_for(FanoutOutputDevice(MidiOutputManager()), None))


class TestDummy(unittest.TestCase):
    def test_all_notes_off_recorded(self):
        out = DummyOutputDevice()
        out.all_notes_off()
        self.assertEqual(out.events, [("all_notes_off",)])


if __name__ == "__main__":
    unittest.main()
