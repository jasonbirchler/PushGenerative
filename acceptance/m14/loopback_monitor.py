"""Loopback monitor for M14 routing and timing checks.

Listens on every macOS IAC Driver input port. Each IAC bus is one CoreMIDI endpoint: the app
writes to it as an output, and the synth that selects it as MIDI input reads the same bus. The
monitor therefore records what each synth receives, with arrival times taken in its own
callback (software loopback, not a hardware trace).

    uv run python acceptance/m14/loopback_monitor.py --seconds 75 \
        --json acceptance/m14/m14-macos-routing-monitor.json
"""

from __future__ import annotations

import argparse
import itertools
import json
import statistics
import sys
import threading
import time

import mido

from pushgen.config import DEFAULT_TEMPO, STEP_BEATS

IAC_MARKER = "IAC Driver"
STEP_S = STEP_BEATS * 60.0 / DEFAULT_TEMPO


class PortRecorder:
    def __init__(self, name: str) -> None:
        self.name = name
        self.lock = threading.Lock()
        self.events: list[tuple[float, str, int, int]] = []

    def __call__(self, msg) -> None:
        now = time.perf_counter()
        if msg.type == "note_on" and msg.velocity > 0:
            row = ("note_on", msg.channel, int(msg.note))
        elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
            row = ("note_off", msg.channel, int(msg.note))
        elif msg.type == "control_change":
            row = ("control_change", msg.channel, int(msg.control))
        else:
            row = (msg.type, getattr(msg, "channel", -1), -1)
        with self.lock:
            self.events.append((now, *row))


def _percentile(ordered: list[float], q: float) -> float:
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def _summary(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    return {
        "n": len(ordered),
        "min": round(ordered[0], 3),
        "p50": round(statistics.median(ordered), 3),
        "p95": round(_percentile(ordered, 0.95), 3),
        "max": round(ordered[-1], 3),
    }


def _port_report(rows: list[tuple[float, str, int, int]], anchor: float) -> dict:
    active: dict[tuple[int, int], int] = {}
    channels: set[int] = set()
    cleared_by_all_notes_off = 0
    counts = {"note_on": 0, "note_off": 0, "control_change": 0}
    for _, kind, channel, key in rows:
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "note_on":
            channels.add(channel)
            active[(channel, key)] = active.get((channel, key), 0) + 1
        elif kind == "note_off":
            if active.get((channel, key), 0) > 0:
                active[(channel, key)] -= 1
        elif kind == "control_change" and key == 123:
            for held in [k for k in active if k[0] == channel]:
                cleared_by_all_notes_off += active.pop(held)

    onsets = [t for t, kind, _, _ in rows if kind == "note_on"]
    intervals_ms = [(later - earlier) * 1000.0 for earlier, later in itertools.pairwise(onsets)]
    phases_ms = []
    for t in onsets:
        steps = (t - anchor) / STEP_S
        phases_ms.append((steps - round(steps)) * STEP_S * 1000.0)
    abs_phase = [abs(p) for p in phases_ms]
    return {
        "messages": len(rows),
        "note_on": counts["note_on"],
        "note_off": counts["note_off"],
        "control_change": counts["control_change"],
        "midi_channels": sorted(c + 1 for c in channels if c >= 0),
        "notes_left_sounding": sum(active.values()),
        "cleared_by_all_notes_off": cleared_by_all_notes_off,
        "onset_interval_ms": _summary(intervals_ms),
        "grid_error_ms_abs": _summary(abs_phase),
        "grid_error_ms_first": round(phases_ms[0], 3) if phases_ms else None,
        "grid_error_ms_last": round(phases_ms[-1], 3) if phases_ms else None,
    }


def analyse(recorders: dict[str, PortRecorder]) -> dict:
    snapshots = {name: list(rec.events) for name, rec in recorders.items()}
    onsets = [t for rows in snapshots.values() for t, kind, _, _ in rows if kind == "note_on"]
    anchor = min(onsets) if onsets else 0.0
    return {
        "grid_step_ms": round(STEP_S * 1000.0, 3),
        "grid_anchor_is_first_onset": bool(onsets),
        "ports": {name: _port_report(rows, anchor) for name, rows in snapshots.items()},
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="loopback_monitor")
    ap.add_argument("--seconds", type=float, default=75.0)
    ap.add_argument("--json", metavar="PATH", required=True)
    args = ap.parse_args(argv)

    names = [name for name in mido.get_input_names() if IAC_MARKER in name]
    if not names:
        print("loopback monitor: no IAC Driver input ports found", file=sys.stderr)
        return 1
    recorders = {name: PortRecorder(name) for name in names}
    ports = []
    try:
        for name, recorder in recorders.items():
            ports.append(mido.open_input(name, callback=recorder))
        print(f"loopback monitor ready: {', '.join(names)}", flush=True)
        time.sleep(args.seconds)
    except KeyboardInterrupt:
        pass
    finally:
        for port in ports:
            port.close()

    report = analyse(recorders)
    report["monitor_seconds"] = args.seconds
    with open(args.json, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    for name, port_report in report["ports"].items():
        print(
            f"{name}: on={port_report['note_on']} off={port_report['note_off']} "
            f"channels={port_report['midi_channels']} "
            f"left_sounding={port_report['notes_left_sounding']}"
        )
    print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
