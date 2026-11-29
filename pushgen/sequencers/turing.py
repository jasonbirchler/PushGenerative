"""Turing machine sequencer (port of the Music Thing Modular Turing Machine).

A shift register emits one note per step from its value. The bit entering the
register is the bit that just left it, inverted with a probability set by the
`probability` parameter. At 0% the register simply rotates (a frozen loop); at
100% every step is inverted (a frozen mirror loop); values in between let the
register evolve. Unlike the CV original, every output note is snapped to the
project scale.
"""

from __future__ import annotations

import random

from ..config import (
    RATE_DIVISIONS,
    TURING_DEFAULT_LENGTH,
    TURING_DEFAULT_OCTAVES,
    TURING_DEFAULT_PROBABILITY,
    TURING_DEFAULT_RATE,
    TURING_DEFAULT_SEED,
    TURING_MAX_LENGTH,
    TURING_MIN_LENGTH,
    TURING_NOTE_BASE,
    TURING_OCTAVES,
)
from ..core.scale import snap_to_scale
from .base import Lane, Sequencer


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def register_length(params) -> int:
    return _clamp(int(params.get("length", TURING_DEFAULT_LENGTH)),
                  TURING_MIN_LENGTH, TURING_MAX_LENGTH)


def probability(params) -> int:
    return _clamp(int(params.get("probability", TURING_DEFAULT_PROBABILITY)), 0, 100)


def _octaves(params) -> int:
    return _clamp(int(params.get("octaves", TURING_DEFAULT_OCTAVES)),
                  TURING_OCTAVES[0], TURING_OCTAVES[-1])


def turing_sequence(params, project, steps: int | None = None) -> list[int]:
    """Deterministic register output for `steps` (one register width by default)."""
    length = register_length(params)
    steps = length if steps is None else steps
    rng = random.Random(int(params.get("seed", TURING_DEFAULT_SEED)))
    register = [rng.randint(0, 1) for _ in range(length)]
    flip_chance = probability(params) / 100.0
    span = _octaves(params) * 12
    max_value = (1 << length) - 1
    notes: list[int] = []
    for _ in range(steps):
        value = 0
        for bit in register:
            value = (value << 1) | bit
        raw = TURING_NOTE_BASE + round(span * value / max_value)
        notes.append(_clamp(snap_to_scale(raw, project.root, project.scale), 0, 127))
        outgoing = register.pop(0)
        injected = outgoing ^ (1 if rng.random() < flip_chance else 0)
        register.append(injected)
    return notes


class TuringSequencer(Sequencer):
    key = "turing"
    label = "Turing Machine"

    def length(self, clip) -> int:
        return register_length(clip.params)

    def lanes(self, clip, device, project) -> list[Lane]:
        length = self.length(clip)
        notes = turing_sequence(clip.params, project, steps=length)
        division = RATE_DIVISIONS.get(
            clip.params.get("rate", TURING_DEFAULT_RATE), RATE_DIVISIONS["1/16"]
        )
        return [
            Lane(
                name="turing",
                channel=device.channel,
                notes=tuple(notes),
                division=division,
            )
        ]
