# AGENTS.md

Working notes for `pushgen`, a generative MIDI sequencer whose entire UI is an Ableton
Push 2. Read `.kilo/plans/architecture.md` first for purpose, decisions (D1–D10), and
scope; this file only carries context that document does not.

## Status

- Structural scaffolding is implemented (transport, owner-thread conductor, event queue,
  simple + isobar engines, diffed BGR565 renderer, 8-port MIDI fan-out, modes, tests).
- Feature set is defined by `product_requirements.md`; delivery order is in
  `.kilo/plans/1795909473723-pushgen-feature-plan.md`. Implemented: M0 (foundations),
  M1 (clock spike), M2 (Euclid), M3 (Session/Note wiring), M4 (display layout),
  M5 (Arp), M7 (Vector), M8 (L-System), M9 (devices, per-device routing, virtual ports),
  M10 (Mixer/Clip/Device/Setup/Scale views, hold-vs-toggle, paging, scale re-quantize),
  M11 (tempo 0.1-BPM with shift, tap tempo, play/stop toggle, shift, PRD button
  color table), M12 (device CC mappings: converter, vendored JSON, Device view CC
  sending, generic fallback), and M13 (versioned JSON project + global settings,
  blank/default fallback on first run or corrupt file). Turing is still a stub.
- M12 data: `tools/convert_midi_guide.py` vendors `<Manufacturer>/<Device>.csv` from a local
  Pencil Research checkout into `pushgen/data/midi_guide/*.json` (CC-BY-SA-4.0, see the
  NOTICE there). Runtime loads only the JSON via `pushgen/midi/guide.py`.
- M13 data: project and settings JSON live under `$PUSHGEN_DATA_DIR` (default
  `~/.config/pushgen/`); see `pushgen/core/persist.py`. The app loads on start and saves on
  a clean exit; dry-run never touches these files.
- Explicitly deferred: external MIDI-clock follow (out of scope v1), RPi benchmarking
  (M14), and Device CC paging beyond the first six parameters.
- Encoders have no LEDs on Push 2; there is no encoder LED work.
- `main` has no commits yet (initial skeleton was uncommitted). Do not commit unless asked.

## Environment & commands

This machine's `python3` (pyenv 3.12.6) already has the deps; a `.venv/` also exists.
Run from the repo root:

```sh
python3 -m pytest -q                       # hardware-free suite (~3-4 s; timing-based)
ruff check .                               # lint; must stay clean
python3 -m pushgen.app --dry-run           # ~1.2 s, prints "dry-run: N events, M note_on"
python3 -m pushgen.app --list-devices
python3 -m pushgen.app --simulator         # macOS, browser mirror + virtual MIDI
python3 -m pushgen.app                     # real Push 2 + up to 8 MIDI devices
```

- `push2-python` is not on PyPI: install the local checkout
  (`pip install -e /Users/jason/workspace/push2-python`). Path is overridable via
  `PUSHGEN_PUSH2_PATH`; default lives in `pushgen/config.py`.
- Needs `libusb` (Homebrew on macOS, distro package on Linux/RPi).
- Lint config: ruff, line-length 100, `target-version = py310` with `UP` rules, so write
  `X | None` (not `Optional`), `list`/`tuple`/`set` (not `typing.List` etc.).
- Note: `ruff format` is **not** configured/enforced; do not run repo-wide formatting.

## Layout (implemented)

```
pushgen/app.py            CLI, owner-thread loop: drain -> refresh -> hot-plug -> sleep
pushgen/core/events.py    Event dataclasses + make_queue/drain_into
pushgen/core/conductor.py only writer of state and only caller of transport/push; holds the cursor
pushgen/core/state.py     ProjectState -> Device (color, channel, port slot, muted, active_row)
                          -> Clip (sequencer key, params dict, swing); Euclid params live in Clip.params
pushgen/core/persist.py   versioned project/settings JSON (M13): load/save, blank fallback
pushgen/core/views/       per-mode handlers: NoteView, SessionView, AddDeviceView,
                          MixerView, ClipView, DeviceView, SetupView, ScaleView
pushgen/ui/controls.py    Push 2 control names used by views
pushgen/sequencers/       Sequencer interface + registry; euclid.py, arp.py, vector.py,
                          and lsystem.py are implemented, turing is a stub for its lane
pushgen/ui/display_model.py  DisplayModel contract (renderer consumes it, M4)
pushgen/engine/           EngineAdapter, SimpleEngine, IsobarEngine
pushgen/midi/output.py    DeviceSlot, MidiOutputManager, SlotOutputDevice, FanoutOutputDevice, Dummy
pushgen/midi/guide.py     device CC mappings from vendored JSON (M12); no CSV/network
pushgen/data/midi_guide/  vendored <slug>.json + NOTICE (CC-BY-SA-4.0)
tools/convert_midi_guide.py  CSV -> JSON converter (idempotent; run manually)
pushgen/transport.py      PushTransport (push2-python), NullTransport
pushgen/ui/               input.py (callbacks -> events), modes.py, render.py (numpy BGR565)
tests/                    per-module unittest classes, run via pytest
```

