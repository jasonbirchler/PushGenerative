"""Device CC mappings loaded from bundled JSON (M12).

The mappings are vendored from the Pencil Research MIDI Guide dataset
(https://github.com/pencilresearch/midi, CC-BY-SA-4.0) by
``tools/convert_midi_guide.py``. This module only reads the shipped JSON files; it never
reads the source CSV checkout and never touches the network. Devices without a bundled
mapping fall back to generic CC numbers in the Device view.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

MAPPING_DIR = Path(__file__).resolve().parent.parent / "data" / "midi_guide"
MAPPING_LICENSE = "CC-BY-SA-4.0"


@dataclass(frozen=True)
class CCParam:
    """One control-change parameter from the guide."""

    name: str
    cc: int
    section: str = ""
    minimum: int = 0
    maximum: int = 127
    default: int | None = None

    def clamp(self, value: int) -> int:
        return max(self.minimum, min(self.maximum, value))


@dataclass(frozen=True)
class DeviceMapping:
    """A device's CC table, keyed by a stable slug."""

    slug: str
    device: str
    manufacturer: str
    cc: tuple[CCParam, ...]

    def param(self, index: int) -> CCParam | None:
        if 0 <= index < len(self.cc):
            return self.cc[index]
        return None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _parse(data: dict) -> DeviceMapping:
    params = tuple(
        CCParam(
            name=str(entry.get("name", "")),
            cc=int(entry["cc"]),
            section=str(entry.get("section", "")),
            minimum=int(entry.get("min", 0)),
            maximum=int(entry.get("max", 127)),
            default=entry.get("default"),
        )
        for entry in data.get("cc", ())
    )
    slug = data.get("slug") or _slug(
        f"{data.get('manufacturer', '')}-{data.get('device', '')}"
    )
    return DeviceMapping(
        slug=str(slug),
        device=str(data.get("device", "")),
        manufacturer=str(data.get("manufacturer", "")),
        cc=params,
    )


@lru_cache(maxsize=1)
def load_mappings() -> dict[str, DeviceMapping]:
    """Load every bundled mapping, keyed by slug. Cached for the process lifetime."""
    mappings: dict[str, DeviceMapping] = {}
    if not MAPPING_DIR.is_dir():
        return mappings
    for path in sorted(MAPPING_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        mapping = _parse(data)
        mappings[mapping.slug] = mapping
    return mappings


def get_mapping(slug: str | None) -> DeviceMapping | None:
    if not slug:
        return None
    return load_mappings().get(slug)


def mapping_for(name: str | None) -> DeviceMapping | None:
    """Best-effort match a device/port name against bundled mappings.

    Matches when the normalized device name is a substring of the mapping's device,
    manufacturer, or slug (case-insensitive). Returns None when nothing fits, so the
    caller can fall back to generic CC numbers.
    """
    if not name:
        return None
    wanted = _slug(name)
    if not wanted:
        return None
    for mapping in load_mappings().values():
        device_slug = _slug(mapping.device)
        # Port names often carry a suffix ("Minitaur MIDI 1"): match either direction for
        # the device name/slug, but only the one-way direction for the manufacturer.
        if wanted in device_slug or wanted in mapping.slug:
            return mapping
        if len(device_slug) >= 4 and device_slug in wanted:
            return mapping
        if len(mapping.slug) >= 4 and mapping.slug in wanted:
            return mapping
        if wanted in _slug(mapping.manufacturer):
            return mapping
    return None


def mapping_for_device(device) -> DeviceMapping | None:
    """Resolve a mapping for a project Device (explicit slug wins over name match)."""
    explicit = get_mapping(getattr(device, "mapping", None))
    if explicit is not None:
        return explicit
    return mapping_for(getattr(device, "name", None))


def generic_params(count: int) -> tuple[CCParam, ...]:
    """Generic CC parameters used when a device has no bundled mapping."""
    return tuple(CCParam(name=f"CC {cc}", cc=cc) for cc in range(1, count + 1))


def device_params(device, count: int) -> tuple[CCParam, ...]:
    """The CC parameters shown/sent for a device: its mapping, or generic CCs."""
    mapping = mapping_for_device(device)
    if mapping is not None and mapping.cc:
        return mapping.cc
    return generic_params(count)
