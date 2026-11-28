"""Project state: 8 tracks x N steps. Feature set TBD; this is the structural core."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..config import DEFAULT_TEMPO, NUM_STEPS, NUM_TRACKS, TRACK_COLORS


@dataclass
class Step:
    on: bool = False
    note: int = 60
    velocity: int = 100
    probability: float = 1.0


@dataclass
class Track:
    name: str
    channel: int
    color: str
    muted: bool = False
    steps: list[Step] = field(default_factory=list)


@dataclass
class ProjectState:
    tempo: int = DEFAULT_TEMPO
    tracks: list[Track] = field(default_factory=list)

    @classmethod
    def default(cls) -> ProjectState:
        tracks = []
        for i in range(NUM_TRACKS):
            steps = [Step(note=48 + i * 2 + (j % 12)) for j in range(NUM_STEPS)]
            tracks.append(
                Track(
                    name=f"Track {i + 1}",
                    channel=i,
                    color=TRACK_COLORS[i % len(TRACK_COLORS)],
                    steps=steps,
                )
            )
        state = cls(tempo=DEFAULT_TEMPO, tracks=tracks)
        for j in (0, 4, 8, 12):
            state.tracks[0].steps[j].on = True
        for j in (2, 6, 10, 14):
            state.tracks[1].steps[j].on = True
        return state
