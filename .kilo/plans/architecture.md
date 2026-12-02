# Architecture: Generative MIDI Sequencer on Ableton Push 2

Status: context document for planning agents. The feature set is defined by
`product_requirements.md`; the delivery plan is `.kilo/plans/1795909473723-pushgen-feature-plan.md`.
This document fixes the *structural* pieces and the *decisions* that must be made, with a
recommended default for each so implementation can proceed without re-deriving context.

## 1. Purpose & scope

Build a host-side application that uses **Push 2 as the entire UI** for a **generative
MIDI sequencer** that sends MIDI to **up to 8 external USB MIDI devices** attached to the
same host.

Platform targets:
- **Development host: macOS.** Primary dev environment, including use of the
  `push2-python` simulator (`run_simulator=True`) for hardware-free iteration.
- **Deployment host: Linux / Raspberry Pi.** End goal is the sequencer running with the
  Push 2 tethered to a Raspberry Pi. The app must run on both; nothing may be
  macOS-only at runtime (the simulator is a dev aid, not a runtime dependency).

Hard constraints:
- **Push 2 only.** Push 3 compatibility is explicitly out of scope.
- Low-level Push communication is **`push2-python`** (local checkout at
  `/Users/jason/workspace/push2-python`), which is a thin Python layer over Ableton's
  *official* documented USB display + MIDI interface (the `Ableton/push-interface` spec).
- MIDI output goes to **8 device ports on the host**, not to the Push. The Push is an
  input/display surface only.
- The transport is **tethered** (Push over USB to the host). The unofficial SSH/"Shadow UI"
  path (Push 3 Standalone / Push Hack) is **not** used and not required.
- **Cross-platform runtime**: macOS + Linux/RPi. `push2-python` needs `libusb` on both
  (on macOS via Homebrew, on RPi via the platform package manager); MIDI port names differ
  per OS (`push2_python/constants.py` already handles macOS/Linux/Windows name matching).

## 2. System layers

```mermaid
flowchart TD
  subgraph HW[Hardware]
    PUSH[Ableton Push 2<br/>USB display + MIDI]
    DEV[Up to 8 USB MIDI devices]
  end

  subgraph APP[Host application - single Python process]
    T[Transport layer<br/>push2-python]
    UI[UI layer<br/>render + input routing + modes]
    ENG[Generative engine<br/>patterns + algorithms + clock]
    OUT[MIDI output manager<br/>8 ports via mido/rtmidi]
    CORE[App core<br/>state, conductor, persistence]
  end

  PUSH <-->|display frames / MIDI in-out| T
  T -->|pad/button/encoder/touch events| UI
  UI -->|intents| CORE
  CORE --> ENG
  ENG -->|scheduled MIDI events| OUT
  OUT -->|mido/rtmidi| DEV
  CORE -->|display frames| UI
  UI -->|BGR565 960x160| T
```

The five pieces (transport, UI, engine, output, core) map to the "pieces required" below.
`push2-python` supplies only the **transport** box; everything else is new code.

## 3. Layer 1 - Transport (`push2-python`)

What it already gives you (verified against the local source):

- **Object model**: `Push2(use_user_midi_port=False, run_simulator=False, ...)` constructs
  `display`, `pads`, `buttons`, `encoders`, `touchstrip` (`push2_python/__init__.py:50`).
- **Display**: `push.display.display_frame(frame, input_format=FRAME_FORMAT_BGR565)` where
  `frame` is a `numpy.uint16` array of shape **960x160** (`display.py:202`,
  `constants.py` `DISPLAY_LINE_PIXELS=960`, `DISPLAY_N_LINES=160`). `prepare_frame` does
  filler + XOR + endian work; `send_to_display` writes a header then the **whole** frame
  (the chunked path is commented out, `display.py:190`). BGR565 is fast (>30 fps claimed);
  `FRAME_FORMAT_RGB` is **seconds** slow - do not use it for a live UI.
- **Pads**: `set_pad_color(pad_ij, color, animation, optimize_num_messages=True, ...)`,
  `set_pads_color(8x8 matrix, ...)`, `set_all_pads_to_*`. `optimize_num_messages` de-dupes
  against `current_pads_state` (`pads.py:99`). Note range 36-99; `pad_ij`<->`pad_n`
  helpers included.
- **Buttons**: `set_button_color(name, ...)`, `set_all_buttons_color`, `available_names`
  (`buttons.py`). RGB vs BW palette handled per button.
