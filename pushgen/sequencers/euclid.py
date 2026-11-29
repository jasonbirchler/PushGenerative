from __future__ import annotations

from ..config import (
    EUCLID_DEFAULT_NOTES,
    EUCLID_DEFAULT_PULSES,
    EUCLID_DEFAULT_RATE,
    EUCLID_DEFAULT_STEPS,
    RATE_DIVISIONS,
)
from ..core.scale import snap_to_scale
from .base import Lane, Sequencer


def euclidean(pulses: int, steps: int) -> list[int]:
    """Evenly distribute `pulses` over `steps` (Bresenham) -> list of 0/1."""
    if steps <= 0:
        return []
    pulses = max(0, min(pulses, steps))
    pattern: list[int] = []
    bucket = 0
    for _ in range(steps):
        bucket += pulses
        if bucket >= steps:
            bucket -= steps
            pattern.append(1)
        else:
            pattern.append(0)
    return pattern


def _snapped(notes, project):
    return tuple(snap_to_scale(n, project.root, project.scale) for n in notes)


def _pulse_notes(bits, notes):
    out: list[int | None] = []
    k = 0
    for bit in bits:
        if bit:
            out.append(notes[k % len(notes)])
            k += 1
        else:
            out.append(None)
    return tuple(out)


class EuclidSequencer(Sequencer):
    key = "euclid"
    label = "Euclidean"

    def length(self, clip) -> int:
        return int(clip.params.get("steps", EUCLID_DEFAULT_STEPS))

    def lanes(self, clip, device, project) -> list[Lane]:
        params = clip.params
        steps = self.length(clip)
        division = RATE_DIVISIONS[params.get("rate", EUCLID_DEFAULT_RATE)]
        if params.get("type", "lead") == "rhythm":
            return [
                Lane(
                    name=f"drum{i}",
                    channel=drum["channel"],
                    notes=_pulse_notes(
                        euclidean(drum["pulses"], steps),
                        _snapped([drum["note"]], project),
                    ),
                    division=division,
                )
                for i, drum in enumerate(params.get("drums", []))
            ]
        pulses = min(int(params.get("pulses", EUCLID_DEFAULT_PULSES)), steps)
        notes = _snapped(params.get("notes", EUCLID_DEFAULT_NOTES), project)
        if not notes:
            return []
        return [
            Lane(
                name="lead",
                channel=device.channel,
                notes=_pulse_notes(euclidean(pulses, steps), notes),
                division=division,
            )
        ]
