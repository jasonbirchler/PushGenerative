# Plan: Implement Push Generative (PRD) incrementally

Source of truth for features: `/Users/jason/workspace/PushGenerative/product_requirements.md`.
Structure and decisions: `.kilo/plans/architecture.md` (D1-D13). This plan supersedes the
original M0 scaffolding notes below; current architecture and status live in `AGENTS.md` and
the architecture decision table.

## 1. Decisions (resolved in planning)

| # | Decision | Consequence |
|---|---|---|
| P1 | Data model = PRD: `Device` (one per column, 8 max) owns `Clip`s on a (col,row) grid; `Clip` has a `Sequencer` type and params. | Replaces `Track`/`Step` in `core/state.py`. Step grid becomes one sequencer's editor (Euclidean). |
| P2 | Clip playback scope = one active clip **per device**. | Launching stops only that device's clip at its loop boundary. Devices play in parallel. |
| P3 | Generic devices get **virtual MIDI output ports** created by the app (macOS CoreMIDI, Linux ALSA). Matched hardware devices attach to existing ports. | Own milestone (M9). Not supported on Windows (not a target). |
| P4 | Persistence (projects + settings file) is explicitly deferred from hardware acceptance. If resumed, it remains the later M13 product milestone. | Until then, state is in memory and the app always starts with the default project. M13 is not a predecessor/gate for M14. |
| P5 | Sequencer rollout: Euclidean -> Arp -> Turing -> Vector -> L-System. | Euclidean is the first end-to-end slice. |
| P6 | Sequencer logic is written **as isobar patterns**. | Clock-boundary behavior depends on isobar; M1 is a go/no-go spike before anything builds on it (see §4, R1). |
| P7 | Device CC mappings: a converter script vendors a filtered subset of Pencil Research CSVs into JSON in the repo with CC-BY-SA-4.0 attribution. Runtime loads only the JSON. | Independent data lane (M12). |
| P8 | `SimpleEngine` is a deprecated legacy scheduler, not the production engine or a PRD-compliant fallback. | Keep it only to avoid mixing removal with M14; it is not the M14 benchmark baseline. M15 removes it only after M14 passes. `EngineAdapter` remains. |
| P9 | Runtime dependency source of truth is `pyproject.toml` plus `uv.lock`. | Pin the PyPI `isobar==0.2.1` and Pillow `13.0.0`; generate `requirements.txt`; CI runs `uv sync --locked`. GitHub isobar builds are unsupported even when they report the same version. |

Deliberately changed from the current scaffold: the current `FanoutOutputDevice` broadcasts
every event to all slots (AGENTS.md routing v0). The PRD requires one device per track/column,
so per-device routing replaces broadcast in M9. The PRD is the feature decision AGENTS.md was
waiting for.

## 2. Assumptions (non-blocking; confirm before the relevant milestone)

- Swing: swing is a clip parameter bound to the dedicated `ENCODER_SWING_ENCODER`
  (`push2_python/constants.py:235`, "Swing Encoder", next to `ENCODER_TEMPO_ENCODER`). It is
  fixed-function, not part of the paged 8 track encoders, and it edits the active clip's
  swing in Note Mode.
- Mixer: per-device volume sends CC7 on that device's channel; master sends CC7 to all devices.
- Scale defaults to major, root C. Scale locking applies to all five sequencer types.
- Touchstrip and external MIDI clock follow are out of scope for v1.
- Encoders have no LEDs on Push 2, so there is no encoder LED work. push2-python exposes no
  encoder LED control (only encoder input events), which is consistent. Feedback for encoder
  values is shown on the display header only.
- Each device has one MIDI channel (default 1) on its assigned port.
- Pad usage per sequencer follows the PRD: 64-pad note select for Arp/Euclid/Turing/etc.
  (Vector uses the VictorVector 8x8 mapping).

## 3. M0 scaffold decisions (completed)

This section records the original scaffold decisions, not current open work. M0 completed the
`Device`/`Clip` model, `EngineAdapter`, owner-thread conductor, event queue, transport seam,
`DisplayModel` contract, and test scaffolding. The 16-step display/playhead mismatch and lane
rebuild design were resolved in the implementation milestones and are not M0 tasks.