- **Encoders / touchstrip**: emit **events only** (`on_encoder_rotated/touched/released`,
  `on_touchstrip`). Touchstrip mode setters exist.
- **Color palette**: `set_color_palette_entry`, `reapply_color_palette`, `get_rgb_color`,
  `get_bw_color` (`__init__.py:258`).
- **Events**: decorator registry - `on_pad_pressed/released/aftertouch`,
  `on_button_pressed/released`, `on_encoder_*`, `on_touchstrip`,
  `on_display_connected/disconnected`, `on_midi_connected/disconnected`,
  `on_sustain_pedal`.
- **Simulator**: `run_simulator=True` serves a browser mirror of the display + virtual MIDI
  (Flask/SocketIO). Use it for headless development.
- **Deps**: `numpy, pyusb, python-rtmidi, mido, flask, flask-socketio, eventlet, pillow`.

Gaps the app must fill (do not assume these exist):
- **No text/UI toolkit.** You must render pixels yourself (PIL/cairo) and convert to a
  960x160 `uint16` BGR565 array, or draw straight into a numpy buffer.
- Encoders have no LEDs on Push 2, so no encoder LED control is needed.
- **No sequencer clock/scheduler** and **no external MIDI device management** - it only
  touches the Push's own ports.
- **Global handler registry.** `action_handler_registry` is a module-level
  `defaultdict(list)` (`__init__.py:28`); handlers are process-global and stored as
  single-element lists. Safe for a **single Push2 instance**; do not assume multi-instance.
- **Shared mutable state without locks** (`current_pads_state`, `last_prepared_frame`, etc.),
  and MIDI-in is delivered on the **rtmidi callback thread** while active-sensing runs a
  **0.3 s timer thread** (`__init__.py:82`). The app must serialize access (see §7).

## 4. Layer 2 - UI (render + input + modes)

Responsibilities:
- **Frame renderer**: produce a 960x160 BGR565 buffer from a scene description. Keep a
  retained/diffed scene so you only rebuild+push when something changes; cap display FPS
  (e.g. 30) and **decouple it from the MIDI clock**.
- **Input routing**: translate pad/button/encoder/touchstrip events into *intents*
  (e.g. "toggle step", "change density", "launch pattern") and dispatch to the core. Do not
  put sequencer logic in the event handlers.
- **Mode manager**: PTNSHIFT-style views (e.g. a *Note/Edit* mode and a *Session/Perform*
  mode). Modes swap the scene layout and the intent map; they do not own state.
- **Widget primitives**: step grid, parameter rows, value readouts, playhead overlay. Build
  a tiny retained-mode layer (see PTA notes, §8) rather than a full framework.

## 5. Layer 3 - Generative engine + clock

- **Pattern/parameter model**: the current PRD and in-memory model define `ProjectState` →
  `Device` → `Clip`; each device plays one active clip, and each clip delegates its lanes
  to a registered sequencer. Euclid, Arp, Turing, and L-System are implemented; Vector is
  still a stub.
- **Algorithms**: keep deterministic **seeds** for reproducible performances. Sequencers
  produce engine-agnostic `Lane`s; engines schedule lanes and do not generate patterns.
- **Clock/transport**: isobar is the production engine and owns the internal clock. External
  MIDI-clock follow is out of scope for v1. This is the timing-critical part - see §7 and
  §12 for jitter guidance.
- **Legacy engine**: `SimpleEngine` remains only through M14 for comparison/tests; it is not
  the default or a PRD-compliant fallback. D12 schedules its removal after M14 acceptance.
- **Output contract**: the engine emits timestamped MIDI events to the output manager; it
  never talks to hardware directly.

## 6. Layer 4 - MIDI output manager (up to 8 devices)

- Open **8 mido/rtmidi output ports** (one per USB device), each with a channel map.
- **Hot-plug**: re-enumerate ports on change; preserve unchanged slot/name bindings and
  open handles. Auto-assignment excludes the Push 2's own Live/User MIDI ports. Close only
  removed ports and fill only empty slots.
- Per-device routing, mute/solo, and a merge/through path if the host MIDI keyboard is used.
- This is **separate** from `push2-python`; both use rtmidi but on different ports - no
  conflict, but exactly one component should own the **clock** (recommend the engine).

## 7. Concurrency & timing model (decide explicitly)

