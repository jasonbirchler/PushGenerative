"""Sequencer interface. Each sequencer type is one module; the registry maps keys to instances."""

from __future__ import annotations

import random
from dataclasses import dataclass

from ..config import NUM_STEPS


@dataclass(frozen=True)
class NoteOut:
    note: int
    velocity: int
    channel: int


class Sequencer:
    key: str = ""
    label: str = ""

    def length(self, clip) -> int:
        return NUM_STEPS

    def notes(self, clip, index: int, device, rng: random.Random) -> list[NoteOut]:
        return []
