"""Entry point: wire transport + output + engine + UI and run.

Usage:
  python -m pushgen.app --dry-run            # no hardware, ~1s, prints events
  python -m pushgen.app --simulator          # macOS dev, browser mirror
  python -m pushgen.app                       # real Push 2 + 8 USB devices
  python -m pushgen.app --engine isobar       # use the isobar engine
  python -m pushgen.app --list-devices

All state mutations, Push calls and display pushes happen on this main
(owner) thread. Transport callbacks and the engine thread only enqueue intent
events; see pushgen.core.events.
"""

from __future__ import annotations

import argparse
import logging
import time

from .config import DEVICE_COUNT, DISPLAY_FPS, HOTPLUG_INTERVAL_SECONDS
from .core.conductor import Conductor
from .core.events import make_queue
from .core.persist import Settings, load_project, load_settings, save_project, save_settings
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pushgen")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--simulator", action="store_true")
    ap.add_argument("--engine", choices=["simple", "isobar"], default="simple")
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--use-user-port", action="store_true")
    ap.add_argument("--devices", nargs="*", default=None)
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if args.list_devices:
        import mido

        for i, name in enumerate(mido.get_output_names()):
            print(f"{i:2d}  {name}")
        return 0

    if args.dry_run:
        state = ProjectState.default()
    else:
        settings = load_settings()
        state = load_project() if settings.open_last_project else ProjectState.default()
        state.open_last_project = settings.open_last_project

    renderer = Renderer()
    events = make_queue()
    manager = None

    if args.dry_run:
        output = DummyOutputDevice()
        transport = NullTransport()
    else:
        manager = MidiOutputManager(device_names=args.devices, count=DEVICE_COUNT)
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

    engine = build_engine(args.engine, state, output, events)
    conductor = Conductor(state, engine, renderer, transport, midi_manager=manager)

    router = InputRouter(events)
    transport.on_pad(router.pad_pressed)
    transport.on_pad_released(router.pad_released)
    transport.on_button(router.button_pressed)
    transport.on_button_released(router.button_released)
    transport.on_encoder(router.encoder_rotated)

    engine.load(state)
    engine.start()
    conductor.playing = True
    conductor.refresh()

    frame_dt = 1.0 / DISPLAY_FPS
    last_hotplug = time.monotonic()
    started = last_hotplug
    next_frame = started
    try:
        while True:
            now = time.monotonic()
            conductor.drain(events)
            conductor.refresh()

            if manager is not None and now - last_hotplug >= HOTPLUG_INTERVAL_SECONDS:
                manager.refresh()
                last_hotplug = now

            if args.dry_run and now - started > 1.2:
                break
            next_frame += frame_dt
            remaining = next_frame - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            else:
                next_frame = time.monotonic()
    except KeyboardInterrupt:
        pass
    finally:
        conductor.stop()
        transport.close()
        if manager is not None:
            manager.close()
        if not args.dry_run:
            try:
                save_settings(Settings(open_last_project=state.open_last_project))
                save_project(state)
            except OSError:
                log.exception("could not save project or settings")

    if args.dry_run and isinstance(output, DummyOutputDevice):
        ons = sum(1 for e in output.events if e[0] == "note_on")
        print(f"dry-run: {len(output.events)} events, {ons} note_on")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
