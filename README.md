# pushgen

A generative MIDI sequencer whose entire UI is an Ableton Push 2. The app runs on
macOS (development) and Linux / Raspberry Pi (deployment), owns the clock, and sends
MIDI to up to 8 USB MIDI devices. This repository currently contains the structural
scaffolding; the generative feature set is TBD.

Architecture and decisions: [`.kilo/plans/architecture.md`](.kilo/plans/architecture.md) and
[`.kilo/plans/1795841486730-architecture-scaffolding-plan.md`](.kilo/plans/1795841486730-architecture-scaffolding-plan.md).

## Install

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'

# push2-python is not on PyPI: install the local checkout (or from GitHub).
pip install -e /Users/jason/workspace/push2-python
# or: pip install git+https://github.com/ffont/push2-python
```

Override the local checkout path with `PUSHGEN_PUSH2_PATH` if it lives elsewhere.
`push2-python` needs `libusb`: `brew install libusb` on macOS, `apt install libusb-1.0-0`
on Debian/Raspberry Pi OS.

## Run

```sh
python -m pushgen.app --list-devices   # host MIDI output ports
python -m pushgen.app --dry-run        # no hardware, ~1.2s, prints event counts
python -m pushgen.app --simulator      # macOS: browser mirror + virtual MIDI
python -m pushgen.app                  # real Push 2 + up to 8 MIDI devices
python -m pushgen.app --engine isobar  # isobar (Timeline) engine instead of simple
```

Installed console script: `pushgen --dry-run`.

## Layout

```
pushgen/
  app.py            CLI wiring + owner-thread main loop
  transport.py      Push 2 transport (push2-python) / NullTransport
  core/state.py     ProjectState: 8 tracks x 16 steps
  core/events.py    thread-safe intent queue crossing the rtmidi/engine threads
  core/conductor.py UI-owner: intents -> state -> engine; diffed render/push
  engine/           EngineAdapter + simple engine + isobar engine
  midi/output.py    8-port mido fan-out, hot-plug, all-notes-off
  ui/               input intents, renderer (BGR565), modes
tests/              hardware-free unit tests
```

Concurrency rule: transport callbacks and the engine scheduler thread only enqueue
`pushgen.core.events.Event`s. Only the owner thread drains them, mutates state, calls
`push.*`, and pushes frames.

## Test / lint

```sh
pytest
ruff check .
```
