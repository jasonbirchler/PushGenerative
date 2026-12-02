"""App startup/shutdown: every resource is released even when a later step fails."""

import json
import os
import signal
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

    def test_profile_is_written_when_owner_loop_is_interrupted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/profile.json"
            with mock.patch.object(app, "_run_loop", side_effect=KeyboardInterrupt):
                self.assertEqual(app.main(["--dry-run", "--profile-json", path]), 0)
            with open(path, encoding="utf-8") as handle:
                report = json.load(handle)
        self.assertFalse(report["loop_report_available"])
        self.assertEqual(report["engine"], "isobar")

    def test_profile_is_written_when_shutdown_is_interrupted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/profile.json"
            with mock.patch.object(app.Conductor, "stop", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    app.main(["--dry-run", "--profile-json", path])
            with open(path, encoding="utf-8") as handle:
                report = json.load(handle)
        self.assertEqual(report["engine"], "isobar")

    def test_sigterm_takes_clean_stop_path_and_restores_handler(self):
        previous = signal.getsignal(signal.SIGTERM)

        def terminate_during_loop(*args, **kwargs):
            os.kill(os.getpid(), signal.SIGTERM)

        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/profile.json"
            with mock.patch.object(app, "_run_loop", side_effect=terminate_during_loop):
                self.assertEqual(app.main(["--dry-run", "--profile-json", path]), 0)
            with open(path, encoding="utf-8") as handle:
                report = json.load(handle)
        self.assertFalse(report["loop_report_available"])
        self.assertEqual(signal.getsignal(signal.SIGTERM), previous)



if __name__ == "__main__":
    unittest.main()