Threads in play: rtmidi MIDI-in callback, active-sensing timer (0.3 s), display push, and
the sequencer scheduler. Recommended model:
- **One owner thread for Push state / UI mutations** (serialize all `push.*` calls and scene
  edits). The rtmidi callback should only enqueue events (thread-safe queue), not mutate UI.
- **One real-time-ish scheduler thread** for step timing. Python is not hard-real-time;
  mitigate jitter by (a) scheduling against a monotonic clock, (b) avoiding shared mutable UI
  state, (c) keeping any per-slot MIDI handle lock limited to one `send`/handle swap (never
  hold a manager-wide lock), (d) precomputing the next event, and (e) never doing display or
  USB enumeration/open work on the scheduler thread. State clearly that sample-accurate output
  is **not** guaranteed; target low-jitter (~1 ms) USB MIDI.
- **Display work never blocks the scheduler.** If frame push contends, drop frames, not ticks.
- **RPi is the slow target.** A Raspberry Pi (especially Pi 4/5) has far less CPU headroom
  than the macOS dev host: the numpy BGR565 prep, 8-port MIDI fan-out, and the engine all
  compete for cores. Design so the **scheduler thread stays tiny and high-priority**, keep
  display FPS modest and diff-based, and **benchmark on the actual Pi early** (the macOS
  simulator will hide RPi stalls). Assume the Pi, not macOS, sets the performance budget.

## 8. What to lift from Push Tethered App (PTA) - and what to avoid

PTA is an application + module host on the **same official USB interface** (its tethered mode
is not the SSH hack). Its value here is *concepts*, not its runtime.

Lift (improves legibility / dev speed):
- **`Handle()` / `Draw()` separation** (its `Module` interface): keep input handling and
  rendering as distinct, testable functions. Adopt the shape, not the ABI.
- **Retained display-list "ops" -> frame**: describe the scene as ops, render to one buffer.
  Makes UI code declarative and diffable.
- **Named MIDI port create/attach per OS** (mac/linux create, windows attach): good pattern
  for the 8-device output manager.
- **Clock lead/follow** (its GridSeq/BCA modules): adopt dual-mode transport.
- **Screen mirror for dev** (like the simulator): optional but cheap.

Avoid (worsens performance / adds no value for a single in-process app):
- **Out-of-process JSON-over-stdio module protocol**: serialization + IPC latency per event;
  keep everything **in one Python process**.
- **Full-frame rebuild + full-frame USB push every frame**: at 8-device MIDI + high UI rate
  this contends. Use **dirty/diff redraw** and a **capped display FPS**.
- **Always-on render loop**: render on change, not continuously.
- **Module host / catalog / manifest / multi-language bridging**: pure startup/complexity
  overhead here; skip.

## 9. Engine options: isobar vs Subsequence

Both are headless Python generative-MIDI libraries that can drive the Push UI as a
controller/view. They overlap heavily on algorithms but differ sharply on license,
maturity, architecture, and timing tooling.

### 9.1 isobar (`ideoforms/isobar`)

- **License: MIT** (permissive). No copyleft/commercial gating - a decisive advantage for a
  distributed app.
- **Maturity: mature.** Public since 2011, 441+ stars, PyPI `isobar 0.2.1` (2025-08-08),
  plus an `isobar_ext` fork. Stability badge "mature".
- **Architecture:** `Timeline` (ms-accurate internal clock or external sync) + `Patterns`
  (60+ generators, SuperCollider-inspired, lazily evaluated) + `Events` (dicts) +
  pluggable `OutputDevice` (MIDI, MIDI file, OSC, MPE, CV, SignalFlow audio, SuperCollider,
  SocketIO, **Dummy** for tests).
- **Timing/latency tooling:** `Timeline` maintains its own clock with **millisecond
  accuracy** or syncs to an external clock; each `OutputDevice` has an
  `added_latency_seconds` compensation property; `start_sync_test()`/`stop_sync_test()`
  emit a metronome to measure MIDI-vs-audio latency. `timeline.background()` runs the
  timeline in its own thread.
- **Generators:** Euclidean (`PEuclidean`), L-system (`PLSystem`), Markov (`PMarkov`),
  arpeggiator, random walks/choices, scale/degree mapping, fades, warps.

### 9.2 Subsequence (`simonholliday/subsequence`)

