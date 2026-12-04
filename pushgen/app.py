"""Entry point: wire transport + output + engine + UI and run.

Usage:
  python -m pushgen.app --dry-run             # no hardware, ~1s, prints events
  python -m pushgen.app --simulator           # macOS dev, browser mirror
  python -m pushgen.app                        # real Push 2 + 8 USB devices (isobar)
  python -m pushgen.app --profile-json m14.json  # collect owner-loop/MIDI metrics
  python -m pushgen.app --list-devices

All state mutations, Push calls and display pushes happen on this main
(owner) thread. Transport callbacks and the engine thread only enqueue intent
 events; see pushgen.core.events.
"""

from __future__ import annotations

import argparse
import json
import logging
import signal
import statistics
import time
from contextlib import ExitStack

from .config import DEVICE_COUNT, DISPLAY_FPS, HOTPLUG_INTERVAL_SECONDS
from .core.conductor import Conductor
from .core.events import make_queue
from .core.state import ProjectState
from .engine.isobar_engine import IsobarEngine
from .engine.simple_engine import SimpleEngine
from .midi.output import DummyOutputDevice, MidiOutputManager
from .transport import NullTransport, PushTransport
from .ui.input import InputRouter
from .ui.render import Renderer

log = logging.getLogger(__name__)


def build_engine(name: str, state, output, events):
    if name == "isobar":
        return IsobarEngine(state, output, events=events)
    return SimpleEngine(state, output, events=events)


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


