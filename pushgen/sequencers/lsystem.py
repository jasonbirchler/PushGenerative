"""L-System sequencer (port of flora).

Flora's garden instruction is reduced to an axiom, a set of rewrite rules, an angle, and
a generation count. The sentence is expanded generation by generation, then read as a
turtle: ``F`` plays the current note, ``G`` rests, ``[``/``]`` save/restore the note,
``+``/``-`` move by the preset angle, and ``!`` moves by a seeded random angle. Every
other character (including digits) is silent, matching flora's sound path.

Notes are indices into a 24-note, scale-locked run built from the project root and
scale, so every emitted MIDI note is in scale. The note cursor starts at the middle of
that run. Unlike flora's edge-case wrapping, note indices wrap modulo the run length.

The expanded sentence is captured into a fixed-length lane so both engines can schedule
it; the lane is an integer number of sentence repeats.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from ..config import (
    LSYSTEM_BASE_OCTAVE,
    LSYSTEM_DEFAULT_GENERATION,
    LSYSTEM_DEFAULT_NOTE_SCALAR,
    LSYSTEM_DEFAULT_PRESET,
    LSYSTEM_DEFAULT_RATE,
    LSYSTEM_DEFAULT_SEED,
    LSYSTEM_MAX_SENTENCE_LENGTH,
    LSYSTEM_NOTE_SCALAR_RANGE,
    LSYSTEM_PRESETS,
    LSYSTEM_RANDOM_ANGLE_MAX,
    LSYSTEM_SCALE_LENGTH,
    LSYSTEM_STEPS,
    RATE_DIVISIONS,
    SCALES,
)
from .base import Lane, Sequencer


@dataclass(frozen=True)
class LSystemPreset:
    name: str
    axiom: str
    rules: tuple[tuple[str, str], ...]
    angle: float
    max_generations: int

    @property
    def rule_map(self) -> dict[str, str]:
        return dict(self.rules)


def preset(name: str | None) -> LSystemPreset:
    key = name if name in LSYSTEM_PRESETS else LSYSTEM_DEFAULT_PRESET
    raw = LSYSTEM_PRESETS[key]
    return LSystemPreset(
        name=key,
        axiom=str(raw["axiom"]),
        rules=tuple(tuple(rule) for rule in raw["rules"]),
        angle=float(raw["angle"]),
        max_generations=int(raw["max_generations"]),
    )


def preset_for(params) -> LSystemPreset:
    return preset(params.get("preset", LSYSTEM_DEFAULT_PRESET))


def generation_for(preset_obj: LSystemPreset, params) -> int:
    raw = params.get("generation", LSYSTEM_DEFAULT_GENERATION)
    try:
        generation = int(raw)
    except (TypeError, ValueError):
        generation = LSYSTEM_DEFAULT_GENERATION
    return max(0, min(generation, preset_obj.max_generations))


def expand_sentence(
    axiom: str, rules, generations: int, max_length: int = LSYSTEM_MAX_SENTENCE_LENGTH
) -> str:
    """Rewrite ``axiom`` for ``generations`` steps, capped like flora's sentence cap."""
    rule_map = dict(rules)
    sentence = axiom
    for _ in range(max(0, int(generations))):
        sentence = _rewrite_capped(sentence, rule_map, max_length)
        if len(sentence) >= max_length:
            break
    return sentence


def _rewrite_capped(sentence: str, rule_map: dict, limit: int) -> str:
    """One rewrite pass that stops building at ``limit`` characters.

    Equal to ``rewrite(sentence)[:limit]`` because rewriting is per-character, but the
    full (possibly much longer) string is never constructed.
    """
    parts: list[str] = []
    total = 0
    for char in sentence:
        piece = rule_map.get(char, char)
        room = limit - total
        if len(piece) >= room:
            parts.append(piece[:room])
            break
        parts.append(piece)
        total += len(piece)
    return "".join(parts)


