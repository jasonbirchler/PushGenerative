from __future__ import annotations

from ...config import PAD_NOTE_BASE, PAD_NOTE_ROW_INTERVAL
from ...ui.controls import SWING_ENCODER, TRACK_ENCODERS
from ..parameters import MAX_SWING, clamp, edit_param
from ..scale import scale_pitch_classes
from .base import View

NOTE_SEQUENCERS = ("euclid", "arp")


def pad_note(col: int, row: int) -> int:
    return PAD_NOTE_BASE + col + PAD_NOTE_ROW_INTERVAL * row


def _note_clip(clip) -> bool:
    return clip is not None and clip.sequencer in NOTE_SEQUENCERS


def _editable(clip) -> bool:
    return _note_clip(clip) and not (
        clip.sequencer == "euclid" and clip.params.get("type") == "rhythm"
    )


class NoteView(View):
    name = "note"

    def on_pad(self, conductor, i: int, j: int, velocity: int) -> None:
        clip = conductor.cursor_clip()
        if not _editable(clip):
            return
        # (i, j) is (row, column) on the Push; pad_note takes (column, row).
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
        if clip is None:
            return
        changed = False
        if name == SWING_ENCODER:
            clip.swing = clamp(clip.swing + delta, 0, MAX_SWING)
            changed = True
        elif name in TRACK_ENCODERS:
            changed = edit_param(
                clip, TRACK_ENCODERS.index(name), delta, page=conductor.param_page
            )
        if changed:
            conductor.mark_device(conductor.cursor_device)

    def pad_color(self, conductor, i: int, j: int) -> str:
        clip = conductor.cursor_clip()
        if not _note_clip(clip):
            return "black"
        device = conductor.cursor_device_obj()
        # (i, j) is (row, column) on the Push; pad_note takes (column, row).
        note = pad_note(j, i)
        if note in clip.params.get("notes", []):
            return device.color
        in_scale = note % 12 in scale_pitch_classes(conductor.state.root, conductor.state.scale)
        if not in_scale:
            return "black"
        if note % 12 == conductor.state.root % 12:
            return device.color
        return "white"
