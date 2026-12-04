# M14 hardware and Raspberry Pi acceptance record

Status: **entry gate complete; Phase 1 mostly complete; Phase 2 mostly complete.** This is not
an M14 PASS yet. Phase 1 has passed input, display-path, Push-port exclusion, hot-plug
recovery, and per-device routing with IAC loopback timing and loss checks. Phase 2 has the Pi
benchmark, pre-fix live runs, and a post-D14 live run with 0 missed ticks. Two 64 s eight-slot
runs through a powered hub both kept eight stable slot keys; the hot-plug run reopened only
Plinky but lost NTS-1 note-offs and froze Push input. All-notes-off on port change and a
Push MIDI reconnect path are implemented and need a retest; the quiet baseline also had one
missed tick to locate. Remaining items are listed below.

Source of truth: `.kilo/plans/1795909473723-pushgen-feature-plan.md` (M14) and
`.kilo/plans/architecture.md` section 12.

## Environment record

### Development host (macOS preflight)

| Item | Value |
|---|---|
| Recorded | 2026-11-30 |
| Git commit | `26be3bc` (`kilo/sore-girdle`) |
| Hardware | Apple silicon, arm64 |
| OS | macOS 15.8.2 (24H232) |
| Python | 3.12.6 |
| Dependency state | `uv sync --locked` in a fresh `.venv` |
| isobar | 0.2.1 (PyPI release; `tests/test_isobar_api.py` passes) |
| Pillow | 13.0.0 |
| push2-python | `push2-python @ git+https://github.com/ffont/push2-python` (explicit dep in pyproject.toml) |
| MIDI outputs visible | `Keybow`, `Ableton Push 2 Live Port`, `Ableton Push 2 User Port`, `UltraLite-mk4-L MIDI Out`, `NTS-1 digital kit SOUND` |
| Push 2 | connected and powered on for Phase 1 (USB VID 0x2982, PID 0x1967) |

### Phase 1 MIDI topology (2026-12-01)

Hardware: Push 2, Keybow, Plinky (PlinkySynth MIDI), UltraLite-mk4-L, NTS-1 digital kit.
Software: Surge XT, Pigments, and Dexed, each selecting its own IAC Driver bus as MIDI input.
The app sees seven non-Push outputs and two Push ports (excluded from auto-assignment).

### Raspberry Pi target

| Item | Value |
|---|---|
| Pi model | Raspberry Pi 4 Model B Rev 1.4 |
| OS / kernel | Debian GNU/Linux 13 (trixie); `6.18.65+rpt-rpi-v8` aarch64, built 2026-11-27 |
| Python | 3.13.5 |
| python-rtmidi | 1.5.8 built from source against `libasound2-dev` (no 3.13 wheel) |
| Powered hub topology | powered USB hub between all devices and the Pi |
| Connected MIDI devices | Push 2, NTS-1 digital kit, PlinkySynth MIDI |
| Push 2 / USB power arrangement | all devices through the powered hub (hub model and supply rating not recorded) |

The plan requires the hub topology and power arrangement before the Phase 2 result is final.

## Entry gate

All commands ran on the development host on 2026-11-30 against `26be3bc`.

| Check | Command | Result |
|---|---|---|
| Locked environment | `uv sync --locked` | pass (fresh `.venv`, 32 packages) |
| Tests | `uv run python -m pytest -q` | pass: 226 passed, 1 skipped, 1032 subtests |
| Lint | `uv run ruff check .` | pass |
| Dry run | `uv run pushgen --dry-run` | pass: 11 events, 5 note_on |
| isobar API guard | included in pytest | pass |

## Non-hardware reference benchmark

Command:

```sh
uv run python -m pushgen.bench --seconds 60 --edit-every 30 \
  --json acceptance/m14/m14-preflight.json
```

Result (`m14-preflight.json` holds the full machine-readable report):

| Metric | Value |
|---|---|
| Duration / ticks | 60 s / 1800 ticks (30 fps) |
| Missed owner-loop ticks | 0 |
| Tick lateness (ms) | mean 2.92, p50 3.39, p95 5.02, p99 5.04, max 5.08 |
| `refresh()` (ms) | mean 0.30, p95 1.20, p99 1.35, max 2.42 |
| Render (ms) | mean 1.06, p95 1.25, p99 1.42, max 11.42 |
| Display dispatch (ms) | mean 0.0003, p99 0.0005, max 0.001 |
| Frames pushed / dropped | 480 / 0 |
| Pad / button LED writes | 64 / 57 |
| MIDI messages | 4492 (2139 note_on, 2097 note_off, 256 CC) |
| MIDI errors | 0 |
| Port opens / closes during run | 0 / 0 (8 slots opened before the run) |
| Hot-plug scans | 31, with no port churn |

