"""Guards the isobar install the engine is written against.

The supported artifact is the PyPI release isobar==0.2.1 (what uv.lock and CI install).
GitHub installs report the same version string but different code (upstream master
renamed Timeline.running to is_running), so a source install is detected by its
direct_url.json metadata and reported with the fix, not an AttributeError at startup.
"""

from __future__ import annotations

import importlib.metadata
import inspect
import unittest

import isobar as iso

from pushgen.midi.output import DummyOutputDevice

REINSTALL = 'uv pip install --force-reinstall --no-deps "isobar==0.2.1"'


class IsobarInstallTests(unittest.TestCase):
    def test_installed_from_pypi_release(self):
        dist = importlib.metadata.distribution("isobar")
        self.assertIsNone(
            dist.read_text("direct_url.json"),
            f"isobar was installed from a source (GitHub) URL, not PyPI. Run: {REINSTALL}",
        )
        self.assertEqual(
            dist.version, "0.2.1",
            f"isobar must be the PyPI 0.2.1 release. Run: {REINSTALL}",
        )


class IsobarApiTests(unittest.TestCase):
    """The methods and arguments the isobar engine and clock call."""

    def setUp(self):
        self.timeline = iso.Timeline(120, output_device=DummyOutputDevice())

    def _params(self, method):
        return inspect.signature(method).parameters

    def test_schedule_supports_named_quantized_replacement(self):
        params = self._params(iso.Timeline.schedule)
        for name in ("params", "quantize", "name", "replace", "output_device"):
            self.assertIn(name, params, f"Timeline.schedule lacks {name!r}")

    def test_track_update_supports_quantize(self):
        self.assertIn("quantize", self._params(iso.Track.update))

    def test_transport_methods_exist(self):
        for name in ("tick", "start", "stop", "set_tempo", "set_output_device",
                     "unschedule"):
            self.assertTrue(callable(getattr(self.timeline, name, None)), name)

    def test_timeline_state_attributes_exist(self):
        for name in ("tracks", "actions", "current_time"):
            self.assertTrue(hasattr(self.timeline, name), name)


if __name__ == "__main__":
    unittest.main()