- **License: AGPL-3.0** (copyleft). Distributing the app obligates open-sourcing the
  combined work; closed-source/commercial needs a license from the author
  (simon.holliday@protonmail.com). Gating decision.
- **Maturity: pre-1.0** (v0.8.0, 2026), broad and evolving API.
- **Architecture:** higher-level "composition/conductor" with a **harmony engine**,
  **motifs/sections/form**, and stateful parts that "evolve, remember, and react";
  deterministic seeds; Ableton Link; MIDI in/out; external clock; web dashboard (beta);
  MIDI recording. Depends on **mido + python-rtmidi** (same stack as `push2-python`).
- **Generators:** Euclidean, cellular automata, L-systems, Markov, Perlin.

### 9.3 Overlap

- Euclidean rhythms, L-systems, Markov chains, seeded determinism.
- External-clock sync (isobar: MIDI clock + Link example; Subsequence: Ableton Link via
  `aalink`) and MIDI output to devices.
- Neither synthesizes audio in its core (isobar *can* via SignalFlow; Subsequence is
  MIDI-only) - both fit a "sequencer makes no sound" design.
- Both are pure Python, so both are subject to the same GIL/OS scheduling limits.

### 9.4 Latency / performance comparison

- **Neither is hard-real-time.** Both are Python; expect ~1 ms-class scheduling, not
  sample-accurate output. Actual end-to-end latency is dominated by USB-MIDI + the target
  device, which is identical for both.
- **Scheduling-layer latency: isobar is equal-or-better and more *measurable*.** Its
  `Timeline` is purpose-built for ms-accurate scheduling, exposes per-device
  `added_latency_seconds` compensation, and ships `start_sync_test()` to quantify skew.
  Subsequence emphasizes a light footprint and determinism but exposes less explicit
  timing/latency instrumentation.
- **RPi:** both are "light" enough for a Pi in principle; isobar's lazy pattern evaluation
  avoids extra CPU, and its mature Timeline is predictable. Benchmark on the real Pi (§7).
- **Verdict:** isobar >= Subsequence on controllable, predictable scheduling latency; the
  output stage is a wash.

### 9.5 Integration with `push2-python`

- Neither couples to `push2-python`; integration is via a thin adapter either way. The
  question is which engine offers the cleaner seam.
- **isobar integrates more cleanly:** its `OutputDevice` plugin interface is a natural
  seam - implement **one custom fan-out `OutputDevice`** that writes to the 8-port MIDI
  output manager, and a `DummyOutputDevice` for tests. `timeline.background()` maps
  directly to the "engine owns the clock in its own thread" model (§7). The UI never
  touches isobar internals; it only reads/writes pattern parameters.
- **Subsequence integrates via its conductor/composition API**, but with AGPL friction and
  a broader/higher-level surface (harmony, form) that is more than this project needs.
- **Verdict:** isobar is the better fit for a `push2-python` UI.

### 9.6 Recommendation

- **Default: isobar** behind a thin `EngineAdapter` (D1). Reasons: MIT (no license gating),
  mature, `OutputDevice` fan-out seam for the 8 devices, Dummy device for tests, and the
  most explicit timing/latency tooling.
- **Choose Subsequence only if** the product needs its higher-level stateful composition
  (motifs/sections/form/harmony) *and* AGPL (or a commercial license) is acceptable.
- **No v1 runtime fallback:** if isobar fails an acceptance gate, record a new architecture
  decision before choosing a replacement. `SimpleEngine` is a deprecated legacy scheduler,
  not a PRD-compliant fallback; D12 removes it after M14 passes.

## 10. Key decisions (recommended default in **bold**)