This is the comparison baseline for the Raspberry Pi benchmark, not an RPi acceptance result.

## Phase 1: macOS hardware smoke test (in progress)

Push 2 was connected and powered on. The first MIDI listing with the Push attached:

```
0  Keybow
1  Ableton Push 2 Live Port
2  Ableton Push 2 User Port
3  UltraLite-mk4-L MIDI Out
4  NTS-1 digital kit SOUND
```

The app matched only the external ports; both Ableton Push ports were excluded from
device-slot auto-assignment.

### Manual input run

The user exercised velocity pads, one lower-row button, and encoders (Track 1 and Swing) for
about 90 s during a live run. Input counts were captured by wrapping `InputRouter`; the app
profile is `m14-macos-manual.json` and the counts are `m14-macos-inputs.json`.

| Observation | Result |
|---|---|
| Pad press / release events | 8 / 8 |
| Button press / release events | 1 / 1 |
| Encoder rotation events | 339 |
| Events drained by the owner loop | 357 |
| Owner-loop missed ticks | 0 of 2656 |
| Pad / button LED writes | 46 / 2 |
| Frames pushed / dropped | 362 / 351 |
| Render / display dispatch (ms) | mean 1.07 / 14.46, p99 1.79 / 15.22 |
| MIDI notes | 354 note_on / 353 note_off at stop |
| Stuck notes at shutdown | none; all-notes-off added 1 note_off + 64 CC |
| MIDI errors | 0 |

The frame rate is the playhead/diff update cadence (about 8 fps at 120 BPM), not the 30 fps
owner-loop tick rate. Every tick ran; no display frame was required when nothing changed.

### Hot-plug run

During a 35.7 s run with three external slots assigned, the user unplugged one external MIDI
device for about 3 s and replugged it. Profile: `m14-macos-hotplug.json`.

| Observation | Result |
|---|---|
| Hot-plug scans | 17 |
| Slot opens / closes during run | 1 / 1 (the disconnected port only) |
| Assigned / open slots at stop | 3 / 3 |
| Open / send errors | 0 / 0 |
| Missed owner-loop ticks | 0 of 1072 |
| Notes | 143 note_on / 143 note_off, plus all-notes-off |

The slot count and assignment recovered without an app restart, and unchanged ports were not
closed or reopened.

### Routing run: IAC loopback with all eight devices playing

The default project plays only device 1, so routing for devices 2-8 was never exercised. The
harness `acceptance/m14/all_devices_run.py` starts a row-0 Euclid clip on every device and then
runs the production `pushgen.app.main` path (real transport, MIDI manager, engine, and owner
loop). `acceptance/m14/loopback_monitor.py` listens on the three IAC Driver buses that the
synths select as input. The monitor was started first with an 80 s window; the app ran 60 s.

```sh
uv run python acceptance/m14/loopback_monitor.py --seconds 80 \
  --json acceptance/m14/m14-macos-routing-monitor.json
uv run python acceptance/m14/all_devices_run.py --seconds 60 \
  --profile-json acceptance/m14/m14-macos-routing-profile.json
```

Slot map at run time. Each project device sends on MIDI channel `n` for `Device n`, and binds
to the slot whose index equals its port.

| Slot | Port | Project device | MIDI channel | Observable by monitor |
|---|---|---|---|---|
| 0 | Keybow | Device 1 | 1 | no (hardware) |
| 1 | PlinkySynth MIDI | Device 2 | 2 | no (hardware) |
| 2 | IAC Driver Surge | Device 3 | 3 | yes |
| 3 | IAC Driver Pigments | Device 4 | 4 | yes |
| 4 | IAC Driver Dexed | Device 5 | 5 | yes |
| 5 | UltraLite-mk4-L MIDI Out | Device 6 | 6 | no (hardware) |
| 6 | NTS-1 digital kit SOUND | Device 7 | 7 | no (hardware) |
| 7 | none | Device 8 | 8 | silent (no port bound) |

The app binds project devices to host ports in enumeration order; the IAC synth buses landed on
Devices 3-5 because of that order. Ableton Push ports were not bound.

