"""Text helpers for the Push display.

Text is rasterised with Pillow once per (text, size) and cached as an 8-bit mask.
Callers compose those masks into a full RGB canvas, which the renderer converts to
BGR565. Caching keeps repeated labels off the per-frame rasterisation path.
"""

from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

Color = tuple[int, int, int]


@lru_cache(maxsize=64)
def font(size: int) -> ImageFont.FreeTypeFont:
    # Pillow 13 bundles its Aileron Regular fallback. Pillow is pinned and the tests keep
    # geometry exact while allowing a tiny glyph-mask tolerance across FreeType builds.
    # No pre-10.1 fallback: it silently switched to a different, fixed-size bitmap font.
    return ImageFont.load_default(size=size)


@lru_cache(maxsize=512)
def text_mask(text: str, size: int) -> Image.Image:
    if not text:
        return Image.new("L", (1, 1), 0)
    f = font(size)
    left, top, right, bottom = f.getbbox(text)
    width = max(1, right - left)
    height = max(1, bottom - top)
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).text((-left, -top), text, font=f, fill=255)
    return mask


def text_size(text: str, size: int) -> tuple[int, int]:
    return text_mask(text, size).size


def draw_text(
    canvas: Image.Image,
    xy: tuple[int, int],
    text: str,
    size: int,
    color: Color,
) -> None:
    if not text:
        return
    mask = text_mask(text, size)
    canvas.paste(Image.new("RGB", mask.size, color), xy, mask)


def draw_text_centered(
    canvas: Image.Image,
    center_x: int,
    y: int,
    text: str,
    size: int,
    color: Color,
) -> None:
    width, _ = text_size(text, size)
    draw_text(canvas, (center_x - width // 2, y), text, size, color)


def draw_text_right(
    canvas: Image.Image,
    right_x: int,
    y: int,
    text: str,
    size: int,
    color: Color,
) -> None:
    width, _ = text_size(text, size)
    draw_text(canvas, (right_x - width, y), text, size, color)
