"""Run the production app with every project device playing a row-0 Euclid clip.

The default project only plays device 1, so routing for devices 2-8 is never exercised. This
harness gives each device a playing clip, then delegates to pushgen.app.main so the transport,
MIDI manager, engine, and owner loop are the production code paths. Any slot that auto-assignment
did not bind is filled with the app's own virtual port, so all eight devices are active even when
fewer than eight host ports exist. --seconds stops the run through the same KeyboardInterrupt
path as Ctrl-C; remaining arguments go to pushgen.

    uv run python acceptance/m14/all_devices_run.py --seconds 60 \
        --profile-json acceptance/m14/m14-rpi-eight.json
"""

from __future__ import annotations

import argparse
import signal
import sys

from pushgen import app
from pushgen.core.state import Clip, ProjectState, default_euclid_params
from pushgen.midi.output import MidiOutputManager, virtual_port_name

_default_state = ProjectState.default
_original_refresh = MidiOutputManager.refresh


def _all_devices_playing() -> ProjectState:
    state = _default_state()
    for index, device in enumerate(state.devices):
        if device.clip_at(0) is None:
            device.clips.append(Clip(col=index, row=0, params=default_euclid_params()))
        device.active_row = 0
    return state


def _refresh_with_virtual_slots(self):
    """Auto-assign host ports, then fill every free slot once with a production virtual port.

    Only the first scan fills slots: after a hot-unplug the slot must stay free so the same
    hardware port can return to it instead of being replaced by a virtual port.
    """
    names = _original_refresh(self)
    if getattr(self, "_m14_virtual_filled", False):
        return names
    self._m14_virtual_filled = True
    for slot in self.slots:
        if slot.name is None:
            self.assign(slot.index, virtual_port_name(slot.index), virtual=True)
    return names


def _interrupt(*_args) -> None:
    raise KeyboardInterrupt


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="all_devices_run")
    ap.add_argument("--seconds", type=float, required=True)
    args, pushgen_args = ap.parse_known_args(argv)

    ProjectState.default = staticmethod(_all_devices_playing)
    MidiOutputManager.refresh = _refresh_with_virtual_slots
    signal.signal(signal.SIGALRM, _interrupt)
    signal.setitimer(signal.ITIMER_REAL, args.seconds)
    try:
        return app.main(pushgen_args)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


if __name__ == "__main__":
    sys.exit(main())
