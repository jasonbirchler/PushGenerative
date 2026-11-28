"""Static configuration. Feature set is TBD; these are the structural defaults."""

import os

NUM_TRACKS = 8
NUM_STEPS = 16
VISIBLE_STEPS = 8
GRID = 8

DEVICE_COUNT = 8
DEFAULT_TEMPO = 120
MIN_TEMPO = 40
MAX_TEMPO = 240
DISPLAY_FPS = 30
HOTPLUG_INTERVAL_SECONDS = 2.0

GATE_SECONDS = 0.12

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

TRACK_COLORS = [
    "red", "green", "blue", "yellow",
    "cyan", "magenta", "orange", "white",
]

# Local push2-python checkout. Override with PUSHGEN_PUSH2_PATH on other hosts.
LOCAL_PUSH2_PATH = os.environ.get(
    "PUSHGEN_PUSH2_PATH", "/Users/jason/workspace/push2-python"
)
