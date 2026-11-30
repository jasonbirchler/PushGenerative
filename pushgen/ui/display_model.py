"""Display contract between state/engine and the renderer.

The renderer (M4) consumes this model; it never reads ProjectState directly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..config import (
    ARP_DEFAULT_NOTES,
    PAGE_SIZE,
)
from ..core.parameters import params_for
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


def _header_cells(clip, page: int = 0) -> tuple[HeaderCell, ...]:
    if clip is None:
        return tuple(HeaderCell("", "") for _ in range(PAGE_SIZE))
    start = page * PAGE_SIZE
    cells = [
        HeaderCell(param.label, param.value(clip), fill=param.fill(clip))
        for param in params_for(clip)[start:start + PAGE_SIZE]
    ]
    cells.extend(HeaderCell("", "") for _ in range(PAGE_SIZE))
    return tuple(cells[:PAGE_SIZE])


def _info_lines(state, clip, notes) -> tuple[str, ...]:
    root = _NOTE_NAMES[state.root % 12]
    lines = [
        f"Tempo {state.tempo} · {state.name}",
        f"Root {root} · {state.scale.title()}",
    ]
    if clip is None:
        return tuple(lines)
    heading = clip.sequencer.title()
    if clip.sequencer == "euclid":
        heading += f" · {str(clip.params.get('type', '')).title()}"
    lines.append(heading)
    detail = f"{clip.length_bars} bar"
    if clip.sequencer != "turing":
        detail += f" · {len(notes)} notes"
    lines.append(detail)
    return tuple(lines)


def build_display_model(
    state,
    view_name: str,
    playhead: int | None,
    device_index: int = 0,
    page: int = 0,
    row: int | None = None,
    info_lines: tuple[str, ...] | None = None,
    title: str | None = None,
    header: tuple[HeaderCell, ...] | None = None,
) -> DisplayModel:
    """Build the display model.

    ``row`` selects the clip shown in the header/notes. When given (Note mode) it is
    the cursor row, so the header matches the clip the encoders edit even when that
    clip is not the one currently playing. When omitted (Session mode) the device's
    active (playing) clip is shown.

    Overlay views may supply ``header``/``title``/``info_lines`` to replace the
    clip-derived defaults (M10 Mixer/Clip/Device/Setup/Scale/Add Device).
    """
    device = state.device(device_index)
    if device is None:
        clip = None
    elif row is not None:
        clip = device.clip_at(row)
    else:
        clip = state.active_clip(device)

    if clip is None:
        notes = ()
    elif clip.sequencer == "arp":
        notes = tuple(int(n) for n in clip.params.get("notes", ARP_DEFAULT_NOTES))
    elif clip.sequencer == "turing":
        notes = tuple(turing_sequence(clip.params, state))
    else:
        notes = tuple(int(n) for n in clip.params.get("notes", ()))

    if header is None:
        cells = _header_cells(clip, page)
    else:
        cells = tuple(header)[:PAGE_SIZE]
        cells = cells + tuple(HeaderCell("", "") for _ in range(PAGE_SIZE - len(cells)))

    footer = []
    for d in state.devices:
        playing = state.active_clip(d) is not None
        footer.append(FooterCell(name=d.name, color=d.color, active=playing,
                                 level=90 if playing else 0))
    footer = tuple(footer)
    return DisplayModel(
        title=title or view_name.capitalize(),
        info_lines=info_lines if info_lines is not None else _info_lines(state, clip, notes),
        header=cells,
        footer=footer,
        playhead=playhead,
        notes=notes,
        accent=device.color if device is not None else "white",
    )
