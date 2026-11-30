from __future__ import annotations

from ...config import EUCLID_MAX_STEPS, PAD_NOTE_BASE, PAD_NOTE_ROW_INTERVAL, RATE_DIVISIONS
from ...ui.controls import SWING_ENCODER, TRACK_ENCODERS
from ..parameters import MAX_SWING, clamp, edit_param
from ..scale import scale_pitch_classes
from .base import View

NOTE_SEQUENCERS = ("euclid", "arp")
RATE_KEYS = tuple(RATE_DIVISIONS)
MAX_SWING = 100


def pad_note(col: int, row: int) -> int:
    return PAD_NOTE_BASE + col + PAD_NOTE_ROW_INTERVAL * row


def _editable(clip) -> bool:
    return clip is not None and clip.sequencer == "euclid" and clip.params.get("type") != "rhythm"


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


class NoteView(View):
    name = "note"

    def on_pad(self, conductor, i: int, j: int, velocity: int) -> None:
        clip = conductor.cursor_clip()
        if not _editable(clip):
            return
        note = pad_note(i, j)
        notes = list(clip.params.get("notes", []))
        if note in notes:
            notes.remove(note)
        else:
            notes.append(note)
        clip.params["notes"] = sorted(notes)
        conductor.mark_device(conductor.cursor_device)

    def on_encoder(self, conductor, name: str, delta: int) -> None:
        clip = conductor.cursor_clip()
        if clip is None or clip.sequencer != "euclid":
            return
        if name == SWING_ENCODER:
            clip.swing = _clamp(clip.swing + delta, 0, MAX_SWING)
        elif name in TRACK_ENCODERS and _editable(clip):
            slot = TRACK_ENCODERS.index(name)
            params = clip.params
            if slot == 0:
                params["pulses"] = _clamp(params["pulses"] + delta, 0, params["steps"])
            elif slot == 1:
                params["steps"] = _clamp(params["steps"] + delta, 1, EUCLID_MAX_STEPS)
                params["pulses"] = min(params["pulses"], params["steps"])
            elif slot == 2:
                index = RATE_KEYS.index(params["rate"]) + delta
                params["rate"] = RATE_KEYS[_clamp(index, 0, len(RATE_KEYS) - 1)]
            else:
                return
        else:
            return
        conductor.mark_device(conductor.cursor_device)

    def pad_color(self, conductor, i: int, j: int) -> str:
        clip = conductor.cursor_clip()
        if clip is None or clip.sequencer != "euclid":
            return "black"
        device = conductor.cursor_device_obj()
        note = pad_note(i, j)
        if note in clip.params.get("notes", []):
            return device.color
        in_scale = note % 12 in scale_pitch_classes(conductor.state.root, conductor.state.scale)
        if not in_scale:
            return "black"
        if note % 12 == conductor.state.root % 12:
            return device.color
        return "white"
