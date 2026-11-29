# Plan: Implement Push Generative (PRD) incrementally

Source of truth for features: `/Users/jason/workspace/PushGenerative/product_requirements.md`.
Structure and decisions: `.kilo/plans/architecture.md` (D1-D10). This plan supersedes the
"feature set TBD" and "persistence deferred" notes in `AGENTS.md` and `architecture.md`;
update those files in M0 so agents stop reading the old status.

## 1. Decisions (resolved in planning)

| # | Decision | Consequence |
|---|---|---|
| P1 | Data model = PRD: `Device` (one per column, 8 max) owns `Clip`s on a (col,row) grid; `Clip` has a `Sequencer` type and params. | Replaces `Track`/`Step` in `core/state.py`. Step grid becomes one sequencer's editor (Euclidean). |
| P2 | Clip playback scope = one active clip **per device**. | Launching stops only that device's clip at its loop boundary. Devices play in parallel. |
| P3 | Generic devices get **virtual MIDI output ports** created by the app (macOS CoreMIDI, Linux ALSA). Matched hardware devices attach to existing ports. | Own milestone (M9). Not supported on Windows (not a target). |
| P4 | Persistence (projects + settings file) lands **last** (M13). | Until then, state is in memory and the app always starts with the default project. |
| P5 | Sequencer rollout: Euclidean -> Arp -> Turing -> Vector -> L-System. | Euclidean is the first end-to-end slice. |
| P6 | Sequencer logic is written **as isobar patterns**. | Clock-boundary behavior depends on isobar; M1 is a go/no-go spike before anything builds on it (see §4, R1). |
| P7 | Device CC mappings: a converter script vendors a filtered subset of Pencil Research CSVs into JSON in the repo with CC-BY-SA-4.0 attribution. Runtime loads only the JSON. | Independent data lane (M12). |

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

## 3. Current scaffold: what changes

- Reuse as-is: `core/events.py` (queue), `transport.py`, `midi/output.py` (slots, hot-plug,
  fan-out core), `ui/render.py` diff contract, owner-thread loop in `app.py`.
- Rewrite: `core/state.py` (Device/Clip/Project), `core/conductor.py` (becomes a dispatcher
  over per-view handlers), `ui/modes.py` (modes become views with a stack), `ui/input.py`
  (unchanged pattern, more intents), `engine/*` (per-sequencer patterns, quantized launch).
- Bugs to fix in M0 (verified by reading the code):
  - `Conductor.colors()` and `on_pad` loop only steps 0-7, but `NUM_STEPS = 16`. Steps 8-15
    play but are never visible or editable.
  - `IsobarEngine` schedules 0.25-beat events but derives the playhead as
    `int(timeline.current_time) % 16`. That does not match a 16-step loop of 4 beats. Verify
    isobar's `current_time` units, then define one step/tick unit in `config.py`
    (`SimpleEngine` uses 16ths).

## 4. Milestones

Each milestone has a gate. Do not start a milestone until its predecessors pass.
Lanes in §5 show what can run in parallel.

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

Gate:
- PASS: isobar handles per-device clips, quantized launch via named quantized updates, and a
  defined stop-at-boundary call. Record the chosen calls in `architecture.md`.
- FAIL: write an ADR in `architecture.md` that replaces isobar as the clock with the
  `SimpleEngine` scheduler (engine-owned clock, isobar patterns generate events per tick).
  The sequencer interface from M0 does not change. Re-plan M2-M8 only if the interface breaks.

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
Status: implemented. `sequencers/arp.py` expands the selected notes across octaves,
orders them by direction, snaps every emitted note to the project scale, and emits one
lane on the device channel at the clip rate. Note View selects pads and edits direction,
octaves, and rate; the display header shows arp params.
Work: `sequencers/arp.py`. Direction (up, down, up/down), octave 1-4, rate
(1/16..8). Pads select notes; root shows in track color, scale notes in white.

Acceptance: golden sequences for each direction and octave count; scale lock; renders in
the Note view.

### M6 - Turing machine
Work: `sequencers/turing.py`. Shift-register feedback with a probability knob, quantized to
the project scale (the note output is scale-locked, unlike the CV original).

Acceptance: with a fixed seed, the register sequence is reproducible; "lock" (probability 0
or 1) freezes the loop; every output note is in scale.

