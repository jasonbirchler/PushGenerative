"""Project state: a project owns up to 8 devices; each device owns clips on a row grid.

A clip's sequencer type decides what its params mean. Device.active_row is the row
currently playing on that device (None when stopped).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..config import (
    DEFAULT_ROOT,
    DEFAULT_SCALE,
    DEFAULT_TEMPO,
    DEFAULT_VOLUME,
    DEVICE_COLORS,
    EUCLID_DEFAULT_NOTES,
    EUCLID_DEFAULT_PULSES,
    EUCLID_DEFAULT_RATE,
    EUCLID_DEFAULT_STEPS,
    GRID,
    NUM_DEVICES,
)


@dataclass
class Clip:
    col: int
    row: int
    sequencer: str = "euclid"
    length_bars: int = 1
    swing: int = 0
    params: dict = field(default_factory=dict)


def default_euclid_params() -> dict:
    return {
        "type": "lead",
        "steps": EUCLID_DEFAULT_STEPS,
        "pulses": EUCLID_DEFAULT_PULSES,
        "rate": EUCLID_DEFAULT_RATE,
        "notes": list(EUCLID_DEFAULT_NOTES),
    }


@dataclass
class Device:
    name: str
    color: str
    channel: int = 0
    port: int | None = None
    muted: bool = False
    volume: int = DEFAULT_VOLUME
    active_row: int | None = None
    clips: list[Clip] = field(default_factory=list)

    def clip_at(self, row: int) -> Clip | None:
        for clip in self.clips:
            if clip.row == row:
                return clip
        return None

    def next_free_row(self) -> int | None:
        """First free row below the lowest-indexed gap after the last used row, else wrap."""
        used = {clip.row for clip in self.clips}
        last = max(used) if used else -1
        for row in range(last + 1, GRID):
            if row not in used:
                return row
        for row in range(GRID):
            if row not in used:
                return row
        return None


@dataclass
class ProjectState:
    name: str = "Untitled"
    tempo: int = DEFAULT_TEMPO
    scale: str = DEFAULT_SCALE
    root: int = DEFAULT_ROOT
    master_volume: int = DEFAULT_VOLUME
    open_last_project: bool = True
    devices: list[Device] = field(default_factory=list)

    def device(self, col: int) -> Device | None:
        if 0 <= col < len(self.devices):
            return self.devices[col]
        return None

    def active_clip(self, device: Device) -> Clip | None:
        if device.active_row is None:
            return None
        return device.clip_at(device.active_row)

    @classmethod
    def default(cls) -> ProjectState:
        devices = [
            Device(
                name=f"Device {i + 1}",
                color=DEVICE_COLORS[i % len(DEVICE_COLORS)],
                channel=i,
                port=i,
            )
            for i in range(NUM_DEVICES)
        ]
        state = cls(devices=devices)
        first = devices[0]
        first.clips.append(Clip(col=0, row=0, params=default_euclid_params()))
        first.active_row = 0
        return state
