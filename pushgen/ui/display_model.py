"""Display contract between state/engine and the renderer.

The renderer (M4) consumes this model; it never reads ProjectState directly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..config import (
    ARP_DEFAULT_DIRECTION,
    ARP_DEFAULT_NOTES,
    ARP_DEFAULT_OCTAVES,
    ARP_DEFAULT_RATE,
    ARP_DIRECTIONS,
    ARP_OCTAVES,
    RATE_DIVISIONS,
    TURING_DEFAULT_LENGTH,
    TURING_DEFAULT_OCTAVES,
    TURING_DEFAULT_PROBABILITY,
    TURING_DEFAULT_RATE,
    TURING_MAX_LENGTH,
    TURING_OCTAVES,
)
from ..sequencers.turing import turing_sequence

_NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


@dataclass(frozen=True)
class HeaderCell:
    label: str
    value: str
    fill: int = 0
    color: str = "white"


@dataclass(frozen=True)
class FooterCell:
    name: str
    color: str
    active: bool = False
    level: int = 0


@dataclass(frozen=True)
class DisplayModel:
    title: str
    info_lines: tuple[str, ...] = ()
    header: tuple[HeaderCell, ...] = ()
    footer: tuple[FooterCell, ...] = ()
    playhead: int | None = None
    notes: tuple[int, ...] = field(default_factory=tuple)
    accent: str = "white"


def _rate_fill(rate: str) -> int:
    index = list(RATE_DIVISIONS).index(rate) if rate in RATE_DIVISIONS else 0
    return _fill(index + 1, len(RATE_DIVISIONS))


def _arp_cells(clip) -> tuple[HeaderCell, ...]:
    params = clip.params
    direction = params.get("direction", ARP_DEFAULT_DIRECTION)
    if direction not in ARP_DIRECTIONS:
        direction = ARP_DEFAULT_DIRECTION
    octaves = params.get("octaves", ARP_DEFAULT_OCTAVES)
    rate = str(params.get("rate", ARP_DEFAULT_RATE))
    notes = list(params.get("notes", ARP_DEFAULT_NOTES))
    cells = [
        HeaderCell("Dir", direction.title(), fill=_fill(ARP_DIRECTIONS.index(direction) + 1,
                                                       len(ARP_DIRECTIONS))),
        HeaderCell("Oct", str(octaves), fill=_fill(octaves, ARP_OCTAVES[-1])),
        HeaderCell("Rate", rate, fill=_rate_fill(rate)),
        HeaderCell("Swing", str(clip.swing), fill=_fill(clip.swing, 100)),
        HeaderCell("Length", f"{clip.length_bars} bar", fill=_fill(clip.length_bars, 4)),
        HeaderCell("Notes", str(len(notes)), fill=_fill(len(notes), 8)),
        HeaderCell("Seq", clip.sequencer.title()),
        HeaderCell("", ""),
    ]
    return tuple(cells[:8])


def _turing_cells(clip) -> tuple[HeaderCell, ...]:
    params = clip.params
    probability = params.get("probability", TURING_DEFAULT_PROBABILITY)
    length = params.get("length", TURING_DEFAULT_LENGTH)
    octaves = params.get("octaves", TURING_DEFAULT_OCTAVES)
    rate = str(params.get("rate", TURING_DEFAULT_RATE))
    cells = [
        HeaderCell("Prob", str(probability), fill=_fill(probability, 100)),
        HeaderCell("Len", str(length), fill=_fill(length, TURING_MAX_LENGTH)),
        HeaderCell("Rate", rate, fill=_rate_fill(rate)),
        HeaderCell("Oct", str(octaves), fill=_fill(octaves, TURING_OCTAVES[-1])),
        HeaderCell("Swing", str(clip.swing), fill=_fill(clip.swing, 100)),
        HeaderCell("Length", f"{clip.length_bars} bar", fill=_fill(clip.length_bars, 4)),
        HeaderCell("Seq", clip.sequencer.title()),
        HeaderCell("", ""),
    ]
    return tuple(cells[:8])


def _header_cells(clip) -> tuple[HeaderCell, ...]:
    if clip is None:
        return tuple(HeaderCell("", "") for _ in range(8))
    if clip.sequencer == "arp":
        return _arp_cells(clip)
    if clip.sequencer == "turing":
        return _turing_cells(clip)

    params = clip.params
    rate = str(params.get("rate", ""))
    notes = list(params.get("notes", ()))
    cells = [
        HeaderCell("Type", str(params.get("type", "")).title()),
        HeaderCell("Pulse", str(params.get("pulses", "")),
                   fill=_fill(params.get("pulses", 0), 9)),
        HeaderCell("Steps", str(params.get("steps", "")),
                   fill=_fill(params.get("steps", 0), 16)),
        HeaderCell("Rate", rate, fill=_rate_fill(rate)),
        HeaderCell("Swing", str(clip.swing), fill=_fill(clip.swing, 100)),
        HeaderCell("Length", f"{clip.length_bars} bar", fill=_fill(clip.length_bars, 4)),
        HeaderCell("Notes", str(len(notes)), fill=_fill(len(notes), 8)),
        HeaderCell("Seq", clip.sequencer.title()),
    ]
    return tuple(cells[:8])


def _fill(value, maximum: int) -> int:
    try:
        return max(0, min(127, int(127 * float(value) / maximum)))
    except (TypeError, ValueError, ZeroDivisionError):
        return 0


def build_display_model(
    state, view_name: str, playhead: int | None, device_index: int = 0
) -> DisplayModel:
    root = _NOTE_NAMES[state.root % 12]
    info = (
        f"Tempo {state.tempo}",
        f"Root {root}",
        f"Scale {state.scale.title()}",
        state.name,
    )

    device = state.device(device_index)
    clip = state.active_clip(device) if device is not None else None
    if clip is None:
        notes = ()
    elif clip.sequencer == "arp":
        notes = tuple(int(n) for n in clip.params.get("notes", ARP_DEFAULT_NOTES))
    elif clip.sequencer == "turing":
        notes = tuple(turing_sequence(clip.params, state))
    else:
        notes = tuple(int(n) for n in clip.params.get("notes", ()))

    footer = tuple(
        FooterCell(
            name=d.name,
            color=d.color,
            active=state.active_clip(d) is not None,
            level=90 if state.active_clip(d) is not None else 0,
        )
        for d in state.devices
    )
    return DisplayModel(
        title=view_name.capitalize(),
        info_lines=info,
        header=_header_cells(clip),
        footer=footer,
        playhead=playhead,
        notes=notes,
        accent=device.color if device is not None else "white",
    )
