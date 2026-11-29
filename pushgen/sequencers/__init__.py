"""Sequencer registry. Keys are stable identifiers stored in projects."""

from __future__ import annotations

from .arp import ArpSequencer
from .base import NoteOut, Sequencer
from .euclid import EuclidSequencer
from .lsystem import LSystemSequencer
from .turing import TuringSequencer
from .vector import VectorSequencer

SEQUENCERS: dict[str, Sequencer] = {
    seq.key: seq
    for seq in (
        EuclidSequencer(),
        ArpSequencer(),
        TuringSequencer(),
        VectorSequencer(),
        LSystemSequencer(),
    )
}


def get_sequencer(key: str) -> Sequencer:
    return SEQUENCERS[key]


__all__ = ["NoteOut", "Sequencer", "SEQUENCERS", "get_sequencer"]
