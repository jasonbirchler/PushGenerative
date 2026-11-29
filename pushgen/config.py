"""Static configuration. Every tunable constant lives here, grouped by area."""

import os

# Grid and project shape
NUM_DEVICES = 8
GRID = 8
NUM_STEPS = GRID
VISIBLE_STEPS = GRID
STEP_BEATS = 0.25
DEVICE_COUNT = NUM_DEVICES

# Transport and timing
DEFAULT_TEMPO = 120
MIN_TEMPO = 40
MAX_TEMPO = 240
DISPLAY_FPS = 30
HOTPLUG_INTERVAL_SECONDS = 2.0
GATE_SECONDS = 0.12

# Tempo and transport (M11). Encoder step is 1 BPM, or 0.1 BPM while Shift is held.
TEMPO_STEP = 1.0
TEMPO_STEP_FINE = 0.1
# Tap tempo averages the last N taps; a gap longer than the timeout restarts.
TAP_MAX_TAPS = 4
TAP_TIMEOUT_SECONDS = 2.0

# Push 2 button LED states (PRD button color table).
BUTTON_OFF = "black"
BUTTON_AVAILABLE = "light_gray"
BUTTON_ACTIVE = "white"  # active state for B&W buttons
# Device palette name -> push2-python RGB color name (push lacks cyan/magenta).
PUSH_BUTTON_COLORS = {
    "black": "black",
    "white": "white",
    "red": "red",
    "green": "green",
    "blue": "blue",
    "yellow": "yellow",
    "orange": "orange",
    "cyan": "turquoise",
    "magenta": "pink",
}

# Project defaults
DEFAULT_ROOT = 0
DEFAULT_SCALE = "major"
SCALES = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
}

# Palette and device colors
PALETTE = {
    "black": (0, 0, 0),
    "dim": (40, 40, 40),
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
    "cyan": (0, 255, 255),
    "magenta": (255, 0, 255),
    "orange": (255, 128, 0),
}

DEVICE_COLORS = [
    "red", "green", "blue", "yellow",
    "cyan", "magenta", "orange", "white",
]

# Display layout colors (PRD display section)
DISPLAY_BACKGROUND = (0, 0, 0)
DISPLAY_TEXT = (235, 235, 235)
DISPLAY_TEXT_DIM = (150, 150, 150)
DISPLAY_GRID = (38, 38, 38)

# Sequencer areas (PRD-derived values only; lanes add their own blocks)
EUCLID_PULSES = tuple(range(1, 10))
RATE_DIVISIONS = {
    "1/16": 1,
    "1/8": 2,
    "1/4": 4,
    "1/2": 8,
    "1": 16,
    "2": 32,
    "4": 64,
    "8": 128,
}
ARP_DIRECTIONS = ("up", "down", "updown")
ARP_OCTAVES = (1, 2, 3, 4)
ARP_DEFAULT_DIRECTION = "up"
ARP_DEFAULT_OCTAVES = 1
ARP_DEFAULT_RATE = "1/16"
ARP_DEFAULT_NOTES = (60, 64, 67)

EUCLID_DEFAULT_STEPS = 8
EUCLID_DEFAULT_PULSES = 4
EUCLID_DEFAULT_RATE = "1/16"
EUCLID_DEFAULT_NOTES = (60, 62, 64, 65)
EUCLID_MAX_STEPS = 16
DEFAULT_VELOCITY = 100

