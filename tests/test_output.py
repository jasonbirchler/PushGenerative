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

    def test_unchanged_ports_are_not_reopened_on_refresh(self):
        patch, opened = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            first = dict(opened)
            mgr.refresh()
            mgr.refresh()
        self.assertEqual(opened, first)  # no new handles were opened
        self.assertFalse(any(p.closed for p in first.values()))
        self.assertEqual(sum(s.present for s in mgr.slots), 2)
        metrics = mgr.metrics()
        self.assertEqual(metrics["opens"], 2)
        self.assertEqual(metrics["closes"], 0)
        self.assertEqual(metrics["open_slots"], 2)

    def test_close_releases_every_slot_even_if_one_fails(self):
        patch, _ = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=2)
            mgr.refresh()
            with mock.patch.object(mgr.slots[0], "close", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    mgr.close()
            self.assertFalse(mgr.slots[1].present)

    def test_slot_metrics_names_each_slot_with_its_counters(self):
        patch, _ = fake_mido(["A", "B"])
        with patch:
            mgr = MidiOutputManager(count=3)
            mgr.refresh()
            mgr.slots[1].send(mock.Mock(type="note_on"))
            rows = mgr.slot_metrics()
        self.assertEqual([row["name"] for row in rows], ["A", "B", None])
        self.assertEqual([row["slot"] for row in rows], [0, 1, 2])
        self.assertEqual(rows[1]["note_on"], 1)
        self.assertEqual(rows[1]["messages"], 1)
        self.assertEqual(rows[0]["messages"], 0)
        self.assertFalse(rows[2]["present"])

    def test_reordered_enumeration_keeps_existing_bindings(self):
        names = ["A", "B"]
        patch, opened = fake_mido(names)
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            bound = {slot.index: slot.name for slot in mgr.slots if slot.present}
            names[:] = ["C", "B", "A"]
            mgr.refresh()
        self.assertEqual({slot.index: slot.name for slot in mgr.slots if slot.present},
                         {**bound, 2: "C"})

    def test_vanished_port_is_released_and_its_slot_refills(self):
        names = ["A", "B"]
        patch, opened = fake_mido(names)
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            names[:] = ["B", "C"]
            mgr.refresh()
        self.assertTrue(opened["A"].closed)
        self.assertFalse(opened["B"].closed)
        self.assertEqual(sorted(s.name for s in mgr.slots if s.present), ["B", "C"])

    def test_alsa_client_suffix_change_keeps_the_slot(self):
        names = ["Synth:Synth MIDI 10:0", "Other:Other MIDI 11:0"]
        patch, opened = fake_mido(names)
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            names[0] = "Synth:Synth MIDI 27:0"
            mgr.refresh()
        self.assertEqual(mgr.slots[0].name, "Synth:Synth MIDI 27:0")
        self.assertEqual(mgr.slots[1].name, "Other:Other MIDI 11:0")
        self.assertIn("Synth:Synth MIDI 27:0", opened)
        self.assertFalse(opened["Other:Other MIDI 11:0"].closed)

    def test_explicit_assignment_follows_alsa_client_suffix_change(self):
        names = ["Synth:Synth MIDI 10:0"]
        patch, _ = fake_mido(names)
        with patch:
            mgr = MidiOutputManager(count=2)
            mgr.assign(0, "Synth:Synth MIDI 10:0")
            mgr.refresh()
            names[0] = "Synth:Synth MIDI 31:0"
            mgr.refresh()
        self.assertTrue(mgr.slots[0].explicit)
        self.assertEqual(mgr.slots[0].name, "Synth:Synth MIDI 31:0")
        self.assertTrue(mgr.slots[0].present)

    def test_slot_metrics_include_stable_port_key(self):
        patch, _ = fake_mido(["Synth:Synth MIDI 10:0"])
        with patch:
            mgr = MidiOutputManager(count=1)
            mgr.refresh()
            row = mgr.slot_metrics()[0]
        self.assertEqual(row["key"], "Synth:Synth MIDI")

    def test_failed_reopen_keeps_slot_name_and_retries_next_scan(self):
        patch, opened = fake_mido(["A"])
        with patch:
            mgr = MidiOutputManager(count=1)
            mgr.refresh()
            slot = mgr.slots[0]
            slot.close()  # simulate an unavailable handle while the enumerated name remains
            calls = []

            def broken(name):
                calls.append(name)
                raise OSError("busy")

            with mock.patch("pushgen.midi.output.mido.open_output", side_effect=broken):
                mgr.refresh()
                self.assertEqual(slot.name, "A")
                self.assertEqual(calls, ["A"])  # no duplicate open in the same scan

    def test_push_ports_are_never_auto_assigned(self):
        patch, opened = fake_mido(["Ableton Push 2 Live Port", "Ableton Push 2 User Port", "Synth"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
        self.assertEqual(sorted(opened), ["Synth"])

    def test_alsa_midi_through_is_never_auto_assigned(self):
        patch, opened = fake_mido(
            ["Midi Through:Midi Through Port-0 14:0", "NTS-1 digital kit:NTS-1 SOUND 32:0"]
        )
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
        self.assertEqual(list(opened), ["NTS-1 digital kit:NTS-1 SOUND 32:0"])

    def test_transient_rtmidi_client_is_never_auto_assigned(self):
        patch, opened = fake_mido(
            ["RtMidiIn Client:RtMidi input 135:0", "PlinkySynth MIDI:PlinkySynth MIDI 28:0"]
        )
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
        self.assertEqual(list(opened), ["PlinkySynth MIDI:PlinkySynth MIDI 28:0"])

    def test_explicit_push_assignment_is_still_honoured(self):
        patch, opened = fake_mido(["Ableton Push 2 Live Port", "Synth"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.assign(0, "Ableton Push 2 Live Port")
            mgr.refresh()
        self.assertIn("Ableton Push 2 Live Port", opened)


class TestSlotConcurrency(unittest.TestCase):
    def test_send_after_close_is_a_no_op(self):
        patch, opened = fake_mido(["A"])
        with patch:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            slot = next(s for s in mgr.slots if s.present)
            slot.close()
            slot.send(fake_message("note_on", note=60))  # must not raise or reach the port
        self.assertEqual(opened["A"].sent, [])

    def test_send_failure_warns_once_per_failure_run(self):
        patch, opened = fake_mido(["A"])
        with patch, self.assertLogs("pushgen.midi.output", level="WARNING") as logs:
            mgr = MidiOutputManager(count=8)
            mgr.refresh()
            slot = next(s for s in mgr.slots if s.present)
            opened["A"].fail = True
            for _ in range(5):
                slot.send(fake_message("note_on", note=60))
            opened["A"].fail = False
            slot.send(fake_message("note_on", note=61))
            opened["A"].fail = True
            slot.send(fake_message("note_on", note=62))
        self.assertEqual(len(logs.records), 2)  # one per failure run, not per note

    def test_slow_open_does_not_hold_the_engine_send_lock(self):
        from threading import Event, Thread

        patch, opened = fake_mido(["A"])
        with patch:
            mgr = MidiOutputManager(count=1)
            mgr.refresh()
            slot = mgr.slots[0]
            open_entered = Event()
            finish_open = Event()
            new_port = FakePort("A-replacement")

            def slow_open(name):
                open_entered.set()
                finish_open.wait(2.0)
                return new_port

            with mock.patch("pushgen.midi.output.mido.open_output", side_effect=slow_open):
                opener = Thread(target=slot.open, args=("A",))
                opener.start()
                self.assertTrue(open_entered.wait(1.0))
                send_done = Event()
                sender = Thread(target=lambda: (slot.send(fake_message("note_on")),
                                                send_done.set()))
                sender.start()
                try:
                    self.assertTrue(send_done.wait(0.5), "send blocked behind a slow port open")
                finally:
                    finish_open.set()
                    opener.join(1.0)
                    sender.join(1.0)

    def test_open_failure_warns_once_across_retries(self):
        def broken(name):
            raise OSError("busy")

        with mock.patch.multiple(
            "pushgen.midi.output.mido",
            get_output_names=lambda: ["A"],
            open_output=broken,
            Message=mock.MagicMock(side_effect=fake_message),
        ), self.assertLogs("pushgen.midi.output", level="WARNING") as logs:
            mgr = MidiOutputManager(count=8)
            for _ in range(4):  # hot-plug retries every interval
                mgr.refresh()
        self.assertEqual(len(logs.records), 1)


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
