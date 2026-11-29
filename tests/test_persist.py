"""M13: versioned project and settings persistence."""

import json
import tempfile
import unittest
from pathlib import Path

from pushgen.core.persist import (
    SCHEMA_VERSION,
    SETTINGS_VERSION,
    Settings,
    blank_project,
    load_project,
    load_settings,
    project_from_dict,
    project_to_dict,
    save_project,
    save_settings,
)
from pushgen.core.state import Clip, Device, ProjectState, default_euclid_params


def full_project() -> ProjectState:
    """A project exercising every persisted field across all 8 devices."""
    state = ProjectState(
        name="Round Trip",
        tempo=133.7,
        scale="minor",
        root=3,
        master_volume=87,
        open_last_project=False,
    )
    for i in range(8):
        device = Device(
            name=f"Device {i + 1}",
            color="red",
            channel=i,
            port=i,
            muted=bool(i % 2),
            volume=64 + i,
            active_row=1 if i == 0 else None,
            mapping="moog-minitaur" if i == 0 else None,
        )
        device.cc_values = {74: 64 + i, 71: 12}
        device.clips.append(
            Clip(
                col=i,
                row=0,
                sequencer="euclid",
                length_bars=2,
                swing=17,
                params=default_euclid_params(),
            )
        )
        device.clips.append(
            Clip(
                col=i,
                row=1,
                sequencer="vector",
                length_bars=4,
                swing=0,
                params={
                    "preset": "daisy",
                    "generation": 2,
                    "note_scalar": 5,
                    "cells": [
                        [
                            {
                                "note": 48,
                                "active": True,
                                "event": "none",
                                "xt": 1,
                                "x": 1,
                                "yt": 2,
                                "y": 0,
                            }
                        ]
                    ],
                },
            )
        )
        state.devices.append(device)
    return state


class TestProjectRoundTrip(unittest.TestCase):
    def test_dict_round_trip_is_identical(self):
        state = full_project()
        self.assertEqual(project_from_dict(project_to_dict(state)), state)

    def test_file_round_trip_is_identical(self):
        state = full_project()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "project.json"
            self.assertEqual(save_project(state, path), path)
            self.assertTrue(path.is_file())
            self.assertEqual(load_project(path), state)
            self.assertFalse(path.with_name("project.json.tmp").exists())

    def test_saved_document_is_versioned_json(self):
        state = full_project()
        data = project_to_dict(state)
        self.assertEqual(data["version"], SCHEMA_VERSION)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.json"
            save_project(state, path)
            on_disk = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(on_disk, data)

    def test_cc_values_use_string_keys_on_disk(self):
        state = full_project()
        data = project_to_dict(state)
        self.assertEqual(data["devices"][1]["cc_values"], {"74": 65, "71": 12})

    def test_missing_project_falls_back_to_blank(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load_project(Path(tmp) / "missing.json"), blank_project())

    def test_corrupt_json_falls_back_to_blank_with_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertLogs("pushgen.core.persist", level="WARNING") as logs:
                state = load_project(path)
            self.assertEqual(state, blank_project())
            self.assertIn("corrupt project", logs.output[0])

    def test_unsupported_version_falls_back_to_blank(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.json"
            data = project_to_dict(full_project())
            data["version"] = SCHEMA_VERSION + 1
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertLogs("pushgen.core.persist", level="WARNING"):
                self.assertEqual(load_project(path), blank_project())

    def test_invalid_structure_falls_back_to_blank(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.json"
            path.write_text(json.dumps({"version": SCHEMA_VERSION, "devices": {}}),
                            encoding="utf-8")
            with self.assertLogs("pushgen.core.persist", level="WARNING"):
                self.assertEqual(load_project(path), blank_project())


class TestSettings(unittest.TestCase):
    def test_missing_settings_file_is_created_with_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "settings.json"
            settings = load_settings(path)
            self.assertEqual(settings, Settings())
            self.assertTrue(path.is_file())
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(
                data, {"version": SETTINGS_VERSION, "open_last_project": True}
            )

    def test_settings_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            save_settings(Settings(open_last_project=False), path)
            self.assertEqual(load_settings(path), Settings(open_last_project=False))

    def test_corrupt_settings_falls_back_to_defaults_with_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text('{"version": 99}', encoding="utf-8")
            with self.assertLogs("pushgen.core.persist", level="WARNING"):
                self.assertEqual(load_settings(path), Settings())