| Check | Result |
|---|---|
| App run | 59.75 s, 1793 ticks, 0 missed ticks, 0 frames dropped |
| Port churn | 0 opens and 0 closes during the run; 29 hot-plug scans; 0 send errors |
| Sent per bound slot | 239 note_on, 239 note_off, 510 messages on each of slots 0-6 |
| Received on IAC buses | Surge 239 / 239, Pigments 239 / 239, Dexed 239 / 239 (note_on / note_off), equal to slot sends |
| Channel exclusivity | each IAC bus carried exactly one channel: Surge 3, Pigments 4, Dexed 5 |
| Stuck notes | 0 sounding on any IAC bus after shutdown |
| Onset spacing (expected 250 ms) | min 249.70, p50 249.99, max 250.25 ms |
| Grid error vs 125 ms grid | p50 0.9, p95 1.5, max 1.6 ms; phase moved from 0 to -1.5 ms across the run |
| Owner-loop tick lateness (ms) | p50 3.30, p95 5.01, max 5.18 |
| `refresh()` (ms) | p50 0.01, p95 15.38, max 16.11 (frame ticks include the USB display push) |

Interpretation:

- Routing: each IAC bus received only its own device's channel, and the received counts equal
  the app's per-slot sends. This verifies the device-to-slot mapping for three ports.
- Loss and timing are measured on the CoreMIDI loopback with arrival times taken in the monitor's
  callback. This is software loopback, not a hardware trace.
- The phase drift of about 1.5 ms over 60 s is roughly 25 ppm of tempo error. It is inaudible here;
  record it for comparison on the Pi.
- Audible output from each synth was not checked by pushgen; it depends on the synth's own input
  selection.

Result files: `m14-macos-routing-profile.json` (app and per-slot counters) and
`m14-macos-routing-monitor.json` (per-bus arrivals and timing).

### Residual Phase 1 checks

- [x] Pad, button, and encoder events arrive on hardware.
- [x] BGR565 display frames are pushed over the live Push transport without errors.
- [x] Push Live/User ports excluded from auto-assignment (rechecked with the IAC buses present).
- [x] Unplug/replug recovery without restart and without churn on unchanged ports.
- [x] Per-device routing for the three IAC synth ports (one channel per bus; counts equal sends).
- [ ] Per-device routing for the four hardware ports (Keybow, PlinkySynth, UltraLite, NTS-1).
      Slot send counts match, but arrival needs a loopback or monitor on each hardware output.
- [ ] Eight distinct live outputs. Only seven non-Push ports exist, so Device 8 has no port and
      stays silent. Add an eighth IAC bus, assign it to Device 8, and re-run
      `all_devices_run.py` with the monitor.
- [ ] Eight devices active through a hot-plug interval. Needs the eighth port and a hot-plug
      event during the run (for example, toggling "Device is online" on one IAC bus in Audio MIDI
      Setup and watching the slot close and reopen with no churn on the others).
- [x] Software-loopback timing and loss check on the IAC ports: no loss, no stuck notes, onset
      spacing and grid error recorded. A hardware-level trace is still absent.
- [ ] Visual confirmation of colors/labels/tearing on the physical display (frame path was
      exercised, but appearance was not separately recorded).

## Phase 2: Raspberry Pi acceptance (in progress)

### Pi benchmark (hardware-free)

`m14-rpi-bench.json`, 60 s on the Pi 4 with the real isobar engine, renderer, and fake mido
ports:

| Metric | Pi 4 | macOS preflight |
|---|---|---|
| Missed ticks | 0 of 1800 | 0 of 1800 |
| Tick lateness (ms) | mean 0.13, p99 0.86, max 1.35 | mean 2.92, p95 5.02 |
| `refresh()` (ms) | mean 3.52, p95 13.27, p99 14.09 | mean 0.30, p95 1.20 |
| Render (ms) | mean 11.44, p95 13.51, p99 14.68, max 83.94 | mean 1.06, p95 1.25 |
| Display dispatch (ms) | mean 0.002 (null transport) | mean 0.0003 (null transport) |
| Frames pushed | 539 | 480 |
| MIDI messages / errors | 4470 / 0 | 4492 / 0 |
| Port opens / closes during run | 0 / 0 | 0 / 0 |

The Pi render is about 11x the macOS render, but it still fits the 33 ms tick with no misses
when the display is a no-op. The live overrun is therefore the Push USB display write.

### Live runs before the display-worker change

Two live runs on the Pi with Push 2, NTS-1, and Plinky:

