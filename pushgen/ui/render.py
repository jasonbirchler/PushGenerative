"""DisplayModel -> BGR565 960x160 frame.

Composes the PRD layout (header boxes, project info / title / note view, footer
device VU boxes) into one Pillow canvas, then converts it to the uint16 BGR565
buffer push2-python expects: shape (960, 160), bit layout
[15..11 b4..b0 | 10..5 g5..g0 | 4..0 r4..r0].

The renderer keeps the previous frame so the caller can push only on change.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from ..config import DISPLAY_BACKGROUND, DISPLAY_GRID, DISPLAY_TEXT, DISPLAY_TEXT_DIM
from .display_model import DisplayModel
from .layout import (
    COLUMNS,
    DISPLAY_H,
    DISPLAY_W,
    FOOTER_BOX_H,
    FOOTER_LEVEL_MAX,
    FOOTER_SIZE,
    FOOTER_TOP,
    HEADER_BOX_H,
    HEADER_LABEL_Y,
    HEADER_TOP,
    LABEL_SIZE,
    LEFT_X,
    LINE_H,
    LINE_SIZE,
    MAIN_BOTTOM,
    MAIN_TOP,
    THIRD_W,
    TITLE_SIZE,
    VALUE_SIZE,
    column_box,
    lighten,
    rgb,
)
from .text import draw_text, draw_text_centered

Color = tuple[int, int, int]


def bgr565(r: int, g: int, b: int) -> int:
    return ((b >> 3) << 11) | ((g >> 2) << 5) | (r >> 3)


class Renderer:
    def __init__(self) -> None:
        self._last: np.ndarray | None = None
        self.changed = True

    def render(self, model: DisplayModel) -> np.ndarray:
        canvas = Image.new("RGB", (DISPLAY_W, DISPLAY_H), DISPLAY_BACKGROUND)
        draw = ImageDraw.Draw(canvas)

        self._draw_header(canvas, draw, model)
        self._draw_main(canvas, draw, model)
        self._draw_footer(canvas, draw, model)

        frame = self._to_bgr565(canvas)
        self.changed = self._last is None or not np.array_equal(frame, self._last)
        self._last = frame
        return frame

    @property
    def last(self) -> np.ndarray | None:
        return self._last

    def _draw_header(
        self, canvas: Image.Image, draw: ImageDraw.ImageDraw, model: DisplayModel
    ) -> None:
        for column in range(COLUMNS):
            cell = model.header[column] if column < len(model.header) else None
            label = cell.label if cell else ""
            value = cell.value if cell else ""
            fill = cell.fill if cell else 0
            color = rgb(cell.color) if cell else DISPLAY_TEXT

            left, top, right, bottom = column_box(column, HEADER_TOP, HEADER_BOX_H)
            draw.rectangle((left, top, right, bottom), outline=color)

            if fill > 0:
                width = int((right - left - 2) * min(fill, 127) / 127)
                if width > 0:
                    draw.rectangle(
                        (left + 1, top + 1, left + 1 + width, bottom - 1),
                        fill=lighten(color),
                    )

            draw_text_centered(
                canvas, (left + right) // 2, top + 3, value, VALUE_SIZE, color
            )
            draw_text_centered(canvas, (left + right) // 2, HEADER_LABEL_Y, label,
                               LABEL_SIZE, color)

    def _draw_main(
        self, canvas: Image.Image, draw: ImageDraw.ImageDraw, model: DisplayModel
    ) -> None:
        for index, line in enumerate(model.info_lines[:4]):
            draw_text(canvas, (LEFT_X, MAIN_TOP + index * LINE_H), line, LINE_SIZE,
                      DISPLAY_TEXT_DIM)

        title_center = THIRD_W + THIRD_W // 2
        draw_text_centered(canvas, title_center, MAIN_TOP, model.title, TITLE_SIZE,
                           DISPLAY_TEXT)

        right_left = THIRD_W * 2 + 8
        right_right = DISPLAY_W - 8
        draw.rectangle((right_left, MAIN_TOP, right_right, MAIN_BOTTOM), outline=DISPLAY_GRID)
        self._draw_notes(canvas, draw, model, right_left, right_right)

    def _draw_notes(
        self,
        canvas: Image.Image,
        draw: ImageDraw.ImageDraw,
        model: DisplayModel,
        left: int,
        right: int,
    ) -> None:
        notes = model.notes
        if not notes:
            return
        top = MAIN_TOP + 4
        bottom = MAIN_BOTTOM - 4
        low = min(notes)
        span = max(1, max(notes) - low)
        count = len(notes)
        step = max(1, (right - left - 8) // count)
        offset = model.playhead or 0
        color = rgb(model.accent)

        for index, note in enumerate(notes):
            x = left + 4 + int(((index - offset) % count) * step)
            y = bottom - int((note - low) / span * (bottom - top))
            draw.rectangle((x, y - 2, x + max(2, step - 4), y + 2), fill=color)

    def _draw_footer(
        self, canvas: Image.Image, draw: ImageDraw.ImageDraw, model: DisplayModel
    ) -> None:
        for column in range(COLUMNS):
            cell = model.footer[column] if column < len(model.footer) else None
            if cell is None or not cell.name:
                continue
            color = rgb(cell.color)
            left, top, right, bottom = column_box(column, FOOTER_TOP, FOOTER_BOX_H)

            draw.rectangle((left, top, right, bottom), outline=color, width=2 if cell.active else 1)

            level = max(0, min(FOOTER_LEVEL_MAX, cell.level))
            if level:
                height = int((bottom - top - 2) * level / FOOTER_LEVEL_MAX)
                if height:
                    draw.rectangle(
                        (left + 1, bottom - 1 - height, right - 1, bottom - 1),
                        fill=lighten(color),
                    )

            draw_text_centered(
                canvas, (left + right) // 2, (top + bottom) // 2 - 6, cell.name,
                FOOTER_SIZE, color,
            )

    @staticmethod
    def _to_bgr565(canvas: Image.Image) -> np.ndarray:
        rgb_arr = np.asarray(canvas, dtype=np.uint16)
        r = rgb_arr[:, :, 0]
        g = rgb_arr[:, :, 1]
        b = rgb_arr[:, :, 2]
        frame = ((b >> 3) << 11) | ((g >> 2) << 5) | (r >> 3)
        return frame.T.copy()
