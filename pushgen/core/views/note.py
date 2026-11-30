from __future__ import annotations

from ...config import (
    ARP_DEFAULT_DIRECTION,
    ARP_DEFAULT_OCTAVES,
    ARP_DEFAULT_RATE,
    ARP_DIRECTIONS,
    ARP_OCTAVES,
    EUCLID_MAX_STEPS,
    PAD_NOTE_BASE,
    PAD_NOTE_ROW_INTERVAL,
    RATE_DIVISIONS,
    TURING_DEFAULT_LENGTH,
    TURING_DEFAULT_PROBABILITY,
    TURING_MAX_LENGTH,
    TURING_MIN_LENGTH,
    TURING_OCTAVES,
)
from ...ui.controls import SWING_ENCODER, TRACK_ENCODERS
from ..scale import scale_pitch_classes
from .base import View

RATE_KEYS = tuple(RATE_DIVISIONS)
NOTE_SEQUENCERS = ("euclid", "arp")
ENCODER_SEQUENCERS = ("euclid", "arp", "turing")
MAX_SWING = 100


def pad_note(col: int, row: int) -> int:
    return PAD_NOTE_BASE + col + PAD_NOTE_ROW_INTERVAL * row


def _note_clip(clip) -> bool:
    return clip is not None and clip.sequencer in NOTE_SEQUENCERS


def _editable(clip) -> bool:
    return _note_clip(clip) and not (
        clip.sequencer == "euclid" and clip.params.get("type") == "rhythm"
    )


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _cycle(values, current, delta: int) -> str:
    index = values.index(current) if current in values else 0
    return values[_clamp(index + delta, 0, len(values) - 1)]


def _edit_euclid(params, slot: int, delta: int) -> bool:
    if slot == 0:
        params["pulses"] = _clamp(params["pulses"] + delta, 0, params["steps"])
    elif slot == 1:
        params["steps"] = _clamp(params["steps"] + delta, 1, EUCLID_MAX_STEPS)
        params["pulses"] = min(params["pulses"], params["steps"])
    elif slot == 2:
        params["rate"] = _cycle(RATE_KEYS, params["rate"], delta)
    else:
        return False
    return True


def _edit_arp(params, slot: int, delta: int) -> bool:
    params.setdefault("direction", ARP_DEFAULT_DIRECTION)
    params.setdefault("octaves", ARP_DEFAULT_OCTAVES)
    params.setdefault("rate", ARP_DEFAULT_RATE)
    if slot == 0:
        params["direction"] = _cycle(ARP_DIRECTIONS, params["direction"], delta)
    elif slot == 1:
        params["octaves"] = _clamp(params["octaves"] + delta, ARP_OCTAVES[0], ARP_OCTAVES[-1])
    elif slot == 2:
        params["rate"] = _cycle(RATE_KEYS, params["rate"], delta)
    else:
        return False
    return True


def _edit_turing(params, slot: int, delta: int) -> bool:
    params.setdefault("probability", TURING_DEFAULT_PROBABILITY)
    params.setdefault("length", TURING_DEFAULT_LENGTH)
    params.setdefault("rate", RATE_KEYS[0])
    params.setdefault("octaves", TURING_OCTAVES[0])
    if slot == 0:
        params["probability"] = _clamp(params["probability"] + delta, 0, 100)
    elif slot == 1:
        params["length"] = _clamp(params["length"] + delta, TURING_MIN_LENGTH,
                                  TURING_MAX_LENGTH)
    elif slot == 2:
        params["rate"] = _cycle(RATE_KEYS, params["rate"], delta)
    elif slot == 3:
        params["octaves"] = _clamp(
            params["octaves"] + delta, TURING_OCTAVES[0], TURING_OCTAVES[-1]
        )
    else:
        return False
    return True


class NoteView(View):
    name = "note"

    def on_pad(self, conductor, i: int, j: int, velocity: int) -> None:
        clip = conductor.cursor_clip()
        if not _editable(clip):
            return
        note = pad_note(j, i)
        notes = list(clip.params.get("notes", []))
        if note in notes:
            notes.remove(note)
        else:
            notes.append(note)
        clip.params["notes"] = sorted(notes)
        conductor.mark_device(conductor.cursor_device)

    def on_encoder(self, conductor, name: str, delta: int) -> None:
        clip = conductor.cursor_clip()
        if clip is None or clip.sequencer not in ENCODER_SEQUENCERS:
            return
        changed = False
        if name == SWING_ENCODER:
            clip.swing = _clamp(clip.swing + delta, 0, MAX_SWING)
            changed = True
        elif name in TRACK_ENCODERS:
            slot = TRACK_ENCODERS.index(name)
            if clip.sequencer == "arp":
                changed = _edit_arp(clip.params, slot, delta)
            elif clip.sequencer == "turing":
                changed = _edit_turing(clip.params, slot, delta)
            elif _editable(clip):
                changed = _edit_euclid(clip.params, slot, delta)
        if changed:
            conductor.mark_device(conductor.cursor_device)

    def pad_color(self, conductor, i: int, j: int) -> str:
        clip = conductor.cursor_clip()
        if not _note_clip(clip):
            return "black"
        device = conductor.cursor_device_obj()
        note = pad_note(j, i)
        if note in clip.params.get("notes", []):
            return device.color
        in_scale = note % 12 in scale_pitch_classes(conductor.state.root, conductor.state.scale)
        if not in_scale:
            return "black"
        if note % 12 == conductor.state.root % 12:
            return device.color
        return "white"
