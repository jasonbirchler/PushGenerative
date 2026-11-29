"""M1 prototype: named isobar tracks as device clips with quantized launch and stop.

Each device is one named isobar Track. Relaunch and stop are quantized updates to that
track, so the outgoing pattern keeps sounding until the boundary and no timeline
stop/clear/restart is needed. The clock is driven externally via tick() in tests.
"""

from __future__ import annotations

import isobar as iso

from ..config import STEP_BEATS


class IsobarClock:
    def __init__(self, tempo: float, output) -> None:
        self.timeline = iso.Timeline(tempo, output_device=output)

    def tick(self) -> None:
        self.timeline.tick()

    @property
    def beat(self) -> float:
        return self.timeline.current_time

    def launch(self, key: str, notes, channel: int = 0, quantize: float = 0.0,
               step_beats: float = STEP_BEATS):
        return self.timeline.schedule(
            {
                "note": iso.PLoop(iso.PSequence(notes)),
                "duration": step_beats,
                "channel": channel,
            },
            name=key,
            replace=True,
            quantize=quantize,
        )

    def stop(self, key: str, quantize: float = 0.0) -> None:
        track = self._track(key)
        if track is None:
            return
        track.update({"note": iso.PSequence([None])}, quantize=quantize)

    def _track(self, key: str):
        for track in self.timeline.tracks:
            if track.name == key:
                return track
        return None
