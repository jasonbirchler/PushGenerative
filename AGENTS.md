# AGENTS.md

Working notes for `pushgen`, a generative MIDI sequencer whose entire UI is an Ableton
Push 2. Read `.kilo/plans/architecture.md` first for purpose, decisions (D1–D13), and
scope; this file only carries context that document does not.

## Status

- Feature set is defined by `product_requirements.md`; delivery order is in
  `.kilo/plans/1795909473723-pushgen-feature-plan.md`.
- Implemented: M0–M10 foundations, the Euclid, Arp, Turing and L-System sequencers, the
  isobar engine (production), the diffed BGR565 renderer, 8-port MIDI with hot-plug, all
  views and paging, and the hardware-free benchmark harness (`pushgen/bench.py`).
- Vector (`sequencers/vector.py`) is still a stub.
- Pre-M14 hardening is complete (feature plan, "M14 entry gate"). The M14 entry gate passed on
  macOS; see `acceptance/m14/README.md` for the environment record, preflight benchmark, and
  live Push 2 results. Phase 1 has passed input, display-path, Push-port exclusion, hot-plug
  recovery, and per-device routing with IAC loopback timing/loss checks on three software
  ports. Phase 2 is mostly complete on a Pi 4: the benchmark and post-D14 live run show 0
  missed ticks, with the display USB write on a worker (D14). Two 8-slot runs through a
  powered hub kept stable slot keys; hot-plug lost NTS-1 note-offs and froze Push MIDI input.
  All-notes-off on port change and owner-thread Push MIDI reconnect are implemented and need a
  retest, along with the baseline missed tick, hub supply rating, and a hardware-level timing
  trace. M15 removed `SimpleEngine` (decision D12).
- Explicitly deferred: persistence (M13), external MIDI-clock follow (out of scope v1).
- Encoders have no LEDs on Push 2; there is no encoder LED work.
- Do not commit unless asked.

## Environment & commands

Dependencies are locked in `uv.lock`; `pyproject.toml` is the only file to edit by hand.

```sh
uv sync --locked                           # exact locked environment (matches CI)
uv run python -m pytest -q                 # hardware-free suite (~4 s)
uv run ruff check .                        # lint; must stay clean
uv run pushgen --dry-run                   # prints "dry-run: N events, M note_on"
uv run python -m pushgen.bench --seconds 5 # owner-loop benchmark (JSON)
uv run pushgen --profile-json m14-live.json # live M14 diagnostics, buffered until exit
uv run pushgen --list-devices
```

- Python 3.11+ (Pillow 13.0.0 requires it). Ruff target `py311`; write `X | None`, and
  `list`/`tuple`/`set`, not `typing.List`.
- Pins that the code depends on, and why:
  - `isobar==0.2.1` from PyPI. GitHub installs report the same version but rename
    `Timeline.running` to `is_running`. `tests/test_isobar_api.py` reports the reinstall
    command. Do not change the pin, switch to a git URL, or skip that test.
  - `pillow==13.0.0`. The full-frame golden in `tests/test_render.py` depends on the
    rasteriser; the text-free structural golden does not.
- `requirements.txt` is generated from `uv.lock`. Never hand-edit it.
- `push2-python` is installed from GitHub as an explicit dependency in `pyproject.toml`
  (`push2-python @ git+https://github.com/ffont/push2-python`). Its runtime dependencies
  (PyUSB, Flask, Flask-SocketIO, eventlet) are now resolved through the lock file. To use a
  local checkout instead, set `PUSHGEN_PUSH2_PATH` to your checkout path; the app will load it
  from source and bypass the locked dependency. The host still needs system `libusb` (see
  README).
- `ruff format` is **not** configured/enforced; do not run repo-wide formatting.

## Layout

```
pushgen/app.py              CLI, owner-thread loop, ExitStack startup/shutdown
pushgen/bench.py            hardware-free owner-loop benchmark
pushgen/core/events.py      Event dataclasses + make_queue (SimpleQueue) / drain_into
pushgen/core/conductor.py   only writer of state, only caller of transport/push
pushgen/core/state.py       ProjectState -> Device -> Clip (sequencer key, params, swing)
pushgen/core/parameters.py  ordered clip parameters; edit_encoder reports real changes
pushgen/core/views/         per-mode handlers; encoder handlers return True only on change
pushgen/core/scale.py       scale pitch classes (memoised) and snapping
pushgen/ui/controls.py      Push 2 control names used by views
pushgen/ui/display_model.py DisplayModel contract (renderer consumes it)
pushgen/ui/render.py        numpy/Pillow BGR565 renderer (diffed)
pushgen/ui/text.py          cached text masks
pushgen/sequencers/         Sequencer interface + registry; euclid is the reference
pushgen/engine/            EngineAdapter, IsobarEngine, IsobarClock
pushgen/midi/output.py      DeviceSlot (locked), MidiOutputManager (hot-plug), fan-out
pushgen/transport.py        PushTransport (push2-python), NullTransport, shared callbacks
tests/fakes.py              RecordingEngine test double, wait_until, tick_to
tests/                      per-area test files; equivalence tests pin optimised routines
```

