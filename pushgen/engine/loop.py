"""Loop length for the playhead.

A clip's pattern spans `len(lane.notes) * lane.division` sixteenth-note steps (rate
division scales the span). The engine should let the tick counter reach the longest
active span instead of wrapping at a fixed `NUM_STEPS`, otherwise patterns longer
than the grid are truncated and the playhead misreports position.
"""

from __future__ import annotations

from ..config import NUM_STEPS
from ..sequencers import get_sequencer


def active_loop_steps(state) -> int:
    """Longest active lane span in sixteenth-note steps, at least ``NUM_STEPS``."""
    loop = NUM_STEPS
    if state is None:
        return loop
    for device in state.devices:
        clip = state.active_clip(device)
        if device.muted or clip is None:
            continue
        try:
            sequencer = get_sequencer(clip.sequencer)
            for lane in sequencer.lanes(clip, device, state):
                if lane.notes:
                    loop = max(loop, len(lane.notes) * lane.division)
        except Exception:
            continue
    return max(1, loop)
