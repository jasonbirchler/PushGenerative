"""Hardware-free owner-loop benchmark.

Drives the real Conductor at DISPLAY_FPS over a synthetic eight-device project with the
real isobar engine and fake mido ports. It reports tick lateness, owner-loop/refresh cost,
renderer cost, display-dispatch cost, frame/LED counts, note counts, MIDI errors, and port
open/close churn. The same algorithmic workload runs on macOS and the Pi; M14's live app
profile records real Push/USB timings.

    python -m pushgen.bench --seconds 10 --edit-every 30 --json bench.json
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from unittest import mock

from .config import DISPLAY_FPS, HOTPLUG_INTERVAL_SECONDS, NUM_DEVICES
from .core.conductor import Conductor
from .core.events import EncoderRotated, make_queue
from .core.state import Clip, ProjectState, default_euclid_params
from .engine.isobar_engine import IsobarEngine
from .midi.output import MidiOutputManager
from .transport import NullTransport
from .ui.controls import TRACK_ENCODERS
from .ui.modes import NOTE
from .ui.render import Renderer

_SEQUENCERS = ("euclid", "turing", "arp", "lsystem")


class _FakeMidiPort:
    def __init__(self, name: str) -> None:
        self.name = name
        self.closed = False
        self.messages = 0

    def send(self, message) -> None:
        if self.closed:
            raise OSError("send on closed benchmark port")
        self.messages += 1

    def close(self) -> None:
        self.closed = True


class CountingTransport(NullTransport):
    def __init__(self) -> None:
        self.pad_writes = 0
        self.button_writes = 0
        self.frames = 0
        self.display_ms: list[float] = []

    def set_pad_color(self, i, j, color):
        self.pad_writes += 1

    def set_button_color(self, name, color):
        self.button_writes += 1

    def display(self, frame):
        started = time.perf_counter()
        self.frames += 1
        self.display_ms.append((time.perf_counter() - started) * 1000.0)


class TimedRenderer(Renderer):
    def __init__(self) -> None:
        super().__init__()
        self.render_ms: list[float] = []

    def render(self, model):
        started = time.perf_counter()
        frame = super().render(model)
        self.render_ms.append((time.perf_counter() - started) * 1000.0)
        return frame


def synthetic_project() -> ProjectState:
    """Eight devices, each with a playing clip and stopped clips on other rows."""
    state = ProjectState.default()
    for index, device in enumerate(state.devices):
        device.port = index
        if index > 0:
            device.clips.append(Clip(col=index, row=0, params=default_euclid_params()))
            device.active_row = 0
        for row in range(1, 4):
            sequencer = _SEQUENCERS[(index + row) % len(_SEQUENCERS)]
            params = default_euclid_params() if sequencer == "euclid" else {}
            device.clips.append(Clip(col=index, row=row, sequencer=sequencer, params=params))
    assert len(state.devices) == NUM_DEVICES
    return state


def _percentiles(samples_ms: list[float]) -> dict:
    if not samples_ms:
        return {"n": 0}
    ordered = sorted(samples_ms)

    def pick(q: float) -> float:
        return ordered[min(len(ordered) - 1, int(q * len(ordered)))]

    return {
        "n": len(ordered),
        "mean": round(statistics.fmean(ordered), 4),
        "p50": round(pick(0.50), 4),
        "p95": round(pick(0.95), 4),
        "p99": round(pick(0.99), 4),
        "max": round(ordered[-1], 4),
    }


def run(seconds: float = 5.0, edit_every: int = 30) -> dict:
    state = synthetic_project()
    # Alternate encoder input between a clamped no-op and a real pulse-count edit.
    lead = state.devices[0].clips[0]
    lead.params["pulses"] = lead.params["steps"]
    names = [f"Benchmark MIDI {index + 1}" for index in range(NUM_DEVICES)]
    opened: dict[str, _FakeMidiPort] = {}

    def open_port(name, virtual=False):
        port = _FakeMidiPort(name)
        opened[name] = port
        return port

    # Patch only enumeration/open; use real mido.Message, fan-out, slots, and Isobar routing.
    with mock.patch("pushgen.midi.output.mido.get_output_names", return_value=names), \
            mock.patch("pushgen.midi.output.mido.open_output", side_effect=open_port):
        manager = MidiOutputManager(count=NUM_DEVICES)
        manager.refresh()
        manager.refresh()  # identical hot-plug scan must not reopen any port
        engine = IsobarEngine(state, manager.as_output_device())
        transport = CountingTransport()
        renderer = TimedRenderer()
        conductor = Conductor(state, engine, renderer, transport, midi_manager=manager)
        conductor.modes.set(NOTE)
        conductor.mark_changed(pads=True, buttons=True)
        events = make_queue()

        engine.load(state)
        engine.start()
        conductor.refresh()
        frame_dt = 1.0 / DISPLAY_FPS
        lateness_ms: list[float] = []
        refresh_ms: list[float] = []
        edits = 0
        missed_ticks = 0
        port_metrics_before_run = manager.metrics()
        frames_dropped_before = conductor.frames_dropped
        port_scans = 2
        try:
            started = time.monotonic()
            last_hotplug = started
            next_tick = started
            tick = 0
            while time.monotonic() - started < seconds:
                now = time.monotonic()
                lateness_ms.append(max(0.0, (now - next_tick) * 1000.0))
                if edit_every and tick and tick % edit_every == 0:
                    # Alternate real parameter changes and clamped/no-op turns.
                    delta = 1 if (tick // edit_every) % 2 else -1
                    conductor.handle(EncoderRotated(TRACK_ENCODERS[0], delta))
                    edits += 1
                conductor.drain(events)
                t0 = time.perf_counter()
                conductor.refresh()
                refresh_ms.append((time.perf_counter() - t0) * 1000.0)
                tick += 1
                next_tick += frame_dt
                now = time.monotonic()
                if now - last_hotplug >= HOTPLUG_INTERVAL_SECONDS:
                    manager.refresh()
                    port_scans += 1
                    last_hotplug = now
                remaining = next_tick - time.monotonic()
                if remaining > 0:
                    time.sleep(remaining)
                else:
                    missed_ticks += max(1, int((-remaining) // frame_dt) + 1)
                    next_tick = time.monotonic()
        finally:
            conductor.stop()

        before_close = manager.metrics()
        manager.close()
        after_close = manager.metrics()
        ports = {
            **before_close,
            "scans": port_scans,
            "shutdown_closes": after_close["closes"] - before_close["closes"],
        }

    return {
        "seconds": seconds,
        "ticks": tick,
        "edits": edits,
        "missed_ticks": missed_ticks,
        "tick_lateness_ms": _percentiles(lateness_ms),
        "refresh_ms": _percentiles(refresh_ms),
        "render_ms": _percentiles(renderer.render_ms),
        "display_dispatch_ms": _percentiles(transport.display_ms),
        "frames_pushed": transport.frames,
        "frames_dropped": conductor.frames_dropped - frames_dropped_before,
        "pad_led_writes": transport.pad_writes,
        "button_led_writes": transport.button_writes,
        "midi_ports": ports,
        "port_opens_during_run": ports["opens"] - port_metrics_before_run["opens"],
        "port_closes_during_run": ports["closes"] - port_metrics_before_run["closes"],
        "note_on": ports["note_on"],
        "note_off": ports["note_off"],
        "midi_output_errors": ports["send_errors"] + ports["open_errors"],
        "midi_messages": ports["messages"],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pushgen.bench")
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--edit-every", type=int, default=30,
                    help="inject an encoder turn every N ticks (0 disables)")
    ap.add_argument("--json", metavar="PATH", help="also write the report as JSON")
    args = ap.parse_args(argv)
    report = run(args.seconds, args.edit_every)
    text = json.dumps(report, indent=2)
    print(text)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