Current code ownership and concurrency invariants are maintained in `AGENTS.md`; current
engine and MIDI decisions are in `.kilo/plans/architecture.md`.


## 4. Milestones

Each milestone has a gate. Do not start a milestone until its predecessors pass. M13 is
explicitly deferred and is not an M14/M15 predecessor; M14's entry gate below is the hardware
acceptance gate. Lanes in §5 show what can run in parallel.

### M0 - Foundations (serial, blocks everything)
Work:
- Replace `Track`/`Step` with `Project` (tempo, scale, root, name), `Device` (name, color,
  channel, port slot, clips), `Clip` (col, row, sequencer type, params dict, length in bars,
  swing). Keep `ProjectState` as the name for the root object.
- Define the `Sequencer` interface (`pushgen/sequencers/base.py`) and the registry. Stub one
  module per type (`arp.py`, `euclid.py`, `turing.py`, `vector.py`, `lsystem.py`) and
  pre-declare each type's constant block in `config.py`. Later lanes fill in only their own
  stub and their own config block.
- Split `Conductor` handlers per view (`core/views/<name>.py`) with a registry, so view
  lanes do not all edit one file.
- Define `DisplayModel` (header cells, main text lines, footer per device, playhead) as the
  contract between engine/state and the renderer.
- Fix the two bugs in §3. Update `AGENTS.md` and `architecture.md` status. Correct the
  AGENTS.md isobar gotcha: quantized launch is available via named `Timeline.schedule(...,
  replace=True, quantize=N)`, so the "no public schedule_action" note no longer blocks it.
- Remove the encoder ring-LED items: `AGENTS.md` "Explicitly deferred" list,
  `architecture.md` §3 gap bullet "No encoder ring-LED control", and §11 open question 5.

Acceptance:
- `python3 -m pytest -q` and `ruff check .` pass.
- A default project (8 devices, one Euclid clip) round-trips through the in-memory model.
- `python3 -m pushgen.app --dry-run` prints a non-zero `note_on` count for the default project.
- Every pad (0-7, 0-7) maps to a visible, editable step for the Euclid clip.

### M1 - Clock and clip launch spike (serial, go/no-go gate)
Status: PASS (decision D11 in architecture.md). Driven deterministically via `Timeline.tick()`
over 120 beats (60 s at 120 BPM); no wall-clock soak run yet, and the real Clock thread and
rtmidi path are not exercised. Wiring into `IsobarEngine` happens in M2.
Work: prototype with isobar `Timeline` and `DummyOutputDevice` only (no Push). Use named
tracks (`schedule(name="device-N", replace=True, quantize=N)`) for every launch, not
stop/clear/restart:
- Two devices, each with a clip of a different loop length, running concurrently.
- Launch a new clip on one device at the next boundary for each quantize value
  (1/32T to 1/4). Stop the previous clip at the same boundary.
- Verify no double-scheduling on relaunch, no drift over a 60 s run, no stuck notes.

Gate (passed; retained as the M1 historical result):
- PASS: isobar handles per-device clips, quantized launch via named quantized updates, and a
  defined stop-at-boundary call. D11 records the chosen calls.
- If this gate is ever reopened and fails on a supported PyPI install, record a new
  architecture decision before choosing a replacement. Do not silently switch to
  `SimpleEngine`; it is deprecated and is not a PRD-compliant fallback (D12).

Acceptance:
- Scripted test: 4-bar clip launched during bar 2 starts exactly at bar 5 (in beats,
  asserted on `DummyOutputDevice` timestamps).
- No note from the outgoing clip after its boundary.
- 60 s soak: no stuck notes at stop.

### M2 - Euclidean sequencer, engine-only
Status: implemented. Lead and rhythm lanes in `sequencers/euclid.py`; `IsobarEngine` launches
one named track per lane via `IsobarClock`; scale lock in `core/scale.py`. Swing is stored
on the clip but not yet applied to timing; playhead is the 16th-note index.
Work: `sequencers/euclid.py` with lead and rhythm types. Lead = monophonic, one pattern.
Rhythm = up to 8 patterns, each with its own note and channel. Parameters: type, pattern
(1-9 pulses), rate (1/16..8), length, swing. Implemented as isobar patterns per M1. Swing is applied from `ENCODER_SWING_ENCODER`
for the active clip; the length/rate/pattern params use the 8 paged track encoders.

