"""Vector sequencer (port of VictorVector).

A 5x5 cell grid is walked on 16th notes. The cell under the playhead applies its own
move vectors on their clock intervals first, then the cell reached fires if active.
Cell (1,1) maps to Push pad (col 2, row 2), matching the reference's 3-cell offset on
an 8x8 grid. Playback is captured into a fixed-length lane so both engines can
schedule it; every emitted note is snapped to the project scale.
"""

from __future__ import annotations

import random

from ..config import (
    RATE_DIVISIONS,
    VECTOR_DEFAULT_RATE,
    VECTOR_DEFAULT_SEED,
    VECTOR_EVENTS,
    VECTOR_GRID,
    VECTOR_MAX_TIME,
    VECTOR_NOTE_BASE,
    VECTOR_OFFSET,
    VECTOR_RESET_X,
    VECTOR_RESET_Y,
    VECTOR_STEPS,
)
from ..core.scale import snap_to_scale
from .base import Lane, Sequencer


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _default_cell(x: int, y: int) -> dict:
    return {
        "note": _clamp(VECTOR_NOTE_BASE + 12 * x + 2 * y, 24, 96),
        "active": ((x + 1) + (y + 1)) % 3 != 0,
        "event": "none",
        "xt": 1,
        "x": 1,
        "yt": 1,
        "y": 0,
    }


def _default_cells() -> list[list[dict]]:
    return [[_default_cell(x, y) for y in range(VECTOR_GRID)] for x in range(VECTOR_GRID)]


def _normalize_cell(raw, default: dict) -> dict:
    if not isinstance(raw, dict):
        raw = {}
    event = raw.get("event", default["event"])
    return {
        "note": _clamp(int(raw.get("note", default["note"])), 0, 127),
        "active": bool(raw.get("active", default["active"])),
        "event": event if event in VECTOR_EVENTS else "none",
        "xt": _clamp(int(raw.get("xt", default["xt"])), 1, VECTOR_MAX_TIME),
        "x": _clamp(int(raw.get("x", default["x"])), 0, VECTOR_GRID - 1),
        "yt": _clamp(int(raw.get("yt", default["yt"])), 1, VECTOR_MAX_TIME),
        "y": _clamp(int(raw.get("y", default["y"])), 0, VECTOR_GRID - 1),
    }


def vector_cells(params) -> list[list[dict]]:
    """The clip's 5x5 cell grid, with defaults filled in for missing cells."""
    defaults = _default_cells()
    raw = params.get("cells")
    if not raw:
        return defaults
    cells: list[list[dict]] = []
    for x in range(VECTOR_GRID):
        row: list[dict] = []
        for y in range(VECTOR_GRID):
            try:
                stored = raw[x][y]
            except (IndexError, KeyError, TypeError):
                stored = {}
            row.append(_normalize_cell(stored, defaults[x][y]))
        cells.append(row)
    return cells


def cell_at_pad(col: int, row: int) -> tuple[int, int] | None:
    """Push pad (col, row) -> 0-based Vector cell (x, y), or None outside the 5x5."""
    x = col - VECTOR_OFFSET
    y = row - VECTOR_OFFSET
    if 0 <= x < VECTOR_GRID and 0 <= y < VECTOR_GRID:
        return x, y
    return None


def reset_position(params) -> tuple[int, int]:
    return (
        _clamp(int(params.get("reset_x", VECTOR_RESET_X)), 0, VECTOR_GRID - 1),
        _clamp(int(params.get("reset_y", VECTOR_RESET_Y)), 0, VECTOR_GRID - 1),
    )


def vector_sequence(
    params, project, steps: int | None = None, seed: int | None = None
) -> list[int | None]:
    """Simulate VictorVector playback into a list of notes (None for a rest)."""
    cells = vector_cells(params)
    reset_x, reset_y = reset_position(params)
    pos_x, pos_y = reset_x, reset_y
    tick = 0
    if seed is None:
        seed = int(params.get("seed", VECTOR_DEFAULT_SEED))
    rng = random.Random(seed)
    out: list[int | None] = []
    for _ in range(VECTOR_STEPS if steps is None else max(0, int(steps))):
        tick += 1
        current = cells[pos_x][pos_y]
        if tick % current["xt"] == 0:
            pos_x = (pos_x + current["x"]) % VECTOR_GRID
        if tick % current["yt"] == 0:
            pos_y = (pos_y + current["y"]) % VECTOR_GRID

        cell = cells[pos_x][pos_y]
        if cell["event"] == "random step":
            cell["x"] = rng.randint(0, VECTOR_GRID - 1)
            cell["y"] = rng.randint(0, VECTOR_GRID - 1)
        elif cell["event"] == "reset":
            pos_x, pos_y = reset_x, reset_y
            tick = 0

        if cell["active"]:
            out.append(snap_to_scale(cell["note"], project.root, project.scale))
        else:
            out.append(None)
    return out


class VectorSequencer(Sequencer):
    key = "vector"
    label = "Vector"

    def length(self, clip) -> int:
        return VECTOR_STEPS

    def lanes(self, clip, device, project) -> list[Lane]:
        rate = clip.params.get("rate", VECTOR_DEFAULT_RATE)
        division = RATE_DIVISIONS.get(rate, RATE_DIVISIONS[VECTOR_DEFAULT_RATE])
        return [
            Lane(
                name="vector",
                channel=device.channel,
                notes=tuple(vector_sequence(clip.params, project)),
                division=division,
            )
        ]