| # | Decision | Options | Recommendation |
|---|---|---|---|
| D1 | Engine source | **isobar adapter** / Subsequence adapter / custom | **Adapter over isobar** (MIT, mature, `OutputDevice` seam) |
| D2 | License posture | **MIT (isobar)** / AGPL (Subsequence) / custom | **MIT via isobar**; accept AGPL only if higher-level composition is required |
| D3 | Clock owner | **Engine (isobar Timeline)** / UI | **Engine owns clock**; UI never times |
| D4 | Display rate | **Capped ~30 fps, diff redraw** / per-frame | **Capped + diff** |
| D5 | Frame format | **BGR565** / RGB | **BGR565 only** |
| D6 | Concurrency | **Single UI-owner thread + queue** / shared state | **Owner thread + queue** |
| D7 | MIDI output | **8 mido ports, diffed hot-plug** / fewer | **8 ports; stable slot bindings; Push ports excluded from auto-assignment** |
| D8 | Process model | **Single in-process app** / PTA-style modules | **Single process** |
| D9 | Timing guarantee | **Low-jitter ~1 ms** / sample-accurate | **Low-jitter, not sample-accurate** |
| D10 | Platform target | **macOS dev + Linux/RPi deploy** / macOS only | **Both; RPi sets the perf budget** |
| D11 | Clip launch/stop (M1 gate, PASS) | **Named isobar track + `schedule(name=, replace=True, quantize=N)`; stop = quantized update to a rest pattern** / stop-clear-restart / own scheduler | **Named quantized updates** (`pushgen/engine/isobar_clock.py`, `tests/test_isobar_clock_spike.py`) |
| D12 | Legacy `SimpleEngine` lifecycle | **Retain, deprecated, through M14; remove after a passing hardware/RPi acceptance run** / keep indefinitely / remove before M14 | **M15 removes engine and CLI option after the M14 gate. It is not used as the production engine or benchmark baseline; keep `EngineAdapter` as the seam.** |
| D13 | Dependency source of truth | **`pyproject.toml` + `uv.lock`** / hand-maintained `requirements.txt` / unconstrained installs | **Pin PyPI `isobar==0.2.1` and Pillow 13.0.0; lock with uv; export `requirements.txt`; CI uses `uv sync --locked`; guard isobar's source/API.** |
| D14 | Push display dispatch (M14 RPi timing) | **Owner-thread USB write** / single-slot display worker / partial-frame protocol | **The display USB write runs on one worker thread with latest-frame coalescing (`DisplayPump` in `pushgen/transport.py`). Pads, buttons, encoders, and state remain owner-thread only. Chosen because the Pi 4 USB write costs ~17 ms and overran the 33 ms tick; render alone fits.** |
## 11. Settled scope and remaining hardware choice

- D1/D2 are settled: isobar (MIT) is the production engine; reconsider only if higher-level
  composition is added and AGPL is acceptable.
- Sequencer scope and current behavior are defined by `product_requirements.md` and the
  feature plan; Vector remains the only sequencer stub.
- External MIDI clock follow is out of scope for v1; the app uses its internal isobar clock.
- Persistence is deferred; if resumed later, it is the M13 product milestone. Until then,
  the app starts from the in-memory default project. Persistence is not a prerequisite for M14.
- Resolved: encoders have no LEDs on Push 2; no ring-LED feedback is required.
- Still open: RPi target model (Pi 4 vs 5) and whether Push + the 8 USB devices share a
  **powered** hub (enumeration/power reliability on the Pi is a real risk).

## 12. Validation approach

- **Transport/UI**: run with `run_simulator=True` (browser mirror + virtual MIDI) to build
  and test the renderer and input routing with no hardware (macOS dev host).
- **Engine**: unit-test generative algorithms with fixed seeds (deterministic replay); use
  isobar's `DummyOutputDevice` to assert scheduled events without hardware.
- **Output**: loop 8 mido outputs back into a MIDI monitor / virtual ports; assert routing,
  channel maps, and hot-plug recovery.
- **Timing**: `pushgen.bench` records owner-loop tick lateness, missed ticks, refresh/render/
  display dispatch, LED and MIDI counts, and port churn on a synthetic 8-device project.
  `pushgen --profile-json PATH` buffers the same owner-loop timings and live MIDI counters for
  hardware runs; after D14 it also records the display worker's send time, sent/coalesced
  frames, and errors, while `display_push_ms` is the owner-thread enqueue. An external MIDI
  loopback/monitor is still required to measure scheduled event timing; app tick lateness is
  not a MIDI-clock trace. Target low jitter (~1 ms); display stalls must never drop engine
  ticks.
- **On hardware (macOS)**: confirm pad/button/encoder events, BGR565 frame rate, and
  8-device output on the real Push 2.
- **On target (RPi)**: repeat the hardware checks on the Raspberry Pi; measure frame rate,
  scheduler jitter, and 8-port throughput under the real CPU budget. Treat RPi results, not
  macOS, as the acceptance bar.

## 13. Out of scope

- Push 3 / Push 3 Standalone / SSH / Push Hack.
- Sample-accurate or DAW-sync (Ableton Link follow is optional, not required).
- Audio synthesis (this is a MIDI sequencer; it makes no sound itself).