## Concurrency invariants (enforced, keep them)

- Push callbacks arrive on push2-python's rtmidi thread; engine steps arrive on the engine
  thread. Both may only `queue.put(...)`. Never mutate state, never call `push.*` there.
- The Push display USB write runs on the `DisplayPump` worker in `transport.py` (D14). The
  owner thread only enqueues the latest frame; frames may coalesce. Pads, buttons, encoders,
  LED writes, and all state remain owner-thread only.
- `Conductor.drain()` / `refresh()` / `stop()` run on the main (owner) thread only.
- `refresh()` has three dirty levels. `_pads_dirty` updates pad LEDs only when pad colours can
  change, `_buttons_dirty` updates button LEDs only when button state can change, and
  `_frame_dirty` renders the display only. Event handlers set flags; they never refresh LEDs
  directly. Playhead changes set only `_frame_dirty`.
- Encoder handlers return `True` only when stored state actually changed. A clamped or
  unmapped turn must not dirty the display, relaunch a lane, or send CC7.
- `apply_launch(index, quantize, restart)`: `restart=True` is an explicit launch request
  (re-schedules every lane, so a pending launch follows the new quantize). `restart=False`
  is a state sync and relaunches only lanes whose notes, channel or output target changed.
- `IsobarEngine.current_step()` reads cached loop spans. It must never rebuild lanes
  (`tests/test_isobar_policy.py` enforces this).
- MIDI: `DeviceSlot` holds its lock around send and atomic handle swaps. Backend open/close
  work happens outside that lock; do not add a manager-wide lock. Auto-assignment never picks
  Ableton Push ports. Hot-plug keeps unchanged ports open.
- `refresh()` is diff-based: pad LEDs only on colour-name change; the display frame only
  when `Renderer.changed`; otherwise count `frames_dropped` and skip. Frames may drop, ticks
  may not.
- Exactly one `Push2` instance per process: push2-python's handler registry is module-global
  and single-instance by design.

## Implementation gotchas

- Push 2 control names live in `pushgen/ui/controls.py` (values from push2_python constants).
  Quantize buttons are lowercase (`1/16t`, `1/8`, ...). Pad indices are `(i, j)` rows 0–7.
- `render()` output must be shape `(960, 160)` uint16 BGR565 (`.T` of the 160x960 canvas).
  RGB frame format is seconds-slow; never use it for live UI.
- isobar `Timeline` requires an output device at construction. Tests and dry-run pass
  `DummyOutputDevice`. Named quantized launch: `Timeline.schedule(params, name=...,
  replace=True, quantize=N)`. Playhead: `IsobarEngine.current_step()` divides the clock beat
  by `STEP_BEATS`; keep this in sync with event duration.
- isobar `Track` params use `"channel"`; the engine sets it from the device. isobar emits
  numpy ints for note numbers; do not assume `int`.
- isobar rebuilds must not `clear()`/re-schedule the timeline. `IsobarClock` keeps one named
  track per lane: relaunch and stop are named quantized updates; removal is `unschedule`
  after the stop boundary (reaped from `current_step`).
- `IsobarClock` tracks its own running flag; do not read the library's run-state attribute.
- `FanoutOutputDevice` subclasses isobar's `OutputDevice` but overrides `all_notes_off` to
  target active notes + CC123 instead of 16x128 note-offs.
- Routing: M9 implements per-device port assignment. Do not revert to broadcast routing
  without a new feature decision; events from one project device go only to its assigned
  MIDI output slot.
- Turing's register is one integer (MSB oldest). Its RNG draw order is part of the seeded
  output; `tests/test_refactor_equivalence.py` pins it against the original algorithm.
- Clip View and Note View edit and display the same clip: the cursor (focused) clip.
- Tests must stay hardware-free: use `NullTransport`, `DummyOutputDevice` and
  `tests/fakes.RecordingEngine`. Prefer deterministic `clock.tick()` / `_emit` calls;
  when a thread is unavoidable, wait for an observable event with `wait_until`, never a
  fixed sleep.

## Where to look when changing things

- New input gesture/button: add intent in `core/events.py`, produce it in `ui/input.py`,
  handle it in `Conductor.handle`, keep sequencer logic out of transport/UI.
- New encoder parameter: add a `Param` in `core/parameters.py`. Display and editing both
  read it from there; do not add a second mapping in a view.
- New engine algorithm: implement it in the sequencer's `lanes()` (the engine-agnostic
  interface). Engines only schedule lanes; they do not generate them.
- Display change: `Conductor.refresh()` / `pad_color_name()` / `button_color_name()` and
  `ui/render.py`; preserve the dirty/diff contract.
- Architecture or scope questions: update `.kilo/plans/architecture.md` (source of truth),
  not this file.
- Performance changes: measure with `python -m pushgen.bench` before and after, and keep the
  output-equivalence tests green.
