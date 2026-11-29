"""Display geometry for the 960x160 Push 2 screen.

Header: eight value boxes (20 px) with 12 px labels underneath.
Main: left/centre/right thirds (project info, page title, note visualisation).
Footer: eight device boxes with a VU fill.
"""

from __future__ import annotations

from ..config import DISPLAY_TEXT, PALETTE

DISPLAY_W = 960
DISPLAY_H = 160

COLUMNS = 8
COLUMN_W = DISPLAY_W // COLUMNS
MARGIN = 4
INNER_W = COLUMN_W - 2 * MARGIN

HEADER_TOP = 2
HEADER_BOX_H = 20
HEADER_LABEL_Y = 23
VALUE_SIZE = 14
LABEL_SIZE = 12

MAIN_TOP = 38
MAIN_BOTTOM = 120
THIRD_W = DISPLAY_W // 3
LEFT_X = 8
LINE_SIZE = 14
LINE_H = 18
TITLE_SIZE = 20

FOOTER_TOP = 124
FOOTER_BOX_H = HEADER_BOX_H
FOOTER_SIZE = 12
FOOTER_LEVEL_MAX = 127

Color = tuple[int, int, int]


def rgb(name: str, fallback: Color = DISPLAY_TEXT) -> Color:
    return PALETTE.get(name, fallback)


def lighten(color: Color, amount: float = 0.6) -> Color:
    r, g, b = color
    return (
        int(r + (255 - r) * amount),
        int(g + (255 - g) * amount),
        int(b + (255 - b) * amount),
    )


def column_box(column: int, top: int, height: int) -> tuple[int, int, int, int]:
    left = column * COLUMN_W + MARGIN
    return left, top, left + INNER_W, top + height