# L-System sequencer (M8). Presets are the default flora garden subset, with the
# axiom, rules, angle (degrees), and maximum generation count from flora's
# lib/gardens/garden_catalog_default.lua. Characters: F=note, G=rest, [ ]=save/restore
# note, + - = raise/lower by the preset angle, !=random angle; all others are ignored.
LSYSTEM_PRESETS = {
    "daisy": {
        "axiom": "F++F++F++F++F++F",
        "rules": (("F", "F++F++F|F-F++F"),),
        "angle": 36,
        "max_generations": 2,
    },
    "bush": {
        "axiom": "F",
        "rules": (("F", "FF+[+F-F-F]-[-F+F+F]"),),
        "angle": 25,
        "max_generations": 2,
    },
    "sierpinski": {
        "axiom": "F--F--F",
        "rules": (("F", "F--F--F--G"), ("G", "GG")),
        "angle": 60,
        "max_generations": 2,
    },
    "levy": {
        "axiom": "F",
        "rules": (("F", "-F++F-"),),
        "angle": 45,
        "max_generations": 4,
    },
    "hilbert": {
        "axiom": "X",
        "rules": (("X", "+YF-XFX-FY+"), ("Y", "-XF+YFY+FX-")),
        "angle": 90,
        "max_generations": 3,
    },
    "abop": {
        "axiom": "F",
        "rules": (("F", "G[+F]G[-F]+F"), ("G", "GG")),
        "angle": 20,
        "max_generations": 3,
    },
    "staghorn": {
        "axiom": "F[!A][!A]",
        "rules": (("A", "[TF!A[+AF[FB][FB]]]"), ("B", "[!FB][!FB]")),
        "angle": 30,
        "max_generations": 2,
    },
    "minimal": {
        "axiom": "F",
        "rules": (("F", "F+F"),),
        "angle": 0,
        "max_generations": 10,
    },
}
LSYSTEM_DEFAULT_PRESET = "daisy"
LSYSTEM_DEFAULT_GENERATION = 2
LSYSTEM_DEFAULT_NOTE_SCALAR = 3
LSYSTEM_DEFAULT_RATE = "1/16"
LSYSTEM_DEFAULT_SEED = 0
LSYSTEM_STEPS = 64
LSYSTEM_SCALE_LENGTH = 24
LSYSTEM_BASE_OCTAVE = 3
LSYSTEM_MAX_SENTENCE_LENGTH = 300
LSYSTEM_RANDOM_ANGLE_MAX = 90
LSYSTEM_NOTE_SCALAR_RANGE = (0, 20)
# Vector sequencer (M7). Port of VictorVector: a 5x5 cell grid sits at Push pads
# (col, row) 2..6, matching the reference's 1-based grid offset of 3 on an 8x8 grid.
# Playback advances one 16th per tick and is captured into a fixed-length lane.
VECTOR_GRID = 5
VECTOR_OFFSET = 2
VECTOR_STEPS = 64
VECTOR_NOTE_BASE = 36
VECTOR_MAX_TIME = 16
VECTOR_EVENTS = ("none", "reset", "random step")
VECTOR_DEFAULT_RATE = "1/16"
VECTOR_DEFAULT_SEED = 0
VECTOR_RESET_X = 0
VECTOR_RESET_Y = 0

# Session launching. Quantize buttons are Push 2 button names (push2_python constants).
QUANTIZE_BEATS = {
    "1/32t": 1 / 12,
    "1/32": 1 / 8,
    "1/16t": 1 / 6,
    "1/16": 1 / 4,
    "1/8t": 1 / 3,
    "1/8": 1 / 2,
    "1/4t": 2 / 3,
    "1/4": 1.0,
}
DEFAULT_LAUNCH_QUANTIZE_BEATS = 1.0

# Note mode pad layout: pad (col, row) -> PAD_NOTE_BASE + col + PAD_NOTE_ROW_INTERVAL * row
PAD_NOTE_BASE = 36
PAD_NOTE_ROW_INTERVAL = 5

# Views and paging (M10). Long-press threshold for the momentary hold of
# Mix/Clip/Device; a shorter press toggles the view instead.
HOLD_SECONDS = 0.4
CC_VOLUME = 7
DEFAULT_VOLUME = 100
MIN_VOLUME = 0
MAX_VOLUME = 127
MIN_CHANNEL = 0
MAX_CHANNEL = 15
PAGE_SIZE = 8

# Device CC mappings (M12). Track encoders 3-8 carry the active device's CC parameters in
# the Device view; each value is a 7-bit control-change value. Devices without a bundled
# mapping fall back to generic CC numbers (see pushgen.midi.guide.generic_params).
CC_VALUE_MIN = 0
CC_VALUE_MAX = 127
DEVICE_CC_COUNT = 6

# Local push2-python checkout. Override with PUSHGEN_PUSH2_PATH on other hosts.
LOCAL_PUSH2_PATH = os.environ.get(
    "PUSHGEN_PUSH2_PATH", "/Users/jason/workspace/push2-python"
)