### M7 - Vector sequencer
Status: implemented. `sequencers/vector.py` walks the 5x5 VictorVector grid on 16ths,
moves by each cell's clock/move vectors, captures a fixed lane, and snaps output to the
project scale. The 5x5 cells map to Push pads (col, row) 2..6.
Work: `sequencers/vector.py`, port of VictorVector. Its 8x8 pad layout maps directly to the
Push pads.

Acceptance: golden output for a given pad pattern and seed; the pad layout matches the
VictorVector reference, verified by a table-driven test.

### M8 - L-System sequencer
Status: implemented. `sequencers/lsystem.py` expands flora's axiom/rules for a preset
generation, reads the sentence with flora's note model (`F`/`G`, `[`/`]`, `+`/`-`, seeded
`!`), maps note indices to a scale-locked run, and captures a fixed lane. Presets are the
default flora garden subset in `config.py`.
Work: `sequencers/lsystem.py`, port of flora. Isobar's `PLSystem` is a starting point but
flora's rule set and iteration model need to be checked against the source.

Acceptance: golden string-to-note sequence for each rule set and iteration count; scale lock.

### M9 - Devices, routing, virtual ports
Status: implemented. Each `Device` targets one `DeviceSlot`; engines resolve a
`SlotOutputDevice` with `output_for()` so isobar tracks and the simple engine send only to
that port. `MidiOutputManager` keeps assignments by port name across hot-plug and can open
a virtual port (`mido.open_output(name, virtual=True)`), reporting a slot error when the
backend does not support it. Add Device view lists host ports plus one virtual-port option;
encoder 1 scrolls, encoder 2 picks the color, and a lower-row button adds the device.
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
Status: implemented. Mode manager is a base mode (Note/Session) plus one overlay view.
Mixer/Clip/Device are sticky when tapped and momentary when held (`HOLD_SECONDS`);
Setup/Scale are plain toggles. Mixer sends CC7 per device and master CC7 to all. Clip
reuses the Euclid encoder map; Device edits channel/color; Setup edits the open-last/
blank startup setting; Scale edits root/scale and re-quantizes every device. Header pages
(PAGE_SIZE) are navigated with Page Left/Right and the master encoder (except Mixer).
Work: the remaining views from the PRD on the view registry:
- Mixer (`BUTTON_MIX`): per-device CC7, master encoder = CC7 to all.
- Clip View (`BUTTON_CLIP`), Device View (`BUTTON_DEVICE`).
- Setup (`BUTTON_SETUP`) and Scale (`BUTTON_SCALE`; encoder 1 = root, encoder 2 = scale).
- Paging via `BUTTON_PAGE_LEFT/RIGHT` and the master encoder, plus hold-vs-toggle for
  MIX/CLIP/DEVICE (long press = hold).

Acceptance: each view's encoder-to-parameter map is table-tested. Long-press hold releases
back to the previous view. Scale change re-quantizes all clips without a stuck note.

### M11 - Tempo and transport polish
Status: implemented. `ENCODER_TEMPO` steps 1 BPM, or 0.1 BPM with shift (rounded, clamped to
`MIN_TEMPO`/`MAX_TEMPO`); `ProjectState.tempo` is a float and the display uses
`format_tempo`. Tap tempo averages the last up-to-4 taps (gap > `TAP_TIMEOUT_SECONDS`
restarts). Play toggles start/stop, Stop always stops (`Conductor.playing`), Shift toggles.
`Conductor.button_colors()` maps the PRD table and is diff-pushed in `refresh`; Record/Mute/
Solo are wired as state flags (Mute toggles the cursor device; Record/Solo are visual only).
Work: `ENCODER_TEMPO` (1 BPM, 0.1 BPM with shift), `BUTTON_TAP_TEMPO`, `BUTTON_PLAY` /
`BUTTON_STOP` semantics, `BUTTON_SHIFT` gating. Color states per PRD (play = green,
record = red, mute = blue, solo = yellow, lower row = track color).

Acceptance: tempo changes are exact to 0.1 BPM; tap tempo averages the last 4 taps;
button colors match the PRD state table (golden test).

