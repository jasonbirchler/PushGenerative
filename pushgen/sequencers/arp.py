"""Arpeggiator sequencer.

The selected pad notes are expanded across octaves, ordered by direction, snapped to
the project scale, and emitted as one continuous lane on the device channel.
"""

from __future__ import annotations

from ..config import (
    ARP_DEFAULT_DIRECTION,
    ARP_DEFAULT_NOTES,
    ARP_DEFAULT_OCTAVES,
    ARP_DEFAULT_RATE,
    ARP_DIRECTIONS,
    ARP_OCTAVES,
    RATE_DIVISIONS,
)
from ..core.scale import snap_to_scale
from .base import Lane, Sequencer


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _dedupe(notes):
    seen: set[int] = set()
    out: list[int] = []
    for note in notes:
        if note not in seen:
            seen.add(note)
            out.append(note)
    return out


def arp_notes(params, project) -> list[int]:
    selected = sorted({int(n) for n in params.get("notes", ARP_DEFAULT_NOTES)})
    if not selected:
        return []
    octaves = _clamp(int(params.get("octaves", ARP_DEFAULT_OCTAVES)), 1, ARP_OCTAVES[-1])
    direction = params.get("direction", ARP_DEFAULT_DIRECTION)
    if direction not in ARP_DIRECTIONS:
        direction = ARP_DEFAULT_DIRECTION

    ascending = [
        snap_to_scale(note + 12 * octave, project.root, project.scale)
        for octave in range(octaves)
        for note in selected
    ]
    ordered = _dedupe(ascending)
    if direction == "down":
        ordered.reverse()
    elif direction == "updown":
        ordered += ordered[-2:0:-1]
    return ordered


class ArpSequencer(Sequencer):
    key = "arp"
    label = "Arp"

    def lanes(self, clip, device, project) -> list[Lane]:
        notes = arp_notes(clip.params, project)
        if not notes:
            return []
        rate = clip.params.get("rate", ARP_DEFAULT_RATE)
        division = RATE_DIVISIONS.get(rate, RATE_DIVISIONS[ARP_DEFAULT_RATE])
        return [
            Lane(
                name="arp",
                channel=device.channel,
                notes=tuple(notes),
                division=division,
            )
        ]
