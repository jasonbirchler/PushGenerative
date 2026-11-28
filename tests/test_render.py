import unittest

from pushgen.ui.render import DISPLAY_H, DISPLAY_W, Renderer, bgr565


def blank():
    return [[(0, 0, 0)] * 8 for _ in range(8)]


class TestFrame(unittest.TestCase):
    def test_shape_and_dtype(self):
        frame = Renderer().render(blank(), playhead=None)
        self.assertEqual(frame.shape, (DISPLAY_W, DISPLAY_H))
        self.assertEqual(frame.dtype.name, "uint16")

    def test_first_render_is_changed(self):
        r = Renderer()
        r.render(blank())
        self.assertTrue(r.changed)

    def test_unchanged_scene_is_not_changed(self):
        r = Renderer()
        r.render(blank())
        r.render(blank())
        self.assertFalse(r.changed)

    def test_playhead_change_is_changed(self):
        r = Renderer()
        r.render(blank(), playhead=0)
        r.render(blank(), playhead=1)
        self.assertTrue(r.changed)


class TestBgr565(unittest.TestCase):
    def test_primaries(self):
        self.assertEqual(bgr565(0, 0, 0), 0)
        self.assertEqual(bgr565(255, 0, 0), 0x1F)
        self.assertEqual(bgr565(0, 255, 0), 0x7E0)
        self.assertEqual(bgr565(0, 0, 255), 0xF800)
        self.assertEqual(bgr565(255, 255, 255), 0xFFFF)

    def test_pixel_written_into_frame(self):
        colors = blank()
        colors[0][0] = (255, 0, 0)
        frame = Renderer().render(colors, playhead=None)
        self.assertEqual(int(frame[0, 0]), bgr565(255, 0, 0))


if __name__ == "__main__":
    unittest.main()