## Concurrency invariants (enforced, keep them)

- Push callbacks arrive on push2-python's rtmidi thread; engine steps arrive on the engine
  thread. Both may only `queue.put(...)`. Never mutate state, never call `push.*` there.
- `Conductor.drain()` / `refresh()` / `stop()` run on the main (owner) thread only.
- `Conductor.drain()` applies `engine.apply_launch(index, 0.0)` at most once per edited
  device per tick (dirty set); do not reload the engine per pad event. Session launches
  and stops call `apply_launch(index, quantize)` directly with a quantize in beats.
- `refresh()` is diff-based: pad LEDs only on color-name change; display frame only when
  `Renderer.changed`; otherwise count `frames_dropped` and skip. Frames may drop, ticks may
  not.
- Engines expose `current_step()` for playhead polling; `SimpleEngine` also enqueues
  `StepAdvanced`. `EngineAdapter.on_step` is a synchronous test hook only — the app never
  wires it to the conductor.
- Exactly one `Push2` instance per process: push2-python's handler registry is module-global
  and single-instance by design.

## Implementation gotchas learned so far

- Push 2 control names live in `pushgen/ui/controls.py` (values from push2_python constants).
  Quantize buttons are lowercase (`1/16t`, `1/8`, ...). Pad indices are `(i, j)` rows 0–7.
- `render()` output must be shape `(960, 160)` uint16 BGR565 (`.T` of the 160x960 canvas).
  RGB frame format is seconds-slow; never use it for live UI.
- isobar `Timeline` requires an output device at construction (pass `DummyOutputDevice` in
  tests/dry-run). Quantized launch is available via public
  `Timeline.schedule(params, name=..., replace=True, quantize=N)` (see `track.py` update).
  Playhead: `IsobarEngine.current_step()` divides `timeline.current_time` (beats) by
  `STEP_BEATS`; keep this in sync with the event duration.
- isobar `Track` params use `"channel"` (EVENT_CHANNEL); the engine sets it from the device.
- isobar rebuilds must not `clear()`/re-schedule the timeline. `IsobarClock` (`engine/isobar_clock.py`)
  keeps one named track per sequencer lane: relaunch and stop are named quantized updates,
  removal is `unschedule`. isobar emits `numpy` ints for note numbers; do not assume `int`.
- `FanoutOutputDevice` subclasses isobar's `OutputDevice`. Engines resolve a
  `SlotOutputDevice` per device with `output_for(output, device.port)`; the aggregate
  object still clears every slot on `all_notes_off`.
- Routing: each `Device.port` targets one `DeviceSlot`; assignments are kept by port name
  across hot-plug. `Device.port=None` (and a routed output) means the device is silent.
  Virtual ports use `mido.open_output(name, virtual=True)` and report a slot error when
  the backend does not support it.
- Tests must stay hardware-free: use `NullTransport` and `DummyOutputDevice`. Engine tests
  use short real sleeps; avoid tightening timings that could flake under load.

## Where to look when changing things

- New input gesture/button: add intent in `core/events.py`, produce it in `ui/input.py`,
  handle it in `Conductor.handle`, keep sequencer logic out of transport/UI.
- New engine algorithm: implement in `SimpleEngine` first (deterministic, seeded), keep the
  same `EngineAdapter` surface, add a `DummyOutputDevice` test; mirror in `IsobarEngine`
  only if it is production-relevant.
- Display change: `Conductor.colors()` / `pad_color_name()` and `ui/render.py`; preserve
  the dirty/diff contract.
- Architecture or scope questions: update `.kilo/plans/architecture.md` (source of truth),
  not this file.
