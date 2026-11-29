"""Project state: a project owns up to 8 devices; each device owns clips on a grid.

Clip step data is only used by the Euclidean sequencer for now; other sequencer
types add their own params in their lanes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..config import (
    DEFAULT_ROOT,
    DEFAULT_SCALE,
    DEFAULT_TEMPO,
    DEVICE_COLORS,
    EUCLID_DEFAULT_NOTES,
    EUCLID_DEFAULT_PULSES,
    EUCLID_DEFAULT_RATE,
    EUCLID_DEFAULT_STEPS,
    NUM_DEVICES,
    NUM_STEPS,
)


@dataclass
class Step:
    on: bool = False
    note: int = 60
    velocity: int = 100
    probability: float = 1.0


@dataclass
class Clip:
    col: int
    row: int
    sequencer: str = "euclid"
    length_bars: int = 1
    swing: int = 0
    params: dict = field(default_factory=dict)
    steps: list[Step] = field(default_factory=list)


@dataclass
class Device:
    name: str
    color: str
    channel: int = 0
    muted: bool = False
    active_row: int = 0
    clips: list[Clip] = field(default_factory=list)

    def clip_at(self, row: int) -> Clip | None:
        for clip in self.clips:
            if clip.row == row:
                return clip
        return None


@dataclass
class ProjectState:
    name: str = "Untitled"
    tempo: int = DEFAULT_TEMPO
    scale: str = DEFAULT_SCALE
    root: int = DEFAULT_ROOT
    devices: list[Device] = field(default_factory=list)

    def device(self, col: int) -> Device | None:
        if 0 <= col < len(self.devices):
            return self.devices[col]
        return None

    def active_clip(self, device: Device) -> Clip | None:
        return device.clip_at(device.active_row)

    @classmethod
    def default(cls) -> ProjectState:
        devices = [
            Device(
                name=f"Device {i + 1}",
                color=DEVICE_COLORS[i % len(DEVICE_COLORS)],
                channel=i,
            )
            for i in range(NUM_DEVICES)
        ]
        state = cls(devices=devices)
        state.devices[0].clips.append(_default_euclid_clip(col=0, row=0))
        return state


def _default_euclid_clip(col: int, row: int) -> Clip:
    on_steps = {0, 4}
    steps = [
        Step(
            on=j in on_steps,
            note=EUCLID_DEFAULT_NOTES[0],
        )
        for j in range(NUM_STEPS)
    ]
    return Clip(
        col=col,
        row=row,
        sequencer="euclid",
        params={
            "type": "lead",
            "steps": EUCLID_DEFAULT_STEPS,
            "pulses": EUCLID_DEFAULT_PULSES,
            "rate": EUCLID_DEFAULT_RATE,
            "notes": list(EUCLID_DEFAULT_NOTES),
        },
        steps=steps,
    )
