"""Scene renderer: 8x8 pad colors + playhead -> BGR565 960x160 frame.

Pure numpy (no PIL/cairo needed). Output matches push2-python's
FRAME_FORMAT_BGR565 expectation: shape (960, 160), dtype uint16, bit layout
[15..11 b4..b0 | 10..5 g5..g0 | 4..0 r4..r0].

The renderer keeps the last frame so the caller can push only on change.
"""

from __future__ import annotations

import numpy as np

from ..config import GRID

DISPLAY_W = 960
DISPLAY_H = 160

Color = tuple[int, int, int]


def bgr565(r: int, g: int, b: int) -> int:
    return ((b >> 3) << 11) | ((g >> 2) << 5) | (r >> 3)


class Renderer:
    def __init__(self) -> None:
        self._last: np.ndarray | None = None
        self.changed = True

    def render(
        self, colors: list[list[Color]], playhead: int | None = None
    ) -> np.ndarray:
        cell_w = DISPLAY_W // GRID
        cell_h = DISPLAY_H // GRID
        buf = np.zeros((DISPLAY_H, DISPLAY_W), dtype=np.uint16)
        for i in range(GRID):
            for j in range(GRID):
                r, g, b = colors[i][j]
                if playhead is not None and j == playhead:
                    r = min(255, r + 90)
                    g = min(255, g + 90)
                    b = min(255, b + 90)
                val = bgr565(r, g, b)
                buf[i * cell_h:(i + 1) * cell_h, j * cell_w:(j + 1) * cell_w] = val
        frame = buf.T.copy()  # (960, 160) = (pixel, line)
        self.changed = self._last is None or not np.array_equal(frame, self._last)
        self._last = frame
        return frame

    @property
    def last(self) -> np.ndarray | None:
        return self._last
