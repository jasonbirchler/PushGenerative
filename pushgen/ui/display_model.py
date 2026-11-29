"""Display contract between state/engine and the renderer.

The renderer (M4) consumes this model; it never reads ProjectState directly.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class HeaderCell:
    label: str
    value: str
    fill: int = 0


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


def build_display_model(state, view_name: str, playhead: int | None) -> DisplayModel:
    info = (
        f"Tempo {state.tempo}",
        f"Root {state.root}",
        f"Scale {state.scale}",
        state.name,
    )
    footer = tuple(
        FooterCell(name=d.name, color=d.color, active=d.clip_at(d.active_row) is not None,
                   level=0)
        for d in state.devices
    )
    return DisplayModel(
        title=view_name.capitalize(),
        info_lines=info,
        footer=footer,
        playhead=playhead,
    )
