"""MIDI output: up to 8 host USB ports, hot-plug, with a fan-out OutputDevice.

The fan-out device is duck-typed to isobar's OutputDevice contract
(note_on/note_off/control/program_change/all_notes_off/start/stop/tick,
added_latency_seconds) so it can be handed straight to an isobar Timeline,
while depending only on mido + python-rtmidi.

Routing model (v0): every event is broadcast to all present, enabled slots and
devices are differentiated by MIDI channel. Per-device routing tables are
deferred with the (TBD) feature set.
"""

from __future__ import annotations

import logging

import mido

from ..config import DEVICE_COUNT

try:
    from isobar.io.output import OutputDevice as _IsoOutputDevice
except Exception:  # isobar optional for the fallback engine / tests
    class _IsoOutputDevice:  # minimal stand-in
        def __init__(self) -> None:
            self.added_latency_seconds = 0.0


log = logging.getLogger(__name__)


class DeviceSlot:
    """One logical output slot bound to a host MIDI port (or absent)."""

    def __init__(self, index: int, name: str | None = None) -> None:
        self.index = index
        self.name = name
        self.enabled = True
        self.channel = index % 16
        self.port = None  # mido output port when open

    @property
    def present(self) -> bool:
        return self.port is not None

    def open(self, port_name: str) -> None:
        self.close()
        self.name = port_name
        self.port = mido.open_output(port_name)

    def close(self) -> None:
        if self.port is not None:
            try:
                self.port.close()
            except Exception:
                pass
            self.port = None

    def send(self, msg: mido.Message) -> None:
        if self.port is not None and self.enabled:
            try:
                self.port.send(msg)
            except Exception as exc:  # keep the fan-out alive on a single bad port
                log.warning("MIDI send failed on slot %d: %s", self.index, exc)


class MidiOutputManager:
    """Owns up to DEVICE_COUNT slots and (re)enumerates host ports."""

    def __init__(
        self, device_names: list[str] | None = None, count: int = DEVICE_COUNT
    ) -> None:
        self.count = count
        self.preferred = list(device_names or [])
        self.slots: list[DeviceSlot] = [DeviceSlot(i) for i in range(count)]

    def refresh(self) -> list[str]:
        """Re-enumerate ports; open the first `count` matches. Returns available names."""
        available = list(mido.get_output_names())
        for slot in self.slots:
            slot.close()
        opened = 0
        for name in available:
            if opened >= self.count:
                break
            if self.preferred and not any(
                p.lower() in name.lower() for p in self.preferred
            ):
                continue
            try:
                self.slots[opened].open(name)
            except Exception as exc:
                log.warning("could not open MIDI output %r: %s", name, exc)
                continue
            opened += 1
        return available

    def all_notes_off(self) -> None:
        for slot in self.slots:
            if slot.present:
                for channel in range(16):
                    slot.send(
                        mido.Message("control_change", control=123, value=0,
                                     channel=channel)
                    )

    def close(self) -> None:
        for slot in self.slots:
            slot.close()

    def as_output_device(self) -> FanoutOutputDevice:
        return FanoutOutputDevice(self)


class FanoutOutputDevice(_IsoOutputDevice):
    """Forwards every event to all enabled, present slots."""

    def __init__(self, manager: MidiOutputManager) -> None:
        super().__init__()
        self.manager = manager
        self._active: set[tuple[int, int]] = set()

    def _targets(self):
        return [s for s in self.manager.slots if s.present and s.enabled]

    def note_on(self, note: int = 60, velocity: int = 64, channel: int = 0) -> None:
        msg = mido.Message("note_on", note=note, velocity=velocity, channel=channel)
        for slot in self._targets():
            slot.send(msg)
        self._active.add((channel, note))

    def note_off(self, note: int = 60, channel: int = 0) -> None:
        msg = mido.Message("note_off", note=note, velocity=0, channel=channel)
        for slot in self._targets():
            slot.send(msg)
        self._active.discard((channel, note))

    def control(self, control: int = 0, value: int = 0, channel: int = 0) -> None:
        msg = mido.Message(
            "control_change", control=control, value=value, channel=channel
        )
        for slot in self._targets():
            slot.send(msg)

    def program_change(self, program: int = 0, channel: int = 0) -> None:
        msg = mido.Message("program_change", program=program, channel=channel)
        for slot in self._targets():
            slot.send(msg)

    def all_notes_off(self) -> None:
        for channel, note in list(self._active):
            self.note_off(note=note, channel=channel)
        self._active.clear()
        for slot in self._targets():
            for channel in range(16):
                slot.send(
                    mido.Message("control_change", control=123, value=0,
                                 channel=channel)
                )


class DummyOutputDevice(_IsoOutputDevice):
    """Records events for tests / dry-run. No hardware required."""

    def __init__(self) -> None:
        super().__init__()
        self.events: list[tuple] = []

    def note_on(self, note: int = 60, velocity: int = 64, channel: int = 0) -> None:
        self.events.append(("note_on", note, velocity, channel))

    def note_off(self, note: int = 60, channel: int = 0) -> None:
        self.events.append(("note_off", note, 0, channel))

    def control(self, control: int = 0, value: int = 0, channel: int = 0) -> None:
        self.events.append(("control", control, value, channel))

    def program_change(self, program: int = 0, channel: int = 0) -> None:
        self.events.append(("program_change", program, channel))

    def all_notes_off(self) -> None:
        self.events.append(("all_notes_off",))

    def clear(self) -> None:
        self.events.clear()