| Metric | `m14-rpi-live.json` (57.1 s) | `m14-rpi-routing.json` (45.4 s) |
|---|---|---|
| Missed ticks | 49 of 1711 | 53 of 1353 |
| Tick lateness (ms) | mean 0.08, p99 0.17, max 3.57 | mean 0.11, p99 0.67, max 5.13 |
| Render (ms) | mean 9.72, p95 13.76, p99 14.95 | mean 10.01, p95 15.56, p99 23.23 |
| Display push (ms) | mean 17.50, p95 20.17, p99 21.06 | mean 16.62, p95 19.66, p99 28.96 |
| `refresh()` (ms) | mean 7.66, p95 32.25, max 44.16 | mean 7.81, p95 32.05, max 56.31 |
| Frames pushed / dropped | 454 / 54 | 389 / 5 |
| MIDI send errors | 0 | 0 |
| Hot-plug | Plinky close + reopen, recovered | Plinky close + reopen, recovered |

The first run also left the Plinky port open after shutdown (`open_slots: 1`). `close()` now
releases every slot even when one close fails; the routing run confirms `open_slots: 0`.

The routing run had both hardware devices playing. Plinky (slot 0) sent 142 note_on / 141
note_off and NTS-1 (slot 1) sent 168 note_on / 161 note_off, with no send errors. This
exercises per-device routing on both hardware ports, but arrival was not monitored.

### Display worker change

A live Push frame costs about 27 ms on the Pi (render plus USB display write) against a 33 ms
tick. The display USB write now runs on a single-slot worker thread (`DisplayPump` in
`pushgen/transport.py`) while pads, buttons, encoders, and state stay on the owner thread. The
worker keeps only the newest frame, so a slow send coalesces frames instead of building a
backlog. The owner thread's `display` call now only enqueues.

Profile additions: `display_worker_ms`, `display_worker_sent`, `display_worker_coalesced`,
`display_worker_errors`. `display_push_ms` now measures the owner-thread enqueue, not the USB
write. A short macOS live run after the change reported 0 missed ticks, 129 enqueues, 130
worker sends, 0 coalesced, 0 errors.

This changes the concurrency rule: the display USB endpoint is owned by the worker, while all
other Push calls remain on the owner thread. See decision D14 in `architecture.md`.

### Post-D14 live run (Pi 4)

`m14-rpi-live.json`, 71.2 s with Push 2, NTS-1, and Plinky connected, profile plus live input
exercised by the user:

| Metric | Result |
|---|---|
| Missed ticks | **0 of 2135** |
| Tick lateness (ms) | mean 0.08, p99 0.16, max 0.59 |
| `refresh()` (ms) | mean 3.35, p95 14.50, p99 16.25, max 23.04 |
| Render (ms) | mean 12.09, p95 14.57, p99 16.31, max 19.39 |
| Owner enqueue `display_push_ms` (ms) | mean 0.066, p99 0.128 |
| Display worker send (ms) | mean 18.04, p95 19.60, p99 22.33, max 73.81 |
| Frames queued / worker sent / coalesced | 532 / 533 / 0 |
| Display worker errors | 0 |
| Input events / pad / button LED writes | 364 / 267 / 16 |
| MIDI errors | 0 |
| Port opens / closes during run | 0 / 0 |
| Open slots after shutdown | 0 |

The 18 ms USB display write no longer affects the owner tick. This meets the Pi no-dropped-tick
criterion for the live workload. NTS-1 sent no notes in this run because the default project
plays only Device 1 (Plinky); the earlier routing run covers both devices.

ALSA's `Midi Through` port is now excluded from auto-assignment, like the Push ports, so a
default project on Linux does not waste a device slot on the kernel loopback port.

### Eight-slot runs with ALSA virtual MIDI

`snd-virmidi` exposes four ports on one card. `all_devices_run.py` filled the remaining slots
with app virtual ports, giving eight intended outputs:

`NTS-1`, `Plinky`, `VirMIDI 6-0..6-3`, `PushGen 7`, `PushGen 8`.

Two 64 s runs through the powered hub, one quiet and one with a Plinky unplug/replug:

| Metric | Baseline (no unplug) | Hot-plug |
|---|---|---|
| Profile | `m14-rpi-eight-baseline.json` | `m14-rpi-eight.json` |
| Bound / open slots | 8 / 8 | 8 / 8 |
| Slot keys stable start to stop | yes | yes |
| Missed ticks | **1 of 1924** | 0 of 1924 |
| Tick lateness (ms) | mean 0.12, p99 0.43 | mean 0.13, p99 0.80 |
| Render (ms) | mean 10.93, max 19.11 | mean 10.82, max 21.00 |
| Display worker send (ms) | mean 17.19, max 69.52 | mean 16.29, max 67.76 |
| Display endpoint drops / reconnects | 0 / 1 (startup) | 1 / 2 |
| Port opens / closes during run | 0 / 0 | 1 / 1 (Plinky only) |
| MIDI send errors | 0 | 0 |
| Open slots after shutdown | 0 | 0 |

