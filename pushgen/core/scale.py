from __future__ import annotations

from ..config import SCALES


def scale_pitch_classes(root: int, scale_name: str) -> frozenset[int]:
    return frozenset((root + degree) % 12 for degree in SCALES[scale_name])


def snap_to_scale(note: int, root: int, scale_name: str) -> int:
    pitch_classes = scale_pitch_classes(root, scale_name)
    for distance in range(12):
        if (note - distance) % 12 in pitch_classes:
            return note - distance
        if (note + distance) % 12 in pitch_classes:
            return note + distance
    return note
