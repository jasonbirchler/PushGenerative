from __future__ import annotations

import random

from .base import NoteOut, Sequencer


class EuclidSequencer(Sequencer):
    key = "euclid"
    label = "Euclidean"

    def length(self, clip) -> int:
        return len(clip.steps)

    def notes(self, clip, index: int, device, rng: random.Random) -> list[NoteOut]:
        if index >= len(clip.steps):
            return []
        step = clip.steps[index]
        if not step.on:
            return []
        if rng.random() > step.probability:
            return []
        return [NoteOut(note=step.note, velocity=step.velocity, channel=device.channel)]
