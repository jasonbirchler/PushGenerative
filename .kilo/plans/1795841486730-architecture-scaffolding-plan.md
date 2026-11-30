# Plan: Architecture & Initial Scaffolding — `pushgen` (Generative MIDI Sequencer on Push 2)

> **Historical/completed plan.** This records the initial scaffold only and is not current
> implementation guidance. Current scope, decisions and milestones are in
> `architecture.md` and `1795909473723-pushgen-feature-plan.md`. In particular, ignore this
> document's old “feature set TBD,” “uncommitted main,” broadcast-routing, and SimpleEngine
> fallback statements; M0–M10 and per-device routing are implemented, isobar is production,
> and D12/M15 schedules SimpleEngine removal after M14 passes.

## Goal

A runnable, cross-platform (macOS dev / Linux-RPi deploy) single-process Python app skeleton:
Push 2 is the entire UI (display + pads/buttons/encoders in), a generative engine owns the
clock, and MIDI goes out to up to 8 host USB ports. Feature set of the engine stays TBD;
this pass delivers the **structure** only.

Source of truth for decisions: `.kilo/plans/architecture.md` (decisions D1–D10):
isobar behind a thin `EngineAdapter` (MIT), engine owns the clock, single process,
owner-thread + event queue concurrency, BGR565 960x160 display at capped ~30 fps with
diff redraw, 8 mido/rtmidi output ports with re-enumeration, low-jitter (~1 ms, not
sample-accurate) timing.

## Starting point

An initial skeleton already exists **uncommitted** on `main` (no commits yet). Per user
decision: **keep and complete it**, do not rewrite. Current modules:

```
pushgen/
  app.py            CLI wiring + main loop (--dry-run / --simulator / real)
  transport.py      NullTransport + PushTransport (wraps push2-python)
  config.py         constants (includes a hardcoded push2-python path — fix)
  core/state.py     ProjectState: 8 tracks x 16 steps (on/note/velocity/probability)
  core/conductor.py ties input -> state -> engine -> renderer (dirty flag)
  engine/adapter.py EngineAdapter contract
  engine/simple_engine.py   dependency-free scheduler thread + euclidean()
  engine/isobar_engine.py   isobar Timeline adapter
  midi/output.py    MidiOutputManager, FanoutOutputDevice, DummyOutputDevice
  ui/render.py      numpy BGR565 960x160 frame renderer
  ui/input.py       InputRouter (pads only)
  ui/modes.py       ModeManager (Note/Session — currently unused)
tests/test_skeleton.py
pyproject.toml, requirements.txt
```

## Known gaps to close (each maps to a task below)

1. **Threading violation**: `SimpleEngine._run` calls `on_step` → `conductor.set_playhead`
   directly from the engine thread while the main thread mutates state and pushes frames
   (architecture.md §7 requires owner-thread + queue). `push2-python` MIDI-in also fires on
   the rtmidi callback thread; today callbacks mutate conductor state inline.
2. **No diff redraw**: renderer rebuilds the full frame and `Conductor.refresh` pushes all 64
   pads on every dirty tick.
3. **Buttons/encoders not routed**; `ModeManager` is dead code.
4. **No packaging entry point** (console script), no dev extras, no README, no lint config.
5. **Hardcoded path** `LOCAL_PUSH2_PATH = /Users/jason/workspace/push2-python` in config.py.
6. **No hot-plug loop** for MIDI ports (`refresh()` is called once at startup).
7. `IsobarEngine._rebuild()` semantics on `load()` while the timeline is running are
   untested; the pad-toggle path calls `engine.load()` on every press.

## Architecture (as implemented — keep this shape)

```
rtmidi callback threads ──enqueue──▶ EventQueue ──drain──▶ UI-owner loop (main thread)
                                                        ├─ applies intents to state
                                                        ├─ calls engine (set_tempo, load)
                                                        ├─ renders frame (numpy, diffed)
                                                        └─ pushes pads/display via PushTransport
engine thread (isobar Timeline.background / SimpleEngine._run)
  └─ owns clock; emits scheduled MIDI → OutputDevice (Fanout over 8 mido ports)
  └─ on_step → enqueue (never touches state/UI directly)
```

Rules (from architecture.md §7–§8): all `push.*` calls and state mutations happen on the
owner thread; the scheduler thread stays tiny and never does USB/display work; drop frames,
not ticks.

## Tasks (ordered)

### 1. Baseline & packaging
- Initial commit of the existing skeleton as-is (baseline before restructuring).
- `pyproject.toml`: add `[project.scripts] pushgen = "pushgen.app:main"`; add dev extras
  `pytest`, `ruff`; keep runtime deps `numpy, mido, python-rtmidi, isobar`.
