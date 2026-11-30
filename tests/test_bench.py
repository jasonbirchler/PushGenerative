"""The benchmark harness runs hardware-free and reports the M14 metrics."""

import unittest

from pushgen import bench


class TestBenchHarness(unittest.TestCase):
    def test_short_run_reports_owner_loop_metrics(self):
        report = bench.run(seconds=0.4, edit_every=5)
        for key in ("tick_lateness_ms", "refresh_ms", "render_ms", "display_dispatch_ms"):
            self.assertIn("p99", report[key])
        self.assertEqual(report["midi_ports"]["open_slots"], 8)
        self.assertEqual(report["port_opens_during_run"], 0)
        self.assertEqual(report["port_closes_during_run"], 0)
        self.assertEqual(report["midi_output_errors"], 0)
        self.assertGreaterEqual(report["midi_messages"], report["note_on"])
        self.assertGreater(report["ticks"], 0)
        self.assertGreater(report["edits"], 0)
        self.assertGreaterEqual(report["missed_ticks"], 0)
        self.assertGreater(report["frames_pushed"], 0)
        self.assertGreaterEqual(report["frames_dropped"], 0)

    def test_synthetic_project_has_eight_playing_devices(self):
        state = bench.synthetic_project()
        self.assertEqual(len(state.devices), 8)
        self.assertTrue(all(d.active_row is not None for d in state.devices))


if __name__ == "__main__":
    unittest.main()
