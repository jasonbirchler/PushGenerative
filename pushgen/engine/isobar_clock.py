"""isobar named-track clock: device lanes as tracks with quantized launch and stop.

Each lane is one named isobar Track. Relaunch and stop are quantized updates to that
track, so the outgoing pattern keeps sounding until the boundary and no timeline
stop/clear/restart is needed. Removal is immediate.
"""

from __future__ import annotations

import isobar as iso

from ..config import DEFAULT_VELOCITY, STEP_BEATS


class IsobarClock:
    def __init__(self, tempo: float, output) -> None:
        self.timeline = iso.Timeline(tempo, output_device=output)

    def tick(self) -> None:
        self.timeline.tick()

    @property
    def beat(self) -> float:
        return self.timeline.current_time

    @property
    def running(self) -> bool:
        return bool(self.timeline.is_running)

    def start(self) -> None:
        if not self.running:
            self.timeline.start()

    def stop(self) -> None:
        if self.running:
            self.timeline.stop()

    def set_tempo(self, bpm: float) -> None:
        self.timeline.set_tempo(bpm)

    def set_output(self, output) -> None:
        self.timeline.set_output_device(output)

    def keys(self) -> set[str]:
        return {t.name for t in self.timeline.tracks if t.name is not None}

    def launch(self, key: str, notes, channel: int = 0, quantize: float = 0.0,
               step_beats: float = STEP_BEATS, velocity: int = DEFAULT_VELOCITY):
        return self.timeline.schedule(
            {
                "note": iso.PLoop(iso.PSequence(list(notes))),
                "duration": step_beats,
                "channel": channel,
                "amplitude": velocity,
            },
            name=key,
            replace=True,
            quantize=quantize,
        )

    def stop_lane(self, key: str, quantize: float = 0.0) -> None:
        track = self._track(key)
        if track is None:
            return
        track.update({"note": iso.PSequence([None])}, quantize=quantize)

    def remove(self, key: str) -> None:
        track = self._track(key)
        if track is not None:
            self.timeline.unschedule(track)

    def _track(self, key: str):
        for track in self.timeline.tracks:
            if track.name == key:
                return track
        return None