- `requirements.txt`: document `pip install -e` for the local push2-python checkout.
- Replace `LOCAL_PUSH2_PATH` with resolution order: `PUSHGEN_PUSH2_PATH` env var →
  `/Users/jason/workspace/push2-python` fallback (documented as this machine's checkout).
- Short README: run modes (`--dry-run`, `--simulator`, hardware, `--list-devices`),
  macOS libusb note (Homebrew), Linux/RPi note.

### 2. Event queue + owner-thread concurrency (the structural fix)
- New `pushgen/core/events.py`: a thread-safe `queue.Queue` of intents
  (`PadPressed(i,j,vel)`, `PadReleased`, `ButtonPressed(name)`, `EncoderRotated(name,delta)`,
  `StepAdvanced(step)`, plus internal intents later).
- `PushTransport`/`NullTransport`: callbacks **enqueue only** (bind queue, not conductor).
  Verify against push2-python source that pad/button callbacks arrive on the rtmidi thread;
  the enqueue path must be allocation-light and lock-short.
- `SimpleEngine`: replace direct `on_step(step)` call with enqueue (`StepAdvanced`).
  Keep the `on_step` attribute on `EngineAdapter` as an optional synchronous hook for tests.
- `Conductor` gains `drain(queue)`: process all pending events, then render if dirty.
  Main loop (`app.py`) becomes: drain → refresh (diffed, capped) → sleep to next frame tick.
  `Conductor.refresh` must never block on the scheduler: if a frame was already pushed this
  tick, drop it (frame-drop counter for tests/logging).

### 3. Diffed rendering
- `Renderer`: keep last frame; `render()` computes the new frame and the pusher sends it
  only if `np.any(frame != last)` (full-frame compare is cheap at 960x160 uint16 = 300 KB).
- Pad LED updates: diff the 8x8 color matrix against last-sent matrix; call
  `set_pad_color` only for changed pads (push2-python's `optimize_num_messages` also
  de-dupes, but the app-level diff avoids 64 Python calls per tick).
- Display FPS stays capped at 30 via the main loop tick; no render-on-idle.

### 4. Input intents + modes wiring
- Extend `InputRouter` to pads, buttons, and encoders; every event becomes an `Intent`
  posted to the queue (no sequencer logic in handlers — architecture.md §4).
- Wire `ModeManager` into `Conductor`: a button (decide at implementation time, e.g. the
  `Note`/`Session` buttons) toggles mode; mode selects the pad-grid interpretation and the
  scene layout. Modes own no state (they map intents and describe the scene).
- Encoder rotations post `EncoderRotated`; the conductor maps them to a placeholder
  handler (tempo, selected-track param) — minimal, structural only.

### 5. MIDI output manager hardening
- `MidiOutputManager.refresh()` on a slow owner-loop cadence (e.g. every 2 s) or on
  push2-python's `on_midi_connected`-style signals from its own port set; reopening a
  missing slot must not throw (already wrapped — add a test).
- Per-slot `channel` stays in `DeviceSlot`; document that `FanoutOutputDevice` currently
  broadcasts every event to all present slots and differentiates by MIDI channel — this is
  the accepted v0 routing model; per-device routing tables are deferred with features.
- Add `all_notes_off()` fan-out and call it on app stop / mode change (avoid stuck notes).

### 6. Engine adapter consistency
- Keep both engines. `--engine` default remains `simple` for deterministic tests;
  document that `isobar` is the production path (D1).
- Fix/test `IsobarEngine._rebuild()` under `load()`-while-running: verify rebuilding
  schedules on a running `Timeline` does not duplicate voices (use
  `DummyOutputDevice`-equivalent and count events per loop pass); if `timeline.clear()`
  is insufficient while running, stop → rebuild → start inside `load()`.
- `load()` on every pad toggle is fine for the simple engine; for isobar, throttle rebuilds
  (e.g. mark dirty, rebuild at most once per 16th-note boundary or per frame tick) — put the
  throttle in the conductor, not the engine.

### 7. Tests & lint (extend tests/test_skeleton.py → per-module files)
- `test_render.py`: BGR565 bit-layout assertion for a known RGB triple; frame shape/dtype;
  diff behavior (second render of unchanged scene returns same buffer).
- `test_events.py`: queue ordering; cross-thread enqueue → owner drain applies intent.
- `test_conductor.py`: pad toggle via queued intent (not direct call); dirty flag; frame
  drop accounting.
- `test_engine_simple.py`: seeded determinism (same seed → same event sequence on
  `DummyOutputDevice`); probability 0 silent; gate note_offs emitted.
- `test_output.py`: with `mido` monkeypatched (no real ports): slot matching, refresh with a
  missing device, send failure keeps fan-out alive.
- Add `ruff check` + `pytest` invocation instructions to README; keep tests
  hardware-free (NullTransport + DummyOutputDevice only).

### 8. Validation (this pass = macOS, no-RPi)
- `pushgen --dry-run`: exits ~1.2 s, prints event counts; must pass deterministically.
- `pushgen --simulator` on macOS with the local push2-python checkout: browser mirror shows
  the 8-track grid; toggling a pad updates display + pad LEDs; playhead advances.
- If a Push 2 is attached: verify pad/button/encoder events and BGR565 frame push; confirm
  no cross-thread `push.*` calls (code review + logging assertion).
- Record scheduler jitter in dry-run log (SimpleEngine timestamps) as a baseline number;
  RPi benchmarking is explicitly a later task (architecture.md §12), not this pass.

## Failure modes / risks
- push2-python handler registry is process-global (§3): keep exactly one `Push2` instance.
- rtmidi callback thread does allocation in the enqueue path → keep intents as cheap named
  tuples/dataclasses, no locks beyond the queue's own.
- isobar `Timeline` rebuild-during-play may double-schedule — covered by task 6 test.
- GIL contention on RPi: the owner-loop diff cadence and tiny scheduler are the mitigations;
  Pi is the acceptance bar later.

## Explicitly out of scope (this pass)
- Engine feature set (morph, scales, quantize, generators beyond euclidean/probability) — TBD.
- Persistence (project/pattern bank) and external MIDI-clock follow (§11.3–4) — interfaces
  (`EngineAdapter`, `ProjectState`) are the reserved seams; no code.
- Encoder ring-LED sysex helper, per-device routing tables, Push 3, audio synthesis, RPi
  deployment/benchmarking.

## Open questions
- None blocking. Deferred by design: which physical button toggles modes (task 4 leaves a
  named constant to set at implementation), and persistence format (future pass).
