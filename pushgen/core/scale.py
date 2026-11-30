from __future__ import annotations

from functools import lru_cache

from ..config import SCALES


def scale_pitch_classes(root: int, scale_name: str) -> frozenset[int]:
    """Pitch classes for a root/scale; cache key includes mutable scale intervals."""
    root %= 12
    intervals = tuple(SCALES[scale_name])
    return _scale_pitch_classes(root, scale_name, intervals)


@lru_cache(maxsize=256)
def _scale_pitch_classes(
    root: int, scale_name: str, intervals: tuple[int, ...]
) -> frozenset[int]:
    return frozenset((root + degree) % 12 for degree in intervals)


def snap_to_scale(note: int, root: int, scale_name: str) -> int:
    pitch_classes = scale_pitch_classes(root, scale_name)
    for distance in range(12):
        if (note - distance) % 12 in pitch_classes:
            return note - distance
        if (note + distance) % 12 in pitch_classes:
            return note + distance
    return note
