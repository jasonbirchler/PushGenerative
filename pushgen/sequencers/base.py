"""Sequencer interface.

A sequencer turns a clip into lanes. A lane is one monophonic pattern on one MIDI
channel, with one entry per step (note or None for a rest). The isobar engine launches
one track per lane; the simple engine derives per-step notes from the same lanes.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from ..config import DEFAULT_VELOCITY, NUM_STEPS, STEP_BEATS


@dataclass(frozen=True)
class NoteOut:
    note: int
    velocity: int
    channel: int


@dataclass(frozen=True)
class Lane:
    name: str
    channel: int
    notes: tuple[int | None, ...]
    division: int = 1
    velocity: int = DEFAULT_VELOCITY

    @property
    def step_beats(self) -> float:
        return self.division * STEP_BEATS


class Sequencer:
    key: str = ""
    label: str = ""

    def length(self, clip) -> int:
        return NUM_STEPS

    def lanes(self, clip, device, project) -> list[Lane]:
        return []

    def notes(self, clip, step: int, device, project, rng: random.Random) -> list[NoteOut]:
        out: list[NoteOut] = []
        for lane in self.lanes(clip, device, project):
            if step % lane.division:
                continue
            note = lane.notes[(step // lane.division) % len(lane.notes)]
            if note is not None:
                out.append(NoteOut(note=note, velocity=lane.velocity, channel=lane.channel))
        return out
