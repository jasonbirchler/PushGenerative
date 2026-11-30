"""Ordered clip parameters: the single source for the header display and encoder editing.

`params_for(clip)` is the ordered list of parameters shown in the clip header. Track
encoder N edits the N-th *track-mapped* parameter on the displayed page; the dedicated
Swing encoder edits swing. Because swing is always the last entry it never shifts track
encoder alignment with the header cells. `edit_encoder` applies one encoder turn and
reports whether a stored value actually changed, so clamped no-op turns cost nothing
downstream (no dirty marks, no relaunch, no CC).

Defaults live in config and are read here only, so the display and the editor cannot
disagree about what a missing key means.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..config import (
    ARP_DEFAULT_DIRECTION,
    ARP_DEFAULT_OCTAVES,
    ARP_DEFAULT_RATE,
    ARP_DIRECTIONS,
    ARP_OCTAVES,
    EUCLID_DEFAULT_PULSES,
    EUCLID_DEFAULT_RATE,
    EUCLID_DEFAULT_STEPS,
    EUCLID_MAX_STEPS,
    MAX_SWING,
    PAGE_SIZE,
    RATE_DIVISIONS,
    TURING_DEFAULT_LENGTH,
    TURING_DEFAULT_OCTAVES,
    TURING_DEFAULT_PROBABILITY,
    TURING_DEFAULT_RATE,
    TURING_MAX_LENGTH,
    TURING_MIN_LENGTH,
    TURING_OCTAVES,
)
from ..ui.controls import SWING_ENCODER, TRACK_ENCODERS

RATE_KEYS = tuple(RATE_DIVISIONS)


@dataclass(frozen=True)
class Param:
    key: str
    label: str
    value: Callable[[object], str]
    fill: Callable[[object], int]
    edit: Callable[[object, int], None]
    track: bool = True  # False: edited only by the dedicated Swing encoder


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def cycle(values, current, delta: int) -> str:
    index = values.index(current) if current in values else 0
    return values[clamp(index + delta, 0, len(values) - 1)]


def fill(value, maximum: int) -> int:
    try:
        return max(0, min(127, int(127 * float(value) / maximum)))
    except (TypeError, ValueError, ZeroDivisionError):
        return 0


def rate_fill(rate: str) -> int:
    index = list(RATE_DIVISIONS).index(rate) if rate in RATE_DIVISIONS else 0
    return fill(index + 1, len(RATE_DIVISIONS))


# --- Euclid -----------------------------------------------------------------------

def _euclid_lead(clip) -> bool:
    return clip.params.get("type") != "rhythm"


def _edit_pulses(clip, delta: int) -> None:
    if not _euclid_lead(clip):
        return
    params = clip.params
    steps = int(params.get("steps", EUCLID_DEFAULT_STEPS))
    params["pulses"] = clamp(int(params.get("pulses", EUCLID_DEFAULT_PULSES)) + delta, 0, steps)


def _edit_steps(clip, delta: int) -> None:
    if not _euclid_lead(clip):
        return
    params = clip.params
    params["steps"] = clamp(
        int(params.get("steps", EUCLID_DEFAULT_STEPS)) + delta, 1, EUCLID_MAX_STEPS
    )
    params["pulses"] = min(int(params.get("pulses", 0)), params["steps"])


def _edit_euclid_rate(clip, delta: int) -> None:
    if not _euclid_lead(clip):
        return
    clip.params["rate"] = cycle(RATE_KEYS, str(clip.params.get("rate", EUCLID_DEFAULT_RATE)), delta)


# --- Arp --------------------------------------------------------------------------

def _arp_direction(clip) -> str:
    direction = clip.params.get("direction", ARP_DEFAULT_DIRECTION)
    return direction if direction in ARP_DIRECTIONS else ARP_DEFAULT_DIRECTION


def _arp_octaves(clip) -> int:
    return int(clip.params.get("octaves", ARP_DEFAULT_OCTAVES))


def _edit_direction(clip, delta: int) -> None:
    clip.params["direction"] = cycle(ARP_DIRECTIONS, _arp_direction(clip), delta)


def _edit_octaves(clip, delta: int) -> None:
    clip.params["octaves"] = clamp(_arp_octaves(clip) + delta, ARP_OCTAVES[0], ARP_OCTAVES[-1])


def _edit_arp_rate(clip, delta: int) -> None:
    clip.params["rate"] = cycle(RATE_KEYS, str(clip.params.get("rate", ARP_DEFAULT_RATE)), delta)


# --- Turing -----------------------------------------------------------------------

def _turing_probability(clip) -> int:
    return int(clip.params.get("probability", TURING_DEFAULT_PROBABILITY))


def _turing_length(clip) -> int:
    return int(clip.params.get("length", TURING_DEFAULT_LENGTH))


def _turing_octaves(clip) -> int:
    return int(clip.params.get("octaves", TURING_DEFAULT_OCTAVES))


def _edit_probability(clip, delta: int) -> None:
    clip.params["probability"] = clamp(_turing_probability(clip) + delta, 0, 100)


def _edit_turing_length(clip, delta: int) -> None:
    clip.params["length"] = clamp(
        _turing_length(clip) + delta, TURING_MIN_LENGTH, TURING_MAX_LENGTH
    )


def _edit_turing_octaves(clip, delta: int) -> None:
    clip.params["octaves"] = clamp(
        _turing_octaves(clip) + delta, TURING_OCTAVES[0], TURING_OCTAVES[-1]
    )


def _edit_turing_rate(clip, delta: int) -> None:
    clip.params["rate"] = cycle(
        RATE_KEYS, str(clip.params.get("rate", TURING_DEFAULT_RATE)), delta
    )


def _edit_swing(clip, delta: int) -> None:
    clip.swing = clamp(clip.swing + delta, 0, MAX_SWING)


# --- Parameter lists --------------------------------------------------------------

def _swing_param() -> Param:
    return Param(
        "swing", "Swing",
        lambda c: str(c.swing),
        lambda c: fill(c.swing, MAX_SWING),
        _edit_swing,
        track=False,
    )


def _euclid_params(clip) -> tuple[Param, ...]:
    return (
        Param(
            "pulses", "Pulse",
            lambda c: str(c.params.get("pulses", "")),
            lambda c: fill(c.params.get("pulses", 0), 9),
            _edit_pulses,
        ),
        Param(
            "steps", "Steps",
            lambda c: str(c.params.get("steps", "")),
            lambda c: fill(c.params.get("steps", 0), 16),
            _edit_steps,
        ),
        Param(
            "rate", "Rate",
            lambda c: str(c.params.get("rate", "")),
            lambda c: rate_fill(str(c.params.get("rate", ""))),
            _edit_euclid_rate,
        ),
        _swing_param(),
    )


def _arp_params(clip) -> tuple[Param, ...]:
    return (
        Param(
            "direction", "Dir",
            lambda c: _arp_direction(c).title(),
            lambda c: fill(ARP_DIRECTIONS.index(_arp_direction(c)) + 1, len(ARP_DIRECTIONS)),
            _edit_direction,
        ),
        Param(
            "octaves", "Oct",
            lambda c: str(_arp_octaves(c)),
            lambda c: fill(_arp_octaves(c), ARP_OCTAVES[-1]),
            _edit_octaves,
        ),
        Param(
            "rate", "Rate",
            lambda c: str(c.params.get("rate", ARP_DEFAULT_RATE)),
            lambda c: rate_fill(str(c.params.get("rate", ARP_DEFAULT_RATE))),
            _edit_arp_rate,
        ),
        _swing_param(),
    )


def _turing_params(clip) -> tuple[Param, ...]:
    return (
        Param(
            "probability", "Prob",
            lambda c: str(_turing_probability(c)),
            lambda c: fill(_turing_probability(c), 100),
            _edit_probability,
        ),
        Param(
            "length", "Len",
            lambda c: str(_turing_length(c)),
            lambda c: fill(_turing_length(c), TURING_MAX_LENGTH),
            _edit_turing_length,
        ),
        Param(
            "rate", "Rate",
            lambda c: str(c.params.get("rate", TURING_DEFAULT_RATE)),
            lambda c: rate_fill(str(c.params.get("rate", TURING_DEFAULT_RATE))),
            _edit_turing_rate,
        ),
        Param(
            "octaves", "Oct",
            lambda c: str(_turing_octaves(c)),
            lambda c: fill(_turing_octaves(c), TURING_OCTAVES[-1]),
            _edit_turing_octaves,
        ),
        _swing_param(),
    )


def params_for(clip) -> tuple[Param, ...]:
    """Ordered parameters for the clip, as displayed. Empty for non-editable sequencers."""
    if clip is None:
        return ()
    if clip.sequencer == "arp":
        return _arp_params(clip)
    if clip.sequencer == "turing":
        return _turing_params(clip)
    if clip.sequencer == "euclid":
        return _euclid_params(clip)
    return ()


def _track_params_on_page(params: tuple[Param, ...], page: int) -> list[Param]:
    """Track-mapped parameters shown on ``page``, in encoder order."""
    shown = params[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    return [param for param in shown if param.track]


def edit_encoder(clip, control: str, delta: int, page: int = 0) -> bool:
    """Apply one encoder turn to ``clip``. Returns True only if a stored value changed."""
    params = params_for(clip)
    if not params or delta == 0:
        return False
    target: Param | None = None
    if control == SWING_ENCODER:
        target = next((p for p in params if not p.track), None)
    elif control in TRACK_ENCODERS:
        slot = TRACK_ENCODERS.index(control)
        track = _track_params_on_page(params, page)
        target = track[slot] if slot < len(track) else None
    if target is None:
        return False
    before = (dict(clip.params), clip.swing)
    target.edit(clip, delta)
    return (dict(clip.params), clip.swing) != before
