# pushgen

A generative MIDI sequencer whose entire UI is an Ableton Push 2. The app runs on
macOS (development) and Linux / Raspberry Pi (deployment), owns the clock, and sends
MIDI to up to 8 USB MIDI devices.

Architecture and decisions: [`.kilo/plans/architecture.md`](.kilo/plans/architecture.md).
Delivery plan and milestone gates: [`.kilo/plans/1795909473723-pushgen-feature-plan.md`](.kilo/plans/1795909473723-pushgen-feature-plan.md).

## Install

Requires Python 3.11 or newer (Pillow 13 requires it; Raspberry Pi OS Bookworm ships 3.11).
Dependencies are locked in `uv.lock`; use uv so your environment matches CI and the Pi.

```sh
uv sync --locked          # creates .venv with the exact locked dependencies + dev tools
```

`push2-python` is not on PyPI. Its source checkout is loaded from the default path in
`pushgen/config.py`, or set `PUSHGEN_PUSH2_PATH` to your checkout. To install the checkout
editable instead, run `uv pip install -e /path/to/push2-python`. Because the local import
bypasses package dependency resolution, the project lock includes its imported Python runtime
stack: PyUSB, Flask, Flask-SocketIO, and eventlet. The system `libusb` library is still
required: `brew install libusb` on macOS, `apt install libusb-1.0-0` on Debian and Raspberry
Pi OS.

`requirements.txt` is a generated export of `uv.lock` for systems without uv. Regenerate it
with `uv export --no-dev --no-emit-project --no-hashes --no-annotate -o requirements.txt`;
do not edit it by hand.

### isobar must be the PyPI release

The engine is written against `isobar==0.2.1` from PyPI. Do not install isobar from GitHub:
upstream master renamed `Timeline.running` and reports the same version string.
`tests/test_isobar_api.py` fails with the reinstall command if the installed copy is wrong:

```sh
uv pip install --force-reinstall --no-deps "isobar==0.2.1"
```

## Run

```sh
uv run pushgen --list-devices          # host MIDI output ports
uv run pushgen --dry-run               # no hardware, ~1.2s, prints event counts
uv run pushgen --simulator             # macOS: browser mirror + virtual MIDI
uv run pushgen                         # real Push 2 + up to 8 MIDI devices
uv run python -m pushgen.bench --seconds 10   # hardware-free owner-loop benchmark (JSON)
uv run pushgen --profile-json m14-live.json   # buffer live owner-loop/MIDI metrics until exit
```

The isobar engine is the default. `--engine simple` selects the legacy engine, which is
scheduled for removal in M15 (see the feature plan).

## Layout

```
pushgen/
  app.py            CLI wiring; owner-thread loop; ExitStack-based startup/shutdown
  bench.py          hardware-free owner-loop benchmark (M14 measurement harness)
  transport.py      Push 2 transport (push2-python) / NullTransport
  core/state.py     ProjectState: devices -> clips on a row grid
  core/events.py    thread-safe intent queue crossing the rtmidi/engine threads
  core/conductor.py UI owner: intents -> state -> engine; diffed render and LED push
  core/parameters.py clip parameter map shared by the header display and the encoders
  core/views/       one handler per mode; encoder handlers report real changes
  engine/           EngineAdapter, isobar engine (production), simple engine (until M15)
  midi/output.py    up to 8 mido ports: hot-plug, per-slot locking, all-notes-off
  sequencers/       euclid, arp, turing, lsystem (vector is a stub)
  ui/               input intents, renderer (BGR565), layout, text, modes
tests/              hardware-free unit tests; fakes.py holds the shared test doubles
```

Concurrency rule: transport callbacks and the engine thread only enqueue
`pushgen.core.events.Event`s. Only the owner thread drains them, mutates state, calls
`push.*`, and pushes frames.

## Test / lint

```sh
uv run python -m pytest -q
uv run ruff check .
```
