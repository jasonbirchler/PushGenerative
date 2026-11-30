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
from functools import lru_cache

from ..config import (
    RATE_DIVISIONS,
    SCALES,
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
    return list(_sequence(
        length,
        steps,
        probability(params),
        _octaves(params),
        int(params.get("seed", TURING_DEFAULT_SEED)),
        project.root % 12,
        project.scale,
        tuple(SCALES[project.scale]),
    ))


@lru_cache(maxsize=512)
def _sequence(length: int, steps: int, pct: int, octaves: int, seed: int,
              root: int, scale_name: str, scale_intervals: tuple[int, ...]) -> tuple[int, ...]:
    """Pure function of its inputs, so the result is memoized.

    The register is one integer, MSB = oldest bit. Each step emits the register value,
    then shifts left (dropping the outgoing MSB) and injects the outgoing bit inverted
    with probability ``pct``. One ``random()`` draw per step keeps seeded output stable.
    """
    rng = random.Random(seed)
    value = 0
    for _ in range(length):
        value = (value << 1) | rng.randint(0, 1)
    flip_chance = pct / 100.0
    span = octaves * 12
    max_value = (1 << length) - 1
    notes: list[int] = []
    for _ in range(steps):
        raw = TURING_NOTE_BASE + round(span * value / max_value)
        notes.append(_clamp(snap_to_scale(raw, root, scale_name), 0, 127))
        outgoing = (value >> (length - 1)) & 1
        injected = outgoing ^ (1 if rng.random() < flip_chance else 0)
        value = ((value << 1) & max_value) | injected
    return tuple(notes)


class TuringSequencer(Sequencer):
    key = "turing"
    label = "Turing Machine"

    def length(self, clip) -> int:
        return register_length(clip.params)

    def lanes(self, clip, device, project) -> list[Lane]:
        length = self.length(clip)
        notes = _sequence(
            length,
            length,
            probability(clip.params),
            _octaves(clip.params),
            int(clip.params.get("seed", TURING_DEFAULT_SEED)),
            project.root % 12,
            project.scale,
            tuple(SCALES[project.scale]),
        )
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
