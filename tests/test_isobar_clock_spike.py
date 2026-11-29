"""M1 gate: isobar named-track quantized launch/stop, driven deterministically via tick()."""

import unittest

from pushgen.engine.isobar_clock import IsobarClock
from pushgen.midi.output import DummyOutputDevice

try:
    import isobar  # noqa: F401

    HAVE_ISOBAR = True
except Exception:
    HAVE_ISOBAR = False

TICKS_PER_BEAT = 24
EPS = 1e-6


class TimedOutput(DummyOutputDevice):
    def __init__(self):
        super().__init__()
        self.clock = None
        self.log = []

    def note_on(self, note=60, velocity=64, channel=0):
        super().note_on(note, velocity, channel)
        self.log.append(("on", round(self.clock.beat, 6), note, channel))

    def note_off(self, note=60, channel=0):
        super().note_off(note, channel)
        self.log.append(("off", round(self.clock.beat, 6), note, channel))


def make_clock(tempo=120):
    out = TimedOutput()
    clock = IsobarClock(tempo, out)
    out.clock = clock
    return clock, out


def run_to(clock, beat):
    while clock.beat + EPS < beat:
        clock.tick()


def ons(out, key=None):
    return [e for e in out.log if e[0] == "on" and (key is None or e[3] == key)]


@unittest.skipUnless(HAVE_ISOBAR, "isobar not installed")
class TestQuantizedLaunch(unittest.TestCase):
    def test_immediate_launch_plays_pattern_from_zero(self):
        clock, out = make_clock()
        clock.launch("a", [60, 62, 64, 65], channel=0)
        run_to(clock, 4.0)
        starts = [round(t, 3) for _, t, n, _ in ons(out) if n == 60]
        self.assertEqual(starts[0], 0.0)
        self.assertIn(1.0, [round(t, 3) for _, t, n, _ in ons(out)])

    def test_relaunch_starts_on_bar_boundary(self):
        clock, out = make_clock()
        clock.launch("a", [60, 62, 64, 65], channel=0)
        run_to(clock, 2.0)
        clock.launch("a", [70, 72], channel=0, quantize=4.0)
        run_to(clock, 8.0)
        new = [t for _, t, n, _ in ons(out) if n in (70, 72)]
        self.assertEqual(round(min(new), 6), 4.0)

    def test_no_old_pattern_note_after_boundary(self):
        clock, out = make_clock()
        clock.launch("a", [60, 62, 64, 65], channel=0)
        run_to(clock, 2.0)
        clock.launch("a", [70, 72], channel=0, quantize=4.0)
        run_to(clock, 8.0)
        late_old = [t for _, t, n, _ in ons(out) if n in (60, 62, 64, 65) and t >= 4.0 - EPS]
        self.assertEqual(late_old, [])

    def test_fine_quantize_grid(self):
        clock, out = make_clock()
        clock.launch("a", [60, 62], channel=0)
        run_to(clock, 2.5)
        clock.launch("a", [70], channel=0, quantize=1.0)
        run_to(clock, 6.0)
        new = [t for _, t, n, _ in ons(out) if n == 70]
        self.assertEqual(round(min(new), 6), 3.0)

    def test_stop_at_boundary(self):
        clock, out = make_clock()
        clock.launch("a", [60, 62, 64, 65], channel=0)
        run_to(clock, 2.0)
        clock.stop_lane("a", quantize=4.0)
        run_to(clock, 10.0)
        after = [t for _, t, n, _ in ons(out) if t >= 4.0 - EPS]
        self.assertEqual(after, [])

    def test_devices_are_independent(self):
        clock, out = make_clock()
        clock.launch("a", [60, 62, 64, 65], channel=0)
        clock.launch("b", [36, 38], channel=1)
        run_to(clock, 2.0)
        clock.launch("a", [70, 72], channel=0, quantize=4.0)
        run_to(clock, 8.0)
        b_times = [round(t, 3) for _, t, n, ch in ons(out) if ch == 1]
        self.assertIn(6.0, b_times)
        self.assertIn(2.0, b_times)

    def test_relaunch_does_not_double_schedule(self):
        clock, _ = make_clock()
        clock.launch("a", [60], channel=0)
        for _ in range(5):
            clock.launch("a", [60], channel=0, quantize=1.0)
        self.assertEqual(len([t for t in clock.timeline.tracks if t.name == "a"]), 1)

    def test_per_track_output_device_routes_notes(self):
        default = DummyOutputDevice()
        clock = IsobarClock(120, default)
        a = DummyOutputDevice()
        b = DummyOutputDevice()
        clock.launch("a", [60], output_device=a)
        clock.launch("b", [70], output_device=b)
        run_to(clock, 1.0)
        self.assertTrue(any(e[0] == "note_on" and e[1] == 60 for e in a.events))
        self.assertTrue(any(e[0] == "note_on" and e[1] == 70 for e in b.events))
        self.assertEqual(default.events, [])

    def test_long_run_no_drift_and_no_stuck_notes(self):
        clock, out = make_clock()
        clock.launch("a", [60, 62, 64, 65], channel=0)
        clock.launch("b", [36, 38, 40], channel=1)
        run_to(clock, 120.0)
        clock.stop_lane("a", quantize=4.0)
        clock.stop_lane("b", quantize=4.0)
        run_to(clock, 130.0)
        a_on = [t for _, t, n, ch in ons(out) if ch == 0]
        self.assertTrue(a_on)
        self.assertTrue(all(abs(t * 4 - round(t * 4)) < 1e-6 for t in a_on))
        self.assertEqual(round(max(a_on), 6), 119.75)
        balance = {}
        for kind, _, note, ch in out.log:
            key = (note, ch)
            balance[key] = balance.get(key, 0) + (1 if kind == "on" else -1)
        self.assertTrue(all(v == 0 for v in balance.values()), balance)


if __name__ == "__main__":
    unittest.main()
