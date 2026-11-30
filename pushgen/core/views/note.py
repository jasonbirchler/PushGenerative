from __future__ import annotations

from ...config import PAD_NOTE_BASE, PAD_NOTE_ROW_INTERVAL
from ..parameters import edit_encoder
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
        note = pad_note(j, i)
        notes = list(clip.params.get("notes", []))
        if note in notes:
            notes.remove(note)
        else:
            notes.append(note)
        clip.params["notes"] = sorted(notes)
        conductor.mark_device(conductor.cursor_device)

    def on_encoder(self, conductor, name: str, delta: int) -> bool:
        """Edit the cursor clip through the shared parameter map (see core.parameters)."""
        changed = edit_encoder(conductor.cursor_clip(), name, delta, conductor.page)
        if changed:
            conductor.mark_device(conductor.cursor_device)
        return changed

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