def scale_notes(project, length: int = LSYSTEM_SCALE_LENGTH) -> tuple[int, ...]:
    """A scale-locked run of MIDI notes starting at the project root in base octave."""
    intervals = SCALES[project.scale]
    root = int(project.root) % 12
    base = 12 * (LSYSTEM_BASE_OCTAVE + 1) + root
    return tuple(
        base + intervals[i % len(intervals)] + 12 * (i // len(intervals))
        for i in range(length)
    )


def _note_scalar(params) -> float:
    raw = params.get("note_scalar", LSYSTEM_DEFAULT_NOTE_SCALAR)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = LSYSTEM_DEFAULT_NOTE_SCALAR
    return max(float(LSYSTEM_NOTE_SCALAR_RANGE[0]),
               min(float(LSYSTEM_NOTE_SCALAR_RANGE[1]), value))


def _angle(params, preset_obj: LSystemPreset) -> float:
    raw = params.get("angle", preset_obj.angle)
    try:
        return math.radians(float(raw))
    except (TypeError, ValueError):
        return math.radians(preset_obj.angle)


def _random_angles(seed: int):
    """Random turn angles, drawn on demand in the order '!' symbols consume them."""
    rng = random.Random(seed)
    while True:
        yield math.radians(rng.uniform(0, LSYSTEM_RANDOM_ANGLE_MAX) * rng.choice((-1, 1)))


def sentence_notes(
    sentence: str,
    preset_obj: LSystemPreset,
    project,
    note_scalar: float | None = None,
    seed: int | None = None,
    angle: float | None = None,
) -> list[int | None]:
    """Read a sentence as one pass of the flora note model -> notes and rests."""
    notes = scale_notes(project)
    size = len(notes)
    cursor = size // 2
    stack: list[int] = []
    scalar = (
        LSYSTEM_DEFAULT_NOTE_SCALAR if note_scalar is None else float(note_scalar)
    )
    theta = math.radians(preset_obj.angle) if angle is None else float(angle)
    if seed is None:
        seed = LSYSTEM_DEFAULT_SEED
    random_angles = _random_angles(int(seed))
    out: list[int | None] = []
    for char in sentence:
        if char == "F":
            out.append(notes[cursor])
        elif char == "G":
            out.append(None)
        elif char == "[":
            stack.append(cursor)
        elif char == "]":
            if stack:
                cursor = stack.pop()
        elif char == "+":
            cursor = (cursor + math.ceil(scalar * theta)) % size
        elif char == "-":
            cursor = (cursor - math.ceil(scalar * theta)) % size
        elif char == "!":
            cursor = (cursor + math.ceil(scalar * next(random_angles))) % size
    return out


def lsystem_sequence(
    params,
    project,
    steps: int | None = None,
    seed: int | None = None,
) -> list[int | None]:
    """Capture the sentence playback into ``steps`` fixed-length lane entries."""
    steps = LSYSTEM_STEPS if steps is None else max(0, int(steps))
    preset_obj = preset_for(params)
    sentence = expand_sentence(
        preset_obj.axiom, preset_obj.rules, generation_for(preset_obj, params)
    )
    if seed is None:
        raw_seed = params.get("seed", LSYSTEM_DEFAULT_SEED)
        try:
            seed = int(raw_seed)
        except (TypeError, ValueError):
            seed = LSYSTEM_DEFAULT_SEED
    scalar = _note_scalar(params)
    theta = _angle(params, preset_obj)
    pass_notes = sentence_notes(
        sentence, preset_obj, project, note_scalar=scalar, seed=seed, angle=theta
    )
    if not pass_notes:
        return [None] * steps
    out: list[int | None] = []
    while len(out) < steps:
        out.extend(pass_notes)
    return out[:steps]


class LSystemSequencer(Sequencer):
    key = "lsystem"
    label = "L-System"

    def length(self, clip) -> int:
        return LSYSTEM_STEPS

    def lanes(self, clip, device, project) -> list[Lane]:
        rate = clip.params.get("rate", LSYSTEM_DEFAULT_RATE)
        division = RATE_DIVISIONS.get(rate, RATE_DIVISIONS[LSYSTEM_DEFAULT_RATE])
        return [
            Lane(
                name="lsystem",
                channel=device.channel,
                notes=tuple(lsystem_sequence(clip.params, project)),
                division=division,
            )
        ]