Acceptance:
- Unit tests with fixed seed: given (pulses, steps, rate) the emitted note sequence matches
  a golden list for lead and for rhythm.
- Rhythm with 8 drums on 8 channels emits to the correct channels.
- Scale lock: every emitted note is in the project scale.

### M3 - Session and Note mode wiring (Euclid only)
Status: implemented. Cursor (device, row) is the focused clip. Session pads launch or stop
(stop when the pad is the playing clip); quantize buttons launch the cursor row; lower-row
buttons select the cursor device; New (Note mode) adds a clip in the next free row. Note
pads toggle notes in the cursor's Euclid lead clip (pad note = 36 + col + 5*row). Track 1-3
encoders edit pulses/steps/rate; Swing encoder edits clip swing (stored, not yet applied).
SimpleEngine launches immediately (no quantize); IsobarEngine honors quantize.
Work:
- Session: pad grid = clips (column = device, row = clip). Pad press launches. Quantize
  buttons (`BUTTON_1_32T` ... `BUTTON_1_4`) launch a whole row. Stop per device.
- Note: `BUTTON_NEW` adds a clip to the selected device in the next free row. Pads select
  notes for the Euclid clip. Encoders edit the clip's parameters.
- Lower-row buttons set the active device (PRD global rule).

Acceptance:
- Hardware-free test: simulated pad and button events produce the expected launch and the
  expected `DummyOutputDevice` events.
- `BUTTON_NEW` picks the next free row (PRD example: row 6 used -> new clip at row 7).
- Simulator run (`--simulator`) shows the pad grid updating on launch.

### M4 - Display layout (header, main, footer)
Status: implemented. `ui/layout.py`, `ui/text.py` (cached Pillow text masks), renderer
composes the full `DisplayModel` into BGR565. `build_display_model` fills the 8 header
cells from the active clip, 8 footer cells with active-state VU, and the selected device's
notes. Measured ~0.9 ms/frame (render + model build, macOS dev host); record the RPi
number in M14.
Work: `ui/layout.py` and `ui/text.py`. Pillow (already a push2-python dependency) renders
text into a cached glyph atlas, composed into the 960x160 BGR565 frame. Header = 8 value
boxes (20 px) with 12 px labels. Main = left 4 lines of default info (tempo, root, scale,
name), center page title, right scrolling note visualization. Footer = 8 device boxes with
VU fill, colored per device.

Acceptance:
- Golden-frame tests for a fixed `DisplayModel` (small PNG snapshots or checksums).
- Frame is diff-pushed; a static screen produces `frames_dropped` increments and no
  `transport.display` calls.
- Measured CPU per frame recorded for the RPi budget (M14).

### M5 - Arp sequencer
Work: `sequencers/arp.py`. Direction (up, down, up/down), octave 1-4, rate
(1/16..8). Pads select notes; root shows in track color, scale notes in white.

Acceptance: golden sequences for each direction and octave count; scale lock; renders in
the Note view.

### M6 - Turing machine
Status: implemented. `sequencers/turing.py`: a shift register whose outgoing bit is
reinjected, inverted with `probability` percent chance per step. 0% and 100% are both
deterministic (frozen) loops; values between evolve. The register value maps across
`octaves` and is snapped to the project scale. Params: probability, length, rate, octaves,
seed. Note view encodes probability/length/rate/octaves on Track encoders 1-4; the header
shows Prob/Len/Rate/Oct. The lane is generated deterministically from `seed`, so both
engines (static isobar lanes and SimpleEngine) play the same finite loop.
Work: `sequencers/turing.py`. Shift-register feedback with a probability knob, quantized to
the project scale (the note output is scale-locked, unlike the CV original).

Acceptance: with a fixed seed, the register sequence is reproducible; "lock" (probability 0
or 1) freezes the loop; every output note is in scale.

