"""App startup/shutdown: every resource is released even when a later step fails."""

import json
import tempfile
import unittest
from unittest import mock

from pushgen import app
from pushgen.midi.output import MidiOutputManager


class TestStartupCleanup(unittest.TestCase):
    def test_midi_manager_is_closed_when_transport_creation_fails(self):
        with mock.patch("pushgen.midi.output.mido.get_output_names", return_value=["Synth"]), \
                mock.patch("pushgen.midi.output.mido.open_output",
                           return_value=mock.MagicMock()), \
                mock.patch.object(app, "PushTransport", side_effect=RuntimeError("no Push")), \
                mock.patch.object(MidiOutputManager, "close") as close:
            with self.assertRaises(RuntimeError):
                app.main([])
        close.assert_called_once()

    def test_dry_run_writes_buffered_profile_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/profile.json"
            self.assertEqual(app.main(["--dry-run", "--profile-json", path]), 0)
            with open(path, encoding="utf-8") as handle:
                report = json.load(handle)
        for key in ("tick_lateness_ms", "drain_ms", "refresh_ms",
                    "render_ms", "display_push_ms", "frames_pushed",
                    "frames_dropped", "missed_ticks", "note_on", "hotplug_scans"):
            self.assertIn(key, report)

    def test_dry_run_exits_cleanly_and_reports_events(self):
        with mock.patch("builtins.print") as printed:
            self.assertEqual(app.main(["--dry-run"]), 0)
        self.assertTrue(any("dry-run:" in str(c.args[0]) for c in printed.call_args_list))


if __name__ == "__main__":
    unittest.main()