The stable-key fix works: both runs kept identical slot keys, and the hot-plug run reopened only
Plinky. NTS-1 was audibly playing Device 1's sequence in these runs, confirming hardware routing.

Two faults remain from the hot-plug run:

- **NTS-1 stuck note.** Its counts ended at 257 note_on / 254 note_off before shutdown, with two
  notes still active; the user heard a sustained note while the app kept running. The USB
  disturbance lost note-offs on a port that did not itself reopen.
- **Push UI froze.** The display endpoint dropped, and push2-python does not reconnect a stale
  MIDI input port after an active-sensing disconnect. Pad/button input did not resume.

Fixes now in the worktree:

- After any port open/close during a hot-plug scan, the owner thread sends all-notes-off through
  the engine output, clearing stuck notes on every slot.
- `PushTransport.poll()` runs on the owner thread each tick. On `ACTION_MIDI_DISCONNECTED` it
  closes and reopens Push MIDI in/out (retrying once per second) and forces a full LED refresh.
- The profile records `hotplug_scan_ms` and `missed_tick_indices`; the baseline miss was not
  accompanied by a render spike, so the scan duration should identify whether ALSA enumeration
  blocked the tick.
- The profile still records display endpoint drops/reconnects and now `push_midi_reconnects`.

Repeat both runs after pulling these changes:

```sh
uv run python acceptance/m14/all_devices_run.py --seconds 65 \
  --profile-json m14-rpi-eight-baseline.json
uv run python acceptance/m14/all_devices_run.py --seconds 65 \
  --profile-json m14-rpi-eight.json
```

Expected baseline: 0 missed ticks, no `hotplug_scan_ms` spike, no endpoint drops. Expected
hot-plug: only Plinky churn, no stuck notes, Push input resumes, identical slot keys, 0 missed
ticks.

### Residual Phase 2 checks

- [x] Pi benchmark recorded (`m14-rpi-bench.json`).
- [x] Live Push input, display path, MIDI output, and hot-plug recorded on the Pi.
- [x] Plinky and NTS-1 both routed while a hot-plug event occurred.
- [x] Post-D14 live re-run: 0 missed ticks and 0 display-worker errors.
- [x] Pi kernel string and powered-hub topology recorded; hub model and supply rating not
      recorded.
- [ ] Eight distinct intended live outputs. Both runs bound all eight with stable keys; retest
      for 0 missed ticks and no USB drops.
- [ ] Eight intended devices active through a 60 s hot-plug interval on the Pi.
- [ ] Hot-plug leaves no stuck notes and Push MIDI input recovers. Retest the new all-notes-off
      and `poll()` reconnect paths.
- [ ] Display clearing / USB endpoint drops. Retest on the powered hub and record
      `display_worker_endpoint_drops` / `push_midi_reconnects`.
- [ ] Baseline 1 missed tick. Retest with `hotplug_scan_ms` and `missed_tick_indices` to locate
      the stall.
- [ ] Hardware-level timing trace (the software IAC loopback timing above is macOS only).
- [ ] Visual confirmation of the Pi display appearance.

## Phase 2 checklist: Raspberry Pi acceptance (in progress)

- [x] Repeat the Phase 1 input, display-path, MIDI-output, and hot-plug checks on the Pi.
- [x] `uv run python -m pushgen.bench --seconds 60 --edit-every 30 --json m14-rpi-bench.json`
- [x] Re-run the live profile after the display-worker change: 0 missed ticks.
- [ ] Keep eight intended devices active for 60 s through a hot-plug interval; confirm no
      remapping or port churn.
- [ ] Confirm display endpoint drops stay zero and the isobar overflow warning does not recur
      (powered hub, then re-run).
- [x] Compare the post-fix live run against `m14-rpi-bench.json`; both have 0 missed ticks.
- [ ] If a check fails, fix and repeat the affected phase before M15.

## Acceptance decision

Pending the eight-output/hot-plug check, the USB supply rating, the hardware timing trace, and
display appearance. M15 must not start until this section records PASS with the Pi environment
and benchmark artifacts above.
