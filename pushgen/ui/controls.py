"""Push 2 control names used by the views. Values match push2_python constants."""

from __future__ import annotations

SESSION_BUTTON = "Session"
NOTE_BUTTON = "Note"
PLAY_BUTTON = "Play"
STOP_BUTTON = "Stop"
NEW_BUTTON = "New"
ADD_DEVICE_BUTTON = "Add Device"
TEMPO_ENCODER = "Tempo Encoder"
SWING_ENCODER = "Swing Encoder"

LOWER_ROW_BUTTONS = tuple(f"Lower Row {n}" for n in range(1, 9))
TRACK_ENCODERS = tuple(f"Track{n} Encoder" for n in range(1, 9))
QUANTIZE_BUTTONS = ("1/32t", "1/32", "1/16t", "1/16", "1/8t", "1/8", "1/4t", "1/4")
