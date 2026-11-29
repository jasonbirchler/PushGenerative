"""Push 2 control names used by the views. Values match push2_python constants."""

from __future__ import annotations

SESSION_BUTTON = "Session"
NOTE_BUTTON = "Note"
PLAY_BUTTON = "Play"
STOP_BUTTON = "Stop"
RECORD_BUTTON = "Record"
MUTE_BUTTON = "Mute"
SOLO_BUTTON = "Solo"
SHIFT_BUTTON = "Shift"
TAP_TEMPO_BUTTON = "Tap Tempo"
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
