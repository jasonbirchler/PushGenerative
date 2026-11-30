"""MIDI output: up to 8 host USB ports with per-device routing.

A project ``Device`` targets one :class:`DeviceSlot` by slot index. Each slot owns one
mido output port. Hardware ports are matched by name, so unplug/replug resumes the same
assignment; a slot may instead expose a *virtual* port (macOS CoreMIDI / Linux ALSA) that
external software such as a DAW can select.

The aggregate :class:`FanoutOutputDevice` is duck-typed to isobar's OutputDevice contract
and is handed to a Timeline. The engine obtains a :class:`SlotOutputDevice` per device via
``router.for_device(slot)`` so notes only reach that device's port; direct calls on the
aggregate still broadcast (legacy tools/tests) and ``all_notes_off`` clears every slot.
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

_VIRTUAL_PREFIX = "PushGen"


def virtual_port_name(slot_index: int) -> str:
    return f"{_VIRTUAL_PREFIX} {slot_index + 1}"


class DeviceSlot:
    """One logical output slot bound to a host MIDI port (or absent)."""

    def __init__(self, index: int, name: str | None = None) -> None:
        self.index = index
        self.name = name
        self.virtual = False
        self.explicit = False
        self.enabled = True
        self.channel = index % 16
        self.port = None  # mido output port when open
        self.error: str | None = None

    @property
    def present(self) -> bool:
        return self.port is not None

    @property
    def assigned(self) -> bool:
        return self.name is not None

    def assign(self, name: str | None, virtual: bool = False) -> None:
        self.close()
        self.name = name
        self.virtual = virtual
        self.error = None

    def open(self, port_name: str | None = None, virtual: bool | None = None) -> bool:
        """Open the assigned (or given) port name. Returns True when open."""
        name = self.name if port_name is None else port_name
        if name is None:
            return False
        if virtual is None:
            virtual = self.virtual
        self.close()
        try:
            if virtual:
                self.port = mido.open_output(name, virtual=True)
            else:
                self.port = mido.open_output(name)
        except Exception as exc:  # virtual ports are not supported by every backend
            self.port = None
            self.error = str(exc)
            log.warning("could not open MIDI output %r (virtual=%s): %s", name, virtual, exc)
            return False
        self.name = name
        self.virtual = virtual
        self.error = None
        return True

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
    """Owns up to DEVICE_COUNT slots and (re)enumerates host ports.

    Auto-bound slots are re-opened on every refresh (hot-plug). Slots explicitly
    assigned through the Add Device view (``explicit``) keep their name across refresh
    and are re-opened only when their port returns.
    """

    def __init__(
        self, device_names: list[str] | None = None, count: int = DEVICE_COUNT
    ) -> None:
        self.count = count
        self.preferred = list(device_names or [])
        self.available: list[str] = []
        self.slots: list[DeviceSlot] = [DeviceSlot(i) for i in range(count)]

    def _matches_preferred(self, name: str) -> bool:
        if not self.preferred:
            return True
        return any(p.lower() in name.lower() for p in self.preferred)

    def refresh(self) -> list[str]:
        """Re-enumerate ports. Returns available names."""
        available = list(mido.get_output_names())
        self.available = available
        # Explicit assignments survive; re-open when their port reappears.
        for slot in self.slots:
            if not slot.explicit:
                slot.close()
                slot.name = None
                slot.virtual = False
                continue
            if slot.virtual:
                if not slot.present:
                    slot.open(virtual=True)
            elif slot.name in available:
                if not slot.present:
                    slot.open()
            elif slot.present:
                slot.close()

        taken = {slot.name for slot in self.slots if slot.explicit and slot.name}
        candidates = [
            name for name in available
            if name not in taken and self._matches_preferred(name)
        ]
        opened = sum(1 for slot in self.slots if slot.explicit and slot.present)
        for slot in self.slots:
            if slot.explicit:
                continue
            while candidates and opened < self.count:
                name = candidates.pop(0)
                if any(s.present and s.name == name for s in self.slots):
                    continue
                slot.name = name
                if slot.open(name):
                    opened += 1
                    break
                slot.name = None
        return available

    def port_options(self) -> list[str]:
        """Host ports the user can choose for a device."""
        return list(self.available)

    def release_name(self, name: str, keep_slot: int | None = None) -> None:
        """Clear any other slot bound to ``name`` (a port belongs to one device)."""
        for slot in self.slots:
            if slot.index != keep_slot and slot.name == name:
                slot.explicit = False
                slot.assign(None)

    def assign(self, index: int, name: str, virtual: bool = False) -> DeviceSlot:
        """Explicitly bind a slot to a port name; open it now when possible."""
        slot = self.slots[index]
        slot.assign(name, virtual=virtual)
        slot.explicit = True
        if virtual:
            slot.open(virtual=True)
        elif name in self.available:
            slot.open()
        return slot

    def all_notes_off(self) -> None:
        for slot in self.slots:
            if slot.present:
                _send_all_notes_off(slot)

    def close(self) -> None:
        for slot in self.slots:
            slot.close()

    def as_output_device(self) -> FanoutOutputDevice:
        return FanoutOutputDevice(self)


def _send_all_notes_off(slot: DeviceSlot) -> None:
    for channel in range(16):
        slot.send(
            mido.Message("control_change", control=123, value=0, channel=channel)
        )


class SlotOutputDevice(_IsoOutputDevice):
    """Output device bound to one DeviceSlot (one project device's port)."""

    def __init__(self, manager: MidiOutputManager, slot_index: int) -> None:
        super().__init__()
        self.manager = manager
        self.slot_index = slot_index
        self._active: set[tuple[int, int]] = set()

    @property
    def slot(self) -> DeviceSlot:
        return self.manager.slots[self.slot_index]

    def note_on(self, note: int = 60, velocity: int = 64, channel: int = 0) -> None:
        self.slot.send(
            mido.Message("note_on", note=note, velocity=velocity, channel=channel)
        )
        self._active.add((channel, note))

    def note_off(self, note: int = 60, channel: int = 0) -> None:
        self.slot.send(
            mido.Message("note_off", note=note, velocity=0, channel=channel)
        )
        self._active.discard((channel, note))

    def control(self, control: int = 0, value: int = 0, channel: int = 0) -> None:
        self.slot.send(
            mido.Message("control_change", control=control, value=value, channel=channel)
        )

    def program_change(self, program: int = 0, channel: int = 0) -> None:
        self.slot.send(
            mido.Message("program_change", program=program, channel=channel)
        )

    def all_notes_off(self) -> None:
        for channel, note in list(self._active):
            self.note_off(note=note, channel=channel)
        self._active.clear()
        _send_all_notes_off(self.slot)


class FanoutOutputDevice(_IsoOutputDevice):
    """Aggregate output device: routes per slot, broadcasts direct calls."""

    def __init__(self, manager: MidiOutputManager) -> None:
        super().__init__()
        self.manager = manager
        self._active: set[tuple[int, int]] = set()
        self._slot_outputs: dict[int, SlotOutputDevice] = {}

    def for_device(self, slot_index: int) -> SlotOutputDevice:
        """Return the output device for one project device's port."""
        if slot_index not in self._slot_outputs:
            self._slot_outputs[slot_index] = SlotOutputDevice(self.manager, slot_index)
        return self._slot_outputs[slot_index]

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
        for device in self._slot_outputs.values():
            device.all_notes_off()
        for slot in self._targets():
            if slot.index not in self._slot_outputs:
                _send_all_notes_off(slot)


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


def output_for(output, slot_index: int | None):
    """Resolve the output device for a project device's slot.

    Falls back to the aggregate output when routing is not available (Dummy devices in
    tests/dry-run). A routed output with no assigned slot returns None (silent).
    """
    factory = getattr(output, "for_device", None)
    if callable(factory):
        if slot_index is None:
            return None
        return factory(slot_index)
    return output
