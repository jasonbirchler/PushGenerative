import hashlib
import unittest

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
    def test_sample_model_checksum(self):
        frame = Renderer().render(sample_model())
        digest = hashlib.sha256(frame.tobytes()).hexdigest()
        self.assertEqual(
            digest,
            "ebc79d82fa6393eaa70dc12ec957bba1394d5622e7087468a3e3366677bec235",
        )


if __name__ == "__main__":
    unittest.main()