### M12 - Device CC mappings (independent data lane)
Status: implemented. `tools/convert_midi_guide.py` reads a local Pencil Research checkout
(`<Manufacturer>/<Device>.csv`) and writes deterministic, sorted
`pushgen/data/midi_guide/<slug>.json`; three devices are vendored (Moog Minitaur, Sequential
Prophet-6, KORG Wavestate) with a `NOTICE` for CC-BY-SA-4.0. `pushgen/midi/guide.py` loads
only the bundled JSON (cached, no CSV/network), matches a device by explicit `Device.mapping`
slug or by name, and falls back to generic CCs. Device View encoders 1-2 keep channel/color;
encoders 3-8 send the device's mapped CCs (or generic CC 1-6 when unmapped), tracking a
7-bit value per CC. Device CC paging beyond the first six parameters is a follow-up.
Work: `tools/convert_midi_guide.py` reads a local Pencil Research checkout and writes
`pushgen/data/midi_guide/<device>.json` for the devices the user assigns. Add a NOTICE file
with CC-BY-SA-4.0 attribution. Encoders in Device View send the mapped CCs.

Acceptance: converter is idempotent (second run gives byte-identical output). A device with
no mapping shows generic CC numbers. Runtime does not touch the network or the CSV.

### M13 - Persistence (last, per P4)
Status: implemented. `pushgen/core/persist.py` writes versioned project and settings JSON
(CC values use string keys on disk); the app loads them on start and saves on a clean exit,
and dry-run bypasses disk. Project and settings live under `$PUSHGEN_DATA_DIR`
(default `~/.config/pushgen/`).
Work: versioned JSON project file, settings file (`BUTTON_SETUP` "open last project or
blank"), and a blank-project default on first run. Migrate the in-memory model to the saved
schema.

Acceptance: save -> load round-trip is identical for a full 8-device project. Corrupt file
falls back to a blank project and logs a warning. A missing settings file is created with
defaults.

### M14 - Hardware and RPi acceptance
Work: run the checklist in `architecture.md` §12 on macOS with a real Push 2, then on the
RPi (Pi model to be chosen; powered hub recommended).

Acceptance:
- Pad, button, and encoder events verified on hardware.
- Frame rate and scheduler jitter logged on the RPi. The RPi numbers, not macOS, are the bar.
- 8-port output throughput with all devices active shows no dropped ticks.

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
- Shared test helpers (`tests/conftest.py`): owned by M0 only.

## 6. Risks and mitigations

- R1 isobar quantized launch: confirmed in isobar source (`isobar/timelines/timeline.py:592`,
  `track.py:180`). `Timeline.schedule(params, name=<device>, replace=True, quantize=N)`
  updates an existing named track, and `Track.update(quantize=...)` defers the new event
  stream to the next N-beat boundary via `Timeline._schedule_action` (private, but reached
  only through the public `update`/`schedule` path). The outgoing stream keeps playing until
  that boundary. Named replace also resets the event count and unmutes the track.
  Remaining risks, to be tested in M1: (a) stopping at a boundary has no confirmed public
  call (candidates: quantized update to a silent pattern, or `count`); (b) the current
  `IsobarEngine._rebuild()` (stop, clear, restart) cannot give quantized launch and must be
  replaced by named quantized updates; (c) notes already sounding at a swap must still be
  released (`process_note_offs`). Fallback: the M1 FAIL path below.
- R2 Turing and L-system need stateful generators inside isobar. Mitigation: custom
  `PGenerator` subclasses, tested in M6/M8 against golden sequences.
- R3 Pi CPU budget with Pillow text and 8 ports. Mitigation: glyph atlas, diff-only redraw,
  30 FPS cap, benchmark in M4 and M14.
- R4 Device-scope routing change (replaces broadcast). Mitigation: M9 gate test on a
  loopback before any view lane depends on per-device output.
- R5 CC-BY-SA data in the repo. Mitigation: NOTICE file and converter; legal review of share-
  alike scope is the user's call, not this plan's.
- R6 Mixer CC7 semantics are an assumption (§2). If wrong, only M10 changes. Swing binding is
  verified against push2-python constants.

## 7. Validation (every milestone)

- `python3 -m pytest -q`, `ruff check .`, `python3 -m pushgen.app --dry-run`.
- Hardware-free tests use `NullTransport` and `DummyOutputDevice` only.
- Simulator run for any UI milestone (M3, M4, M10, M11).
- Hardware and RPi checks only at M9 and M14.
- Each milestone's acceptance list is the definition of done. A milestone that fails its
  gate stops the dependent milestones until a decision is recorded.