### M7 - Vector sequencer
Work: `sequencers/vector.py`, port of VictorVector. Its 8x8 pad layout maps directly to the
Push pads.

Acceptance: golden output for a given pad pattern and seed; the pad layout matches the
VictorVector reference, verified by a table-driven test.

### M8 - L-System sequencer
Work: `sequencers/lsystem.py`, port of flora. Isobar's `PLSystem` is a starting point but
flora's rule set and iteration model need to be checked against the source.

Acceptance: golden string-to-note sequence for each rule set and iteration count; scale lock.

### M9 - Devices, routing, virtual ports
Work:
- Per-device routing: each `Device` targets one `DeviceSlot` (replaces broadcast).
- Add Device view (`BUTTON_ADD_DEVICE`), lists available ports, device color picker.
- Virtual ports for generic devices (`mido.open_output(name, virtual=True)` on macOS and
  Linux), with a fallback error message if the backend does not support it.
- Hot-plug keeps assignment by port name.

Acceptance:
- Output test: each device's notes arrive only on its own port (loopback or
  `DummyOutputDevice` per slot).
- Hot-plug: unplug and replug a port; the device resumes with no restart.
- A generic device appears as a port selectable by a DAW on macOS.

### M10 - Views and paging
Work: the remaining views from the PRD on the view registry:
- Mixer (`BUTTON_MIX`): per-device CC7, master encoder = CC7 to all.
- Clip View (`BUTTON_CLIP`), Device View (`BUTTON_DEVICE`).
- Setup (`BUTTON_SETUP`) and Scale (`BUTTON_SCALE`; encoder 1 = root, encoder 2 = scale).
- Paging via `BUTTON_PAGE_LEFT/RIGHT` and the master encoder, plus hold-vs-toggle for
  MIX/CLIP/DEVICE (long press = hold).

Acceptance: each view's encoder-to-parameter map is table-tested. Long-press hold releases
back to the previous view. Scale change re-quantizes all clips without a stuck note.

### M11 - Tempo and transport polish
Work: `ENCODER_TEMPO` (1 BPM, 0.1 BPM with shift), `BUTTON_TAP_TEMPO`, `BUTTON_PLAY` /
`BUTTON_STOP` semantics, `BUTTON_SHIFT` gating. Color states per PRD (play = green,
record = red, mute = blue, solo = yellow, lower row = track color).

Acceptance: tempo changes are exact to 0.1 BPM; tap tempo averages the last 4 taps;
button colors match the PRD state table (golden test).

### M12 - Device CC mappings (independent data lane)
Work: `tools/convert_midi_guide.py` reads a local Pencil Research checkout and writes
`pushgen/data/midi_guide/<device>.json` for the devices the user assigns. Add a NOTICE file
with CC-BY-SA-4.0 attribution. Encoders in Device View send the mapped CCs.

Acceptance: converter is idempotent (second run gives byte-identical output). A device with
no mapping shows generic CC numbers. Runtime does not touch the network or the CSV.

### M13 - Persistence (deferred; not an M14 gate)

Status: deferred. This milestone is not required for hardware acceptance and is not a predecessor
to M14 or M15. If persistence is approved later, resume the scope below as a separate product
milestone; keep M14 based on the in-memory default project.

