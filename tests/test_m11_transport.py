"""M11: tempo (0.1 with shift), tap tempo, play/stop, shift, PRD button colors."""

import unittest

from pushgen.config import MAX_TEMPO, MIN_TEMPO, TAP_TIMEOUT_SECONDS
from pushgen.core.conductor import Conductor
from pushgen.core.events import ButtonPressed, EncoderRotated
from pushgen.core.state import ProjectState
from pushgen.midi.output import DummyOutputDevice
from pushgen.transport import NullTransport
from pushgen.ui.modes import NOTE
from pushgen.ui.render import Renderer


class FakeEngine:
    def __init__(self):
        self.tempo = 120
        self.started = 0
        self.stopped = 0
        self.output = DummyOutputDevice()

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1

    def set_tempo(self, bpm):
        self.tempo = bpm

    def load(self, state):
        pass

    def apply_launch(self, index, quantize=0.0):
        pass

    def current_step(self):
        return None


class RecordingTransport(NullTransport):
    def __init__(self):
        self.buttons = {}

    def set_button_color(self, name, color):
        self.buttons[name] = color

    def set_pad_color(self, i, j, color):
        pass

    def display(self, frame):
        pass


def make_conductor(state=None):
    state = state or ProjectState.default()
    engine = FakeEngine()
    conductor = Conductor(state, engine, Renderer(), RecordingTransport())
    return conductor, engine, state


class TestTempo(unittest.TestCase):
    def test_coarse_step_is_one_bpm(self):
        conductor, engine, state = make_conductor()
        start = state.tempo
        conductor.handle(EncoderRotated("Tempo Encoder", 5))
        self.assertEqual(state.tempo, start + 5)
        self.assertEqual(engine.tempo, state.tempo)

    def test_shift_fine_step_is_exact_tenths(self):
        conductor, engine, state = make_conductor()
        conductor.handle(ButtonPressed("Shift"))
        self.assertTrue(conductor.shift)
        for _ in range(3):
            conductor.handle(EncoderRotated("Tempo Encoder", 1))
        self.assertEqual(state.tempo, 120.3)
        self.assertEqual(engine.tempo, 120.3)

    def test_tempo_clamps(self):
        conductor, _, state = make_conductor()
        conductor.handle(EncoderRotated("Tempo Encoder", 10_000))
        self.assertEqual(state.tempo, MAX_TEMPO)
        conductor.handle(EncoderRotated("Tempo Encoder", -10_000))
        self.assertEqual(state.tempo, MIN_TEMPO)

    def test_shift_toggles(self):
        conductor, _, _ = make_conductor()
        conductor.handle(ButtonPressed("Shift"))
        conductor.handle(ButtonPressed("Shift"))
        self.assertFalse(conductor.shift)


class TestTapTempo(unittest.TestCase):
    def test_averages_last_four_taps(self):
        conductor, engine, state = make_conductor()
        for at in (0.0, 0.5, 1.0, 1.5):
            conductor.handle(ButtonPressed("Tap Tempo", at=at))
        self.assertEqual(state.tempo, 120.0)
        self.assertEqual(engine.tempo, state.tempo)

    def test_average_of_uneven_taps(self):
        conductor, _, state = make_conductor()
        for at in (0.0, 0.5, 1.0, 1.6):
            conductor.handle(ButtonPressed("Tap Tempo", at=at))
        self.assertAlmostEqual(state.tempo, round(60.0 / (1.6 / 3), 1))

    def test_gap_restarts_tapping(self):
        conductor, _, state = make_conductor()
        conductor.handle(ButtonPressed("Tap Tempo", at=0.0))
        conductor.handle(ButtonPressed("Tap Tempo", at=0.25))
        self.assertEqual(state.tempo, 240.0)
        conductor.handle(ButtonPressed("Tap Tempo", at=0.25 + TAP_TIMEOUT_SECONDS + 1))
        self.assertEqual(state.tempo, 240.0)  # single tap after reset: unchanged
        conductor.handle(ButtonPressed("Tap Tempo", at=0.25 + TAP_TIMEOUT_SECONDS + 1.5))
        self.assertEqual(state.tempo, 120.0)


class TestPlayStop(unittest.TestCase):
    def test_play_toggles_and_stop_stops(self):
        conductor, engine, _ = make_conductor()
        conductor.handle(ButtonPressed("Play"))
        self.assertTrue(conductor.playing)
        self.assertEqual(engine.started, 1)
        conductor.handle(ButtonPressed("Play"))
        self.assertFalse(conductor.playing)
        self.assertEqual(engine.stopped, 1)
        conductor.handle(ButtonPressed("Play"))
        conductor.handle(ButtonPressed("Stop"))
        self.assertFalse(conductor.playing)
        self.assertEqual(engine.stopped, 2)


class TestButtonColors(unittest.TestCase):
    def test_default_table(self):
        conductor, _, _ = make_conductor()
        colors = conductor.button_colors()
        self.assertEqual(colors["Play"], "light_gray")
        self.assertEqual(colors["Stop"], "black")
        self.assertEqual(colors["Record"], "light_gray")
        self.assertEqual(colors["Mute"], "light_gray")
        self.assertEqual(colors["Solo"], "light_gray")
        self.assertEqual(colors["Shift"], "light_gray")
        self.assertEqual(colors["Note"], "white")
        self.assertEqual(colors["Session"], "light_gray")
        # Lower row follows the device color (cyan maps to the push palette name).
        self.assertEqual(colors["Lower Row 1"], "red")
        self.assertEqual(colors["Lower Row 5"], "turquoise")

    def test_transport_active_colors(self):
        conductor, _, state = make_conductor()
        conductor.playing = True
        conductor.recording = True
        conductor.solo = True
        state.devices[0].muted = True
        colors = conductor.button_colors()
        self.assertEqual(colors["Play"], "green")
        self.assertEqual(colors["Stop"], "light_gray")
        self.assertEqual(colors["Record"], "red")
        self.assertEqual(colors["Mute"], "blue")
        self.assertEqual(colors["Solo"], "yellow")

    def test_mode_highlight(self):
        conductor, _, _ = make_conductor()
        conductor.handle(ButtonPressed("Session"))
        colors = conductor.button_colors()
        self.assertEqual(colors["Session"], "white")
        self.assertEqual(colors["Note"], "light_gray")

    def test_mute_button_toggles_cursor_device(self):
        conductor, _, state = make_conductor()
        conductor.handle(ButtonPressed("Mute"))
        self.assertTrue(state.devices[0].muted)
        self.assertEqual(conductor.button_colors()["Mute"], "blue")

    def test_refresh_pushes_changed_buttons(self):
        conductor, _, _ = make_conductor()
        conductor.refresh()
        self.assertEqual(conductor.modes.current, NOTE)
        self.assertEqual(conductor.transport.buttons["Play"], "light_gray")
        conductor.handle(ButtonPressed("Play"))
        conductor.refresh()
        self.assertEqual(conductor.transport.buttons["Play"], "green")

    def test_missing_device_lower_row_is_off(self):
        state = ProjectState.default()
        state.devices = state.devices[:1]
        conductor, _, _ = make_conductor(state)
        colors = conductor.button_colors()
        self.assertEqual(colors["Lower Row 2"], "black")
        self.assertEqual(colors["Lower Row 1"], "red")


if __name__ == "__main__":
    unittest.main()
