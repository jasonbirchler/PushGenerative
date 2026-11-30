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

# push2-python's default RGB palette only knows a subset of names. Sending an
# unknown name makes get_rgb_color() silently return the default (green), so the
# app's display-only names are translated to the closest palette name for LEDs.
PUSH_COLOR_ALIASES = {
    "dim": "light_gray",
    "cyan": "turquoise",
    "magenta": "pink",
}


def to_push_color(name: str) -> str:
    """Map an app palette name to a name push2-python can resolve for LEDs."""
    return PUSH_COLOR_ALIASES.get(name, name)

# Display layout colors (PRD display section)
DISPLAY_BACKGROUND = (0, 0, 0)
DISPLAY_TEXT = (235, 235, 235)
DISPLAY_TEXT_DIM = (150, 150, 150)
DISPLAY_GRID = (38, 38, 38)

# Header value boxes shown per page (M10 paging)
PAGE_SIZE = 8
# Clip swing range (percent), edited by the dedicated Swing encoder
MAX_SWING = 100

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

# Turing machine (M6). Probability is the percent chance per step of inverting the
# feedback bit, so 0 and 100 are both deterministic (locked loops); between them the
# register evolves.
TURING_MIN_LENGTH = 2
TURING_MAX_LENGTH = 16
TURING_DEFAULT_LENGTH = 8
TURING_DEFAULT_PROBABILITY = 50
TURING_DEFAULT_RATE = "1/16"
TURING_DEFAULT_SEED = 0
TURING_DEFAULT_OCTAVES = 2
TURING_OCTAVES = (1, 2, 3, 4)
TURING_NOTE_BASE = 48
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

# MIDI limits
MIN_CHANNEL = 0
MAX_CHANNEL = 15
MIN_VOLUME = 0
MAX_VOLUME = 127
CC_VOLUME = 7
DEFAULT_VOLUME = 100

# Hold-vs-toggle (M10)
HOLD_SECONDS = 0.4

# Note mode pad layout: pad (col, row) -> PAD_NOTE_BASE + col + PAD_NOTE_ROW_INTERVAL * row
# The interval must be >= the 8 columns so all 64 pads map to distinct notes
# (36..99, matching the Push pad note numbers); 5 caused 21 pad/note collisions.
PAD_NOTE_BASE = 36
PAD_NOTE_ROW_INTERVAL = 8

# Local push2-python checkout. Override with PUSHGEN_PUSH2_PATH on other hosts.
LOCAL_PUSH2_PATH = os.environ.get(
    "PUSHGEN_PUSH2_PATH", "/Users/jason/workspace/push2-python"
)
