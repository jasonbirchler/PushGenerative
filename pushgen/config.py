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

# Sequencer areas (PRD-derived values only; lanes add their own blocks)
EUCLID_PULSES = tuple(range(1, 10))
RATE_LABELS = ("1/16", "1/8", "1/4", "1/2", "1", "2", "4", "8")
ARP_DIRECTIONS = ("up", "down", "updown")
ARP_OCTAVES = (1, 2, 3, 4)

# Euclid default clip note seeding
EUCLID_BASE_NOTE = 48
EUCLID_NOTE_SPREAD = 2

# Local push2-python checkout. Override with PUSHGEN_PUSH2_PATH on other hosts.
LOCAL_PUSH2_PATH = os.environ.get(
    "PUSHGEN_PUSH2_PATH", "/Users/jason/workspace/push2-python"
)
