import base64
import hashlib
import unittest
import zlib
from pathlib import Path
from unittest import mock

import numpy as np
import PIL

from pushgen.ui import render
from pushgen.ui.display_model import DisplayModel, FooterCell, HeaderCell
from pushgen.ui.render import Renderer, bgr565


def sample_model(playhead: int | None = 3) -> DisplayModel:
    return DisplayModel(
        title="Note",
        info_lines=("Tempo 120", "Root C", "Scale Major", "Untitled"),
        header=tuple(
            HeaderCell(label, value, fill)
            for label, value, fill in (
                ("Type", "Lead", 0),
                ("Pulse", "4", 56),
                ("Steps", "8", 63),
                ("Rate", "1/16", 16),
                ("Swing", "0", 0),
                ("Length", "1 bar", 32),
                ("Notes", "4", 63),
                ("Seq", "Euclid", 0),
            )
        ),
        footer=tuple(
            FooterCell(f"D{i + 1}", color, active=i == 0, level=90 if i == 0 else 0)
            for i, color in enumerate(
                ("red", "green", "blue", "yellow", "cyan", "magenta", "orange", "white")
            )
        ),
        playhead=playhead,
        notes=(60, 62, 64, 65),
        accent="red",
    )


class TestFrame(unittest.TestCase):
    def test_shape_and_dtype(self):
        frame = Renderer().render(sample_model())
        self.assertEqual(frame.shape, (960, 160))
        self.assertEqual(frame.dtype.name, "uint16")

    def test_first_render_is_changed(self):
        r = Renderer()
        r.render(sample_model())
        self.assertTrue(r.changed)

    def test_unchanged_scene_is_not_changed(self):
        r = Renderer()
        model = sample_model()
        r.render(model)
        r.render(model)
        self.assertFalse(r.changed)

    def test_playhead_change_is_changed(self):
        r = Renderer()
        r.render(sample_model(playhead=0))
        r.render(sample_model(playhead=1))
        self.assertTrue(r.changed)

    def test_title_is_rendered(self):
        frame = Renderer().render(sample_model())
        region = frame[320:640, 38:60]
        self.assertTrue((region != 0).any())


class TestLayout(unittest.TestCase):
    def test_header_box_outline_uses_cell_color(self):
        model = sample_model()
        model = DisplayModel(
            title=model.title,
            header=(HeaderCell("Type", "Lead", color="red"),),
        )
        frame = Renderer().render(model)
        self.assertEqual(int(frame[4, 2]), bgr565(255, 0, 0))

    def test_footer_vu_fill_uses_lighter_device_color(self):
        model = DisplayModel(
            title="Session",
            footer=(FooterCell("D1", "green", active=True, level=127),),
        )
        frame = Renderer().render(model)
        self.assertEqual(int(frame[50, 140]), bgr565(153, 255, 153))

    def test_footer_vu_fill_is_horizontal(self):
        model = DisplayModel(
            title="Session",
            footer=(FooterCell("D1", "green", active=True, level=64),),
        )
        frame = Renderer().render(model)
        lighter = bgr565(153, 255, 153)
        self.assertEqual(int(frame[10, 140]), lighter)
        self.assertEqual(int(frame[100, 140]), 0)

    def test_empty_device_slots_leave_footer_blank(self):
        model = DisplayModel(title="Session")
        frame = Renderer().render(model)
        self.assertFalse(frame[:, 124:].any())


class TestBgr565(unittest.TestCase):
    def test_primaries(self):
        self.assertEqual(bgr565(0, 0, 0), 0)
        self.assertEqual(bgr565(255, 0, 0), 0x1F)
        self.assertEqual(bgr565(0, 255, 0), 0x7E0)
        self.assertEqual(bgr565(0, 0, 255), 0xF800)
        self.assertEqual(bgr565(255, 255, 255), 0xFFFF)


class TestGoldenFrame(unittest.TestCase):
    """Exact structural golden plus a tolerant text-pixel golden.

    Geometry/fills are compared byte-for-byte with text suppressed. Glyph rasterisation is
    compared through a compressed text mask with a 0.1% full-frame pixel tolerance, avoiding
    false failures from small FreeType/OS rasteriser differences.
    """

    PINNED_PILLOW = "13.0.0"
    STRUCTURE_DIGEST = "f56cd616a901399e87297a3a3b3d58f10ecd33db29f54bf8e4a4687fc29622ce"
    TEXT_MASK_PATH = Path(__file__).with_name("sample_frame_text_mask_pillow13.b64")
    TEXT_PIXEL_TOLERANCE = 0.001

    @staticmethod
    def _digest(frame) -> str:
        return hashlib.sha256(frame.tobytes()).hexdigest()

    def _structural_frame(self):
        with mock.patch.object(render, "draw_text", lambda *a, **k: None), \
                mock.patch.object(render, "draw_text_centered", lambda *a, **k: None):
            return Renderer().render(sample_model())

    def test_structure_digest_without_text(self):
        self.assertEqual(self._digest(self._structural_frame()), self.STRUCTURE_DIGEST)

    def test_text_mask_within_pinned_font_tolerance(self):
        self.assertEqual(
            PIL.__version__, self.PINNED_PILLOW,
            "Pillow is pinned in uv.lock. Run `uv sync --locked`.",
        )
        frame = Renderer().render(sample_model())
        structure = self._structural_frame()
        actual_mask = (frame != structure).astype(np.uint8).reshape(-1)
        expected_mask = np.frombuffer(
            zlib.decompress(base64.b64decode(self.TEXT_MASK_PATH.read_text().strip())),
            dtype=np.uint8,
        )
        self.assertEqual(actual_mask.size, expected_mask.size)
        differing_pixels = int(np.count_nonzero(actual_mask != expected_mask))
        tolerance = int(actual_mask.size * self.TEXT_PIXEL_TOLERANCE)
        self.assertLessEqual(
            differing_pixels,
            tolerance,
            f"text mask differs by {differing_pixels} pixels; tolerance is {tolerance}",
        )


if __name__ == "__main__":
    unittest.main()
