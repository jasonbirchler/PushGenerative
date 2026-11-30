"""Push 2 control names used by the views. Values match push2_python constants."""

from __future__ import annotations

SESSION_BUTTON = "Session"
NOTE_BUTTON = "Note"
PLAY_BUTTON = "Play"
STOP_BUTTON = "Stop"
NEW_BUTTON = "New"
ADD_DEVICE_BUTTON = "Add Device"
MIX_BUTTON = "Mix"
CLIP_BUTTON = "Clip"
DEVICE_BUTTON = "Device"
SETUP_BUTTON = "Setup"
SCALE_BUTTON = "Scale"
PAGE_LEFT_BUTTON = "Page Left"
PAGE_RIGHT_BUTTON = "Page Right"
TEMPO_ENCODER = "Tempo Encoder"
SWING_ENCODER = "Swing Encoder"
MASTER_ENCODER = "Master Encoder"

# Mix/Clip/Device are momentary when held and sticky when tapped (PRD view toggles).
HOLD_VIEW_BUTTONS = (MIX_BUTTON, CLIP_BUTTON, DEVICE_BUTTON)

LOWER_ROW_BUTTONS = tuple(f"Lower Row {n}" for n in range(1, 9))
TRACK_ENCODERS = tuple(f"Track{n} Encoder" for n in range(1, 9))
QUANTIZE_BUTTONS = ("1/32t", "1/32", "1/16t", "1/16", "1/8t", "1/8", "1/4t", "1/4")

# Push button names used for LED feedback. Quantize buttons are the only other
# button group on the right side; unsupported/TBD controls are intentionally omitted.
BUTTONS = (
    "Tap Tempo", "Metronome", "Delete", "Undo", "Mute", "Solo", "Stop",
    "Convert", "Double Loop", "Quantize", "Duplicate", "New", "Fixed Length",
    "Automate", "Record", PLAY_BUTTON, *QUANTIZE_BUTTONS, SETUP_BUTTON, "User",
    ADD_DEVICE_BUTTON, "Add Track", DEVICE_BUTTON, MIX_BUTTON, "Browse", CLIP_BUTTON,
    "Master", "Up", "Down", "Left", "Right", "Repeat", "Accent", SCALE_BUTTON,
    "Layout", NOTE_BUTTON, SESSION_BUTTON, "Octave Up", "Octave Down",
    PAGE_LEFT_BUTTON, PAGE_RIGHT_BUTTON, "Shift", "Select", *LOWER_ROW_BUTTONS,
)

BW_BUTTONS = frozenset(BUTTONS[:16])
BUTTON_AVAILABLE = "light_gray"
BUTTON_ACTIVE = "white"
COLOR_BUTTON_ACTIVE = {
    PLAY_BUTTON: "green",
    "Record": "red",
    "Mute": "blue",
    "Solo": "yellow",
}
