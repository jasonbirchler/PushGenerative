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
import re
import threading

import mido
from isobar.io.output import OutputDevice as _IsoOutputDevice

from ..config import DEVICE_COUNT

log = logging.getLogger(__name__)

_VIRTUAL_PREFIX = "PushGen"
# Push 2's own MIDI interfaces (Live and User ports on macOS, ALSA/WinMM names elsewhere).
# Auto-assignment never picks them: the transport owns those ports.
_PUSH_PORT_MARKER = "Ableton Push"
# ALSA's kernel loopback port is present on Linux but is not a device. RtMidi client ports are
# transient application endpoints and must not consume a device slot.
_SYSTEM_PORT_MARKERS = ("Midi Through", "RtMidiIn Client")
_ALSA_CLIENT_SUFFIX = re.compile(r" \d+:\d+$")


def virtual_port_name(slot_index: int) -> str:
    return f"{_VIRTUAL_PREFIX} {slot_index + 1}"


def port_key(name: str | None) -> str | None:
    """Stable identity for a host port.

    ALSA appends a volatile `` <client>:<port>`` suffix to port names. A USB re-enumeration can
    change those numbers while the same physical device stays connected, so slots compare keys
    rather than the raw names that mido returns.
    """
    if not name:
        return name
    return _ALSA_CLIENT_SUFFIX.sub("", name)


def is_push_port(name: str) -> bool:
    return _PUSH_PORT_MARKER in name


def is_system_port(name: str) -> bool:
    return any(marker in name for marker in _SYSTEM_PORT_MARKERS)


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
        # Guards the port handle: the owner thread opens/closes while the engine thread sends.
        self._lock = threading.RLock()
        self._send_failing = False
        self._metrics = {"opens": 0, "closes": 0, "open_errors": 0,
                         "send_errors": 0, "messages": 0, "note_on": 0,
                         "note_off": 0, "control_change": 0}

    @property
    def present(self) -> bool:
        with self._lock:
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
        # Open outside the send lock: backend enumeration/open can be slow. Swap the handle
        # under the lock so an in-flight send completes before the old handle is retired.
        try:
            new_port = mido.open_output(name, virtual=True) if virtual else mido.open_output(name)
        except Exception as exc:  # virtual ports are not supported by every backend
            message = str(exc)
            self._metrics["open_errors"] += 1
            if message != self.error:
                log.warning("could not open MIDI output %r (virtual=%s): %s", name, virtual, exc)
            self.error = message
            return False
        with self._lock:
            old_port = self.port
            self.port = new_port
            self.name = name
            self.virtual = virtual
            self.error = None
            self._send_failing = False
            self._metrics["opens"] += 1
            if old_port is not None:
                self._metrics["closes"] += 1
        if old_port is not None:
            try:
                old_port.close()
            except Exception:
                pass
        return True

    def close(self) -> None:
        # Detach atomically; closing the backend handle itself must not hold the send lock.
        with self._lock:
            old_port = self.port
            self.port = None
            if old_port is not None:
                self._metrics["closes"] += 1
        if old_port is not None:
            try:
                old_port.close()
            except Exception:
                pass

    def send(self, msg: mido.Message) -> None:
        # Hold the lock only while reading the handle and sending; close() waits for an
        # in-flight send, but a slow open/close operation never holds this lock.
        failure = None
        warn = False
        with self._lock:
            port = self.port
            if port is None or not self.enabled:
                return
            try:
                port.send(msg)
            except Exception as exc:  # keep the fan-out alive on a single bad port
                self._metrics["send_errors"] += 1
                if not self._send_failing:
                    warn = True
                self._send_failing = True
                failure = exc
            else:
                self._metrics["messages"] += 1
                message_type = getattr(msg, "type", None)
                if message_type in ("note_on", "note_off", "control_change"):
                    self._metrics[message_type] += 1
                self._send_failing = False
        # Logging can block on disk/stdout; never do it while holding the send lock.
        if warn:
            log.warning("MIDI send failed on slot %d: %s", self.index, failure)

    def metrics(self) -> dict[str, int]:
        with self._lock:
            return dict(self._metrics)


class MidiOutputManager:
    """Owns up to DEVICE_COUNT slots and (re)enumerates host ports.

    Auto-bound slots retain their name and open handle while the port remains available.
    Explicit slots retain their assignment across refreshes and open only when the named
    port returns. Unchanged slots are never closed/reopened on a periodic scan.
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
        """Re-enumerate ports. Returns available names.

        Hot-plug is incremental: a bound auto slot keeps its port (and its open handle)
        while the same physical device stays enumerated, matched by stable port key so an
        ALSA client-number change does not move it. Only vanished devices are released, and
        free slots are filled from the ports that are not yet bound.
        """
        available = list(mido.get_output_names())
        self.available = available
        present = set(available)
        by_key: dict[str, str] = {}
        for name in available:
            by_key.setdefault(port_key(name), name)

        def current(name: str | None) -> str | None:
            if name is None:
                return None
            if name in present:
                return name
            return by_key.get(port_key(name))

        for slot in self.slots:
            if not slot.explicit:
                continue
            # Explicit assignments survive; re-open when their port reappears, and follow a
            # changed ALSA client suffix instead of losing the assignment.
            if slot.virtual:
                if not slot.present:
                    slot.open(virtual=True)
                continue
            current_name = current(slot.name)
            if current_name is None:
                if slot.present:
                    slot.close()
            elif current_name != slot.name:
                slot.close()
                slot.name = current_name
                slot.open()
            elif not slot.present:
                slot.open()

        for slot in self.slots:
            if slot.explicit or slot.name is None:
                continue
            current_name = current(slot.name)
            if current_name is None:
                slot.close()
                slot.name = None
                slot.virtual = False
            elif current_name != slot.name:
                slot.close()
                slot.name = current_name
                slot.open(current_name)
            elif not slot.present:
                # Retain the name if reopen fails; do not remap this project slot to another
                # device or try the same port again as a fresh auto-assignment this scan.
                slot.open(slot.name)

        bound = {slot.name for slot in self.slots if slot.name is not None}
        candidates = [
            name for name in available
            if name not in bound
            and not is_push_port(name)
            and not is_system_port(name)
            and self._matches_preferred(name)
        ]
        for slot in self.slots:
            if slot.explicit or slot.name is not None:
                continue
            while candidates:
                name = candidates.pop(0)
                slot.name = name
                if slot.open(name):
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
        failure: BaseException | None = None
        for slot in self.slots:
            try:
                slot.close()
            except BaseException as exc:  # release every port even if one close fails
                failure = failure or exc
        if failure is not None:
            raise failure

    def metrics(self) -> dict[str, int]:
        """Snapshot port lifecycle and send counters for M14 profiling."""
        metrics = {"opens": 0, "closes": 0, "open_errors": 0,
                   "send_errors": 0, "messages": 0, "note_on": 0,
                   "note_off": 0, "control_change": 0}
        for slot in self.slots:
            for key, value in slot.metrics().items():
                metrics[key] += value
        metrics["open_slots"] = sum(slot.present for slot in self.slots)
        metrics["assigned_slots"] = sum(slot.assigned for slot in self.slots)
        metrics["available_ports"] = len(self.available)
        return metrics

    def slot_metrics(self) -> list[dict]:
        """Per-slot port name and counters, so each loopback port can be matched to its slot."""
        return [
            {"slot": slot.index, "name": slot.name, "key": port_key(slot.name),
             "virtual": slot.virtual, "present": slot.present, **slot.metrics()}
            for slot in self.slots
        ]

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