def _run_loop(conductor, events, manager, dry_run: bool, profile: bool = False) -> dict | None:
    """Owner-thread loop; optional buffered diagnostics are written only after exit."""
    frame_dt = 1.0 / DISPLAY_FPS
    started = time.monotonic()
    last_hotplug = started
    next_frame = started
    samples = {
        "tick_lateness_ms": [],
        "drain_ms": [],
        "refresh_ms": [],
        "render_ms": [],
        "display_push_ms": [],
        "hotplug_scan_ms": [],
    } if profile else None
    totals = {"ticks": 0, "missed_ticks": 0, "events": 0, "frames_pushed": 0,
              "pad_led_writes": 0, "button_led_writes": 0}
    missed_indices: list[int] = []
    frames_dropped = conductor.frames_dropped
    transport = conductor.transport
    renderer = conductor.renderer
    hotplug_scans = 0
    midi_before = manager.metrics() if profile and manager is not None else None
    slots_before = manager.slot_metrics() if profile and manager is not None else None

    # Wrap only in profile mode; normal engine/UI paths pay no instrumentation cost.
    originals = None
    if profile:
        originals = (
            renderer.render,
            transport.display,
            transport.set_pad_color,
            transport.set_button_color,
        )
        render, display, set_pad, set_button = originals

        def timed_render(model):
            t0 = time.perf_counter()
            try:
                return render(model)
            finally:
                samples["render_ms"].append((time.perf_counter() - t0) * 1000.0)

        def timed_display(frame):
            t0 = time.perf_counter()
            try:
                display(frame)
            finally:
                samples["display_push_ms"].append((time.perf_counter() - t0) * 1000.0)
                totals["frames_pushed"] += 1

        def counted_pad(*args, **kwargs):
            totals["pad_led_writes"] += 1
            return set_pad(*args, **kwargs)

        def counted_button(*args, **kwargs):
            totals["button_led_writes"] += 1
            return set_button(*args, **kwargs)

        renderer.render = timed_render
        transport.display = timed_display
        transport.set_pad_color = counted_pad
        transport.set_button_color = counted_button

    try:
        while True:
            now = time.monotonic()
            if samples is not None:
                samples["tick_lateness_ms"].append(max(0.0, (now - next_frame) * 1000.0))
            t0 = time.perf_counter()
            count = conductor.drain(events)
            if samples is not None:
                samples["drain_ms"].append((time.perf_counter() - t0) * 1000.0)
                totals["events"] += count
            poll = getattr(transport, "poll", None)
            if callable(poll) and poll():
                # The Push may have reset its LEDs; force a full LED refresh.
                conductor.mark_changed(pads=True, buttons=True)
            t0 = time.perf_counter()
            conductor.refresh()
            if samples is not None:
                samples["refresh_ms"].append((time.perf_counter() - t0) * 1000.0)
            totals["ticks"] += 1

            if manager is not None and now - last_hotplug >= HOTPLUG_INTERVAL_SECONDS:
                before = manager.metrics()
                t0 = time.perf_counter()
                manager.refresh()
                if samples is not None:
                    samples["hotplug_scan_ms"].append(
                        (time.perf_counter() - t0) * 1000.0
                    )
                last_hotplug = now
                if profile:
                    hotplug_scans += 1
                after = manager.metrics()
                if (after["opens"], after["closes"]) != (
                    before["opens"], before["closes"]
                ):
                    # A port changed; release any notes left sounding on all slots.
                    output = getattr(conductor.engine, "output", None)
                    all_notes_off = getattr(output, "all_notes_off", None)
                    if callable(all_notes_off):
                        all_notes_off()

            if dry_run and now - started > 1.2:
                break
            next_frame += frame_dt
            remaining = next_frame - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            else:
                missed = max(1, int((-remaining) // frame_dt) + 1)
                totals["missed_ticks"] += missed
                if len(missed_indices) < 50:
                    missed_indices.append(totals["ticks"])
                next_frame = time.monotonic()
    except KeyboardInterrupt:
        pass
    finally:
        if originals is not None:
            renderer.render, transport.display, transport.set_pad_color, \
                transport.set_button_color = originals

    if samples is None:
        return None
    duration = time.monotonic() - started
    report = {
        "duration_s": round(duration, 3),
        "frames_per_second": round(totals["frames_pushed"] / duration, 2) if duration else 0.0,
        **totals,
        "frames_dropped": conductor.frames_dropped - frames_dropped,
        "hotplug_scans": hotplug_scans,
        "missed_tick_indices": missed_indices,
        **{name: _percentiles(values) for name, values in samples.items()},
    }
    if manager is not None:
        at_stop = manager.metrics()
        report["midi_ports_at_stop"] = at_stop
        report["midi_slots_at_stop"] = manager.slot_metrics()
        if slots_before is not None:
            report["midi_slots_at_start"] = slots_before
        if midi_before is not None:
            report["midi_ports_during_run"] = {
                key: at_stop[key] - midi_before.get(key, 0)
                for key in ("opens", "closes", "open_errors", "send_errors",
                            "messages", "note_on", "note_off", "control_change")
            }
    display_metrics = getattr(transport, "display_metrics", None)
    if callable(display_metrics):
        metrics = display_metrics()
        report["display_worker_ms"] = _percentiles(metrics.get("send_ms", []))
        report["display_worker_sent"] = metrics.get("sent", 0)
        report["display_worker_coalesced"] = metrics.get("coalesced", 0)
        report["display_worker_errors"] = metrics.get("errors", 0)
        report["display_worker_endpoint_drops"] = metrics.get("endpoint_drops", 0)
        report["display_worker_endpoint_reconnects"] = metrics.get("endpoint_reconnects", 0)
        report["push_midi_reconnects"] = metrics.get("push_midi_reconnects", 0)
    return report


def _interrupt(signum, frame) -> None:
    raise KeyboardInterrupt


def _write_profile(path: str, engine: str, profile_report, output, manager) -> None:
    report = dict(profile_report) if profile_report is not None else {}
    report["loop_report_available"] = profile_report is not None
    report["engine"] = engine
    if manager is not None:
        report["midi_ports_after_shutdown"] = manager.metrics()
        report["midi_slots_after_shutdown"] = manager.slot_metrics()
    if isinstance(output, DummyOutputDevice):
        report["output_events"] = len(output.events)
        report["note_on"] = sum(event[0] == "note_on" for event in output.events)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    print(f"profile: wrote {path}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pushgen")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--simulator", action="store_true")
    ap.add_argument("--engine", choices=["simple", "isobar"], default="isobar")
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--use-user-port", action="store_true")
    ap.add_argument("--devices", nargs="*", default=None)
    ap.add_argument("--profile-json", metavar="PATH",
                    help="write buffered owner-loop and MIDI metrics on exit (M14)")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if args.list_devices:
        import mido

        for i, name in enumerate(mido.get_output_names()):
            print(f"{i:2d}  {name}")
        return 0

    if args.engine == "simple":
        log.warning("--engine simple is deprecated; it will be removed after M14 passes (M15)")

    state = ProjectState.default()
    events = make_queue()
    profile_report = None
    manager = None
    output = None

    # SIGTERM (kill, service stop) takes the same clean-stop path as Ctrl-C: notes are released
    # and the profile is written. The previous handler is restored on every exit path.
    previous_sigterm = signal.signal(signal.SIGTERM, _interrupt)
    try:
        # Each resource registers cleanup the moment it exists. ExitStack unwinds transport,
        # then MIDI manager; conductor.stop runs first in the inner finally block.
        with ExitStack() as stack:
            if args.dry_run:
                output = DummyOutputDevice()
                transport = NullTransport()
            else:
                manager = MidiOutputManager(device_names=args.devices, count=DEVICE_COUNT)
                stack.callback(manager.close)
                available = manager.refresh()
                log.info(
                    "MIDI outputs available: %d (matched %d)",
                    len(available),
                    sum(s.present for s in manager.slots),
                )
                output = manager.as_output_device()
                transport = PushTransport(
                    use_user_midi_port=args.use_user_port, run_simulator=args.simulator
                )
            stack.callback(transport.close)

            engine = build_engine(args.engine, state, output, events)
            conductor = Conductor(state, engine, Renderer(), transport, midi_manager=manager)
            router = InputRouter(events)
            transport.on_pad(router.pad_pressed)
            transport.on_pad_released(router.pad_released)
            transport.on_button(router.button_pressed)
            transport.on_button_released(router.button_released)
            transport.on_encoder(router.encoder_rotated)

            try:
                engine.load(state)
                engine.start()
                conductor.refresh()
                profile_report = _run_loop(
                    conductor, events, manager, args.dry_run, profile=bool(args.profile_json)
                )
            except KeyboardInterrupt:
                pass
            finally:
                conductor.stop()
    finally:
        signal.signal(signal.SIGTERM, previous_sigterm)
        if args.profile_json:
            _write_profile(args.profile_json, args.engine, profile_report, output, manager)

    if args.dry_run and isinstance(output, DummyOutputDevice):
        ons = sum(1 for event in output.events if event[0] == "note_on")
        print(f"dry-run: {len(output.events)} events, {ons} note_on")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