Work (when scheduled): versioned JSON project file, settings file (`BUTTON_SETUP` "open last
project or blank"), and a blank-project default on first run. Migrate the in-memory model to
the saved schema.

Acceptance (when scheduled): save -> load round-trip is identical for a full 8-device project.
Corrupt file falls back to a blank project and logs a warning. A missing settings file is
created with defaults.

### M14 - Hardware and RPi acceptance

Status: entry gate complete on the macOS development host (`26be3bc`); preflight benchmark and
environment record are in `acceptance/m14/`. Phase 1 has passed input, display-path,
port-exclusion, hot-plug recovery, and per-device routing with IAC loopback timing/loss checks.
Phase 2 is in progress on a Pi 4: the benchmark and post-D14 live run show 0 missed ticks, and
the display USB write is on a worker (D14). An eight-slot run through a powered hub bound all
intended outputs with 0 MIDI errors, but had 1 missed tick and a USB disturbance (both hardware
ports reopened, one display endpoint drop). Slots now match a stable ALSA port key so a
client-number change cannot remap them. Remaining: a 65 s retest for 0 missed ticks and stable
slot keys, hub supply rating, and a hardware-level timing trace. M14 is not passed.

**Entry gate (complete before connecting the Push):**
- `uv sync --locked` succeeds from a clean environment; `tests/test_isobar_api.py` confirms
  PyPI `isobar==0.2.1` (not the GitHub build).
- `uv run python -m pytest -q`, `uv run ruff check .`, and `uv run pushgen --dry-run` all pass.
- Run `uv run python -m pushgen.bench --seconds 60 --edit-every 30 --json m14-preflight.json`
  on the development host. Preserve the JSON as the non-hardware reference for tick
  lateness, refresh cost, frame/LED counts and note output.
- Select and record the Pi model, OS/Python version, powered-hub topology and connected
  MIDI devices. `M14` results are not comparable without this environment record.

**Phase 1 — macOS hardware smoke test:** run `architecture.md` §12 with a real Push 2 and
external devices. Confirm pad/button/encoder events, BGR565 output, port identity, add/remove
recovery, and no auto-assignment to either Push MIDI port. Save the port list and test notes.

**Phase 2 — Raspberry Pi acceptance:** repeat the hardware checklist and run both the same
60 s hardware-free benchmark workload and the live application with profiling enabled:

```sh
uv run python -m pushgen.bench --seconds 60 --edit-every 30 --json m14-rpi-bench.json
uv run pushgen --profile-json m14-rpi-live.json  # Ctrl-C after at least 60 s of playback
```

Record benchmark JSON, live app/display frame rate, owner-loop tick lateness/missed ticks,
render and Push dispatch durations, note counts, MIDI errors, and open/close events. Use an
external MIDI loopback/monitor to verify scheduled note timing and loss; the app profile's tick
lateness is owner-loop timing, not an external clock trace. Keep eight devices active through a
hot-plug interval: unchanged ports must not close/reopen or change slots. If an acceptance check
fails, fix and repeat the affected phase; do not proceed to M15.

**Acceptance:**
- Pad, button, and encoder events verified on hardware.
- Frame rate and scheduler jitter recorded on the RPi; the RPi numbers, not macOS, are the bar.
- Eight-port output with all devices active has no dropped ticks/notes and no unexpected
  port remapping or periodic port churn.
- `m14-preflight.json`, RPi benchmark JSON, hardware environment details, and the result are
  retained with the release/acceptance record.

### M15 - Decommission and remove SimpleEngine (requires M14 PASS)

**Purpose:** remove the non-PRD legacy scheduler only after the isobar production engine has
passed hardware and Raspberry Pi acceptance. `SimpleEngine` is not a production fallback
(its launches are not quantized); keeping it beyond this gate duplicates scheduler behavior
and increases maintenance surface. `EngineAdapter` remains the conductor/engine seam.

Work:
- Remove `--engine simple` and the SimpleEngine branch from `app.build_engine`; make the
  isobar engine the only selectable engine, or remove the redundant selector entirely.
- Delete `pushgen/engine/simple_engine.py` and `tests/test_engine_simple.py`.
- Remove `StepAdvanced` from `core/events.py` and the conductor handler if the repository
  search confirms SimpleEngine was its sole producer. Move any useful playhead assertions to
  deterministic Isobar clock tests; keep test behavior, not implementation-specific tests.
- Migrate any remaining tests that instantiate SimpleEngine only as a conductor fake to
  `tests/fakes.RecordingEngine`; do not add a second test scheduler.
- Remove stale SimpleEngine mentions from README/AGENTS, CLI help and benchmark notes.

Acceptance:
- `grep -R SimpleEngine pushgen tests` has no remaining runtime/test references other than
  the M15 migration note in the plan; `--engine simple` is no longer advertised or accepted.
- `uv run python -m pytest -q`, `uv run ruff check .`, `uv run pushgen --dry-run`, and the
  benchmark harness pass. Re-run the M14 hardware checklist's smoke tests to verify removal
  did not change Isobar behavior.
- Preserve `EngineAdapter` and its threadless test double; no public feature/API changes beyond
  removing the explicitly deprecated engine selector.

## 5. Parallel lanes and file ownership

After M0 (interfaces fixed) and M1 (clock gate passed), these lanes can run in separate
git worktrees, each owning the files listed. Merge in milestone order. No lane edits another
lane's files.

| Lane | Owns (exclusive) | Runs after | Can overlap with |
|---|---|---|---|
| A. Sequencers | `pushgen/sequencers/<type>.py` plus its `config.py` block and `tests/test_seq_<type>.py` | M2 defines euclid as the reference | every other sequencer type (M5, M6, M7, M8 all parallel) |
| B. Display | `pushgen/ui/layout.py`, `ui/text.py`, `ui/render.py`, `tests/test_render*.py` | M0 `DisplayModel` contract | A, C, D |
| C. MIDI routing and virtual ports | `pushgen/midi/*`, `tests/test_output*.py` | M0 | A, B, D |
| D. CC mapping data | `tools/convert_midi_guide.py`, `pushgen/data/midi_guide/*`, `tests/test_midi_guide.py` | none (independent) | everything |
| E. Views | one file per view in `pushgen/core/views/`, `ui/input.py` routes for that view, one test file per view | M0 view registry | A, B, C, D; a single lane owns `ui/input.py` edits |
| F. Persistence | `pushgen/core/persist.py`, `tests/test_persist.py` | M10 (schema frozen) | nothing else before M13 |

Coordination rules:
- `config.py`: M0 pre-declares a block per lane. After that, each lane edits only its block.
- `core/state.py` and the `Sequencer` interface: frozen after M0. Changes need a
  coordinator decision and a reply to every lane.
- `ui/input.py`: one owner at a time (lane E). Other lanes add intents only through
  `core/events.py`, which is coordinated the same way.
- Shared test doubles and deterministic timing helpers live in `tests/fakes.py`; add only small
  helpers that are genuinely shared and do not introduce a general fixture framework.

## 6. Risks and mitigations

- R1 isobar quantized launch: **resolved by the M1 PASS (D11)**. Named-track replacement and
  quantized rest updates are covered by `tests/test_isobar_clock_spike.py`,
  `tests/test_engine_isobar.py`, and `tests/test_isobar_policy.py`. The only supported
  dependency is the locked PyPI release; `tests/test_isobar_api.py` catches GitHub builds that
  report the same version with a renamed Timeline state attribute.
- R2 Turing and L-System seeded output: implemented in M6/M8 and pinned by golden/equivalence
  tests. `tests/test_refactor_equivalence.py` preserves the list-register RNG order, bounded
  rewrite prefix, and lazy angle draw stream.
- R3 Pi CPU budget with Pillow text and 8 ports. Mitigations: cached text masks, BGR565 diff
  redraw, 30 FPS cap, Pillow 13 lock, structural golden plus tolerant text mask, and the M14
  hardware-free/live profile runs. RPi measurements, not macOS, remain the acceptance bar.
- R4 Device-scope routing: **implemented in M9**. Per-device slot routing, Push-port auto-
  exclusion, stable hot-plug bindings, and eight-port behavior have hardware-free tests; M14
  validates the actual loopback/hardware path.
- R5 CC-BY-SA data in the repo. Mitigation: NOTICE file and converter; legal review of share-
  alike scope is the user's call, not this plan's.
- R6 Mixer CC7 semantics are an assumption (§2). If wrong, only M10 changes. Swing binding is
  verified against push2-python constants.

## 7. Validation (every milestone)

- Clean-environment entry check: `uv sync --locked`.
- Every milestone: `uv run python -m pytest -q`, `uv run ruff check .`, and
  `uv run pushgen --dry-run`.
- Hardware-free tests use `NullTransport` and `DummyOutputDevice` only.
- Simulator run for any UI milestone (M3, M4, M10, M11).
- Hardware and RPi checks only at M9 and M14.
- Each milestone's acceptance list is the definition of done. A milestone that fails its
  gate stops the dependent milestones until a decision is recorded.
