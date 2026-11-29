"""Versioned project and settings persistence (M13).

Projects and settings are plain JSON files. The project file stores the complete
:class:`~pushgen.core.state.ProjectState` schema (devices, clips, sequencer params, CC
values); the settings file stores global application options, currently just the
"open last project or blank project" startup choice from the Setup view.

Loading never raises for a bad file: a corrupt project falls back to a blank (default)
project and a warning is logged. A missing settings file is created with defaults.
"""

from __future__ import annotations

import copy
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from .state import Clip, Device, ProjectState

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1
SETTINGS_VERSION = 1

DATA_DIR = Path(
    os.environ.get("PUSHGEN_DATA_DIR", Path.home() / ".config" / "pushgen")
).expanduser()
PROJECT_PATH = DATA_DIR / "project.json"
SETTINGS_PATH = DATA_DIR / "settings.json"


class ProjectFormatError(ValueError):
    """Raised when a stored project or settings file does not match the schema."""


@dataclass
class Settings:
    """Global application settings (one file, shared by every project)."""

    open_last_project: bool = True

    def to_dict(self) -> dict:
        return {
            "version": SETTINGS_VERSION,
            "open_last_project": self.open_last_project,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Settings:
        if not isinstance(data, dict):
            raise ProjectFormatError("settings must be a JSON object")
        version = data.get("version")
        if version != SETTINGS_VERSION:
            raise ProjectFormatError(f"unsupported settings version: {version!r}")
        return cls(open_last_project=_bool(data, "open_last_project", True))


def blank_project() -> ProjectState:
    """The project used on first run and when a saved project cannot be read."""
    return ProjectState.default()


def project_path() -> Path:
    return PROJECT_PATH


def settings_path() -> Path:
    return SETTINGS_PATH


def project_to_dict(state: ProjectState) -> dict:
    """Serialize the in-memory project to the versioned saved schema."""
    return {
        "version": SCHEMA_VERSION,
        "name": str(state.name),
        "tempo": float(state.tempo),
        "scale": str(state.scale),
        "root": int(state.root),
        "master_volume": int(state.master_volume),
        "open_last_project": bool(state.open_last_project),
        "devices": [_device_to_dict(device) for device in state.devices],
    }


def project_from_dict(data: dict) -> ProjectState:
    """Rebuild a :class:`ProjectState` from the saved schema.

    Raises :class:`ProjectFormatError` for a structurally invalid document.
    """
    if not isinstance(data, dict):
        raise ProjectFormatError("project must be a JSON object")
    version = data.get("version")
    if version != SCHEMA_VERSION:
        raise ProjectFormatError(f"unsupported project version: {version!r}")

    devices_raw = data.get("devices", [])
    if not isinstance(devices_raw, list):
        raise ProjectFormatError("devices must be a list")
    devices = [_device_from_dict(raw) for raw in devices_raw]

    return ProjectState(
        name=_str(data, "name", "Untitled"),
        tempo=_float(data, "tempo", 120.0),
        scale=_str(data, "scale", "major"),
        root=_int(data, "root", 0),
        master_volume=_int(data, "master_volume", 100),
        open_last_project=_bool(data, "open_last_project", True),
        devices=devices,
    )


def save_project(state: ProjectState, path: Path | None = None) -> Path:
    """Write ``state`` to ``path`` (default: the last project file)."""
    target = Path(path) if path is not None else project_path()
    _write_json(target, project_to_dict(state))
    return target


def load_project(path: Path | None = None) -> ProjectState:
    """Read a project, falling back to a blank project when it is missing or corrupt."""
    source = Path(path) if path is not None else project_path()
    try:
        text = source.read_text(encoding="utf-8")
    except FileNotFoundError:
        return blank_project()
    except OSError as exc:
        log.warning("could not read project %s: %s; starting blank", source, exc)
        return blank_project()

    try:
        data = json.loads(text)
        return project_from_dict(data)
    except (ValueError, TypeError, KeyError) as exc:
        log.warning("corrupt project %s: %s; starting blank", source, exc)
        return blank_project()


def save_settings(settings: Settings, path: Path | None = None) -> Path:
    """Write global settings to ``path`` (default: the settings file)."""
    target = Path(path) if path is not None else settings_path()
    _write_json(target, settings.to_dict())
    return target


def load_settings(path: Path | None = None) -> Settings:
    """Read settings, creating a defaults file when it is missing."""
    source = Path(path) if path is not None else settings_path()
    if not source.exists():
        settings = Settings()
        try:
            save_settings(settings, source)
        except OSError as exc:
            log.warning("could not create settings %s: %s", source, exc)
        return settings

    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        return Settings.from_dict(data)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        log.warning("corrupt settings %s: %s; using defaults", source, exc)
        return Settings()


def _device_to_dict(device: Device) -> dict:
    return {
        "name": str(device.name),
        "color": str(device.color),
        "channel": int(device.channel),
        "port": None if device.port is None else int(device.port),
        "muted": bool(device.muted),
        "volume": int(device.volume),
        "active_row": None if device.active_row is None else int(device.active_row),
        "mapping": None if device.mapping is None else str(device.mapping),
        "cc_values": {str(int(cc)): int(value) for cc, value in device.cc_values.items()},
        "clips": [_clip_to_dict(clip) for clip in device.clips],
    }


def _device_from_dict(raw) -> Device:
    if not isinstance(raw, dict):
        raise ProjectFormatError("device must be a JSON object")
    clips_raw = raw.get("clips", [])
    if not isinstance(clips_raw, list):
        raise ProjectFormatError("clips must be a list")
    cc_raw = raw.get("cc_values", {})
    if not isinstance(cc_raw, dict):
        raise ProjectFormatError("cc_values must be an object")
    cc_values: dict[int, int] = {}
    for cc, value in cc_raw.items():
        cc_values[int(cc)] = _clamp_cc(value)

    return Device(
        name=_str(raw, "name", "Device"),
        color=_str(raw, "color", "white"),
        channel=_int(raw, "channel", 0),
        port=_optional_int(raw, "port"),
        muted=_bool(raw, "muted", False),
        volume=_int(raw, "volume", 100),
        active_row=_optional_int(raw, "active_row"),
        mapping=_optional_str(raw, "mapping"),
        cc_values=cc_values,
        clips=[_clip_from_dict(clip) for clip in clips_raw],
    )


def _clip_to_dict(clip: Clip) -> dict:
    return {
        "col": int(clip.col),
        "row": int(clip.row),
        "sequencer": str(clip.sequencer),
        "length_bars": int(clip.length_bars),
        "swing": int(clip.swing),
        "params": copy.deepcopy(dict(clip.params)),
    }


def _clip_from_dict(raw) -> Clip:
    if not isinstance(raw, dict):
        raise ProjectFormatError("clip must be a JSON object")
    params = raw.get("params", {})
    if not isinstance(params, dict):
        raise ProjectFormatError("clip params must be an object")
    return Clip(
        col=_int(raw, "col", 0),
        row=_int(raw, "row", 0),
        sequencer=_str(raw, "sequencer", "euclid"),
        length_bars=_int(raw, "length_bars", 1),
        swing=_int(raw, "swing", 0),
        params=copy.deepcopy(params),
    )


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _str(data: dict, key: str, default: str) -> str:
    value = data.get(key, default)
    if not isinstance(value, str):
        raise ProjectFormatError(f"{key} must be a string")
    return value


def _optional_str(data: dict, key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ProjectFormatError(f"{key} must be a string or null")
    return value


def _int(data: dict, key: str, default: int) -> int:
    value = data.get(key, default)
    if isinstance(value, bool):
        raise ProjectFormatError(f"{key} must be an integer")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ProjectFormatError(f"{key} must be an integer") from exc


def _optional_int(data: dict, key: str) -> int | None:
    value = data.get(key)
    if value is None:
        return None
    return _int(data, key, 0)


def _float(data: dict, key: str, default: float) -> float:
    value = data.get(key, default)
    if isinstance(value, bool):
        raise ProjectFormatError(f"{key} must be a number")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ProjectFormatError(f"{key} must be a number") from exc


def _bool(data: dict, key: str, default: bool) -> bool:
    value = data.get(key, default)
    if not isinstance(value, bool):
        raise ProjectFormatError(f"{key} must be a boolean")
    return value


def _clamp_cc(value) -> int:
    if isinstance(value, bool):
        raise ProjectFormatError("cc_values must be integers")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ProjectFormatError("cc_values must be integers") from exc
    return max(0, min(127, number))
