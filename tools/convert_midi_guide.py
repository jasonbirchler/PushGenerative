#!/usr/bin/env python3
"""Convert Pencil Research MIDI Guide CSVs into pushgen's vendored JSON (M12).

The dataset (https://github.com/pencilresearch/midi) is CC-BY-SA-4.0 and laid out as
``<Manufacturer>/<Device>.csv``. This tool reads a local checkout and writes one normalized
``pushgen/data/midi_guide/<slug>.json`` per requested device. The runtime only ever reads
the emitted JSON; it never reads this checkout or the network.

The output is deterministic (sorted keys, stable entry order) so a second run over the same
source produces byte-identical files.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

DEFAULT_SOURCE = os.environ.get("PUSHGEN_MIDI_GUIDE_PATH", "/Users/jason/workspace/midi")
DEFAULT_OUT = Path(__file__).resolve().parent.parent / "pushgen" / "data" / "midi_guide"
SOURCE_URL = "https://github.com/pencilresearch/midi"
LICENSE = "CC-BY-SA-4.0"

# Devices vendored by default. Override by passing Manufacturer/Device args on the CLI.
DEFAULT_DEVICES = (
    "Moog/Minitaur",
    "Sequential/Prophet-6",
    "KORG/Wavestate",
)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _int(value: str | None) -> int | None:
    if value is None:
        return None
    value = value.strip()
    if value == "":
        return None
    try:
        return int(value)
    except ValueError:
        return None


def parse_csv(path: Path) -> dict:
    """Parse one device CSV into the normalized mapping dict."""
    params: list[dict] = []
    seen: set[tuple[int, int | None, str]] = set()
    manufacturer = ""
    device = path.stem
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            manufacturer = manufacturer or (row.get("manufacturer") or "").strip()
            device = (row.get("device") or device).strip() or device
            cc = _int(row.get("cc_msb"))
            if cc is None:
                continue  # NRPN-only or unassigned row
            lsb = _int(row.get("cc_lsb"))
            name = (row.get("parameter_name") or "").strip()
            key = (cc, lsb, name)
            if key in seen:
                continue
            seen.add(key)
            min_value = _int(row.get("cc_min_value"))
            max_value = _int(row.get("cc_max_value"))
            params.append(
                {
                    "cc": cc,
                    "lsb": lsb,
                    "name": name,
                    "section": (row.get("section") or "").strip(),
                    "min": 0 if min_value is None else min_value,
                    "max": 127 if max_value is None else max_value,
                    "default": _int(row.get("cc_default_value")),
                }
            )
    params.sort(key=lambda p: (p["cc"], p["lsb"] if p["lsb"] is not None else 0, p["name"]))
    slug = slugify(f"{manufacturer}-{device}")
    return {
        "schema": 1,
        "slug": slug,
        "manufacturer": manufacturer,
        "device": device,
        "source": f"Pencil Research MIDI Guide ({SOURCE_URL})",
        "license": LICENSE,
        "cc": params,
    }


def source_csv(source_root: Path, selector: str) -> Path:
    """Resolve a ``Manufacturer/Device`` (or ``.../Device.csv``) selector to a CSV path."""
    selector = selector.strip().removesuffix(".csv")
    path = source_root / f"{selector}.csv"
    if path.is_file():
        return path
    raise FileNotFoundError(f"no CSV for {selector!r} under {source_root}")


def write_json(data: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{data['slug']}.json"
    text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def convert(source_root: Path, selectors: list[str], out_dir: Path) -> list[Path]:
    written = []
    for selector in selectors:
        data = parse_csv(source_csv(source_root, selector))
        written.append(write_json(data, out_dir))
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("devices", nargs="*", help="Manufacturer/Device selectors")
    parser.add_argument("--source", type=Path, default=Path(DEFAULT_SOURCE))
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    selectors = args.devices or list(DEFAULT_DEVICES)
    if not args.source.is_dir():
        parser.error(f"source checkout not found: {args.source}")

    written = convert(args.source, selectors, args.out)
    for path in written:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
