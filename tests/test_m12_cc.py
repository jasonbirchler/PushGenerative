"""M12: device CC mappings (converter, bundled JSON loader, Device view CC sending)."""

import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path

from pushgen.config import DEVICE_CC_COUNT
from pushgen.core.conductor import Conductor
from pushgen.core.events import EncoderRotated
from pushgen.core.state import ProjectState
from pushgen.engine.simple_engine import SimpleEngine
from pushgen.midi.guide import (
    MAPPING_DIR,
    device_params,
    generic_params,
    get_mapping,
    load_mappings,
    mapping_for,
)
from pushgen.midi.output import DummyOutputDevice
from pushgen.transport import NullTransport
from pushgen.ui.modes import DEVICE
from pushgen.ui.render import Renderer

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "convert_midi_guide.py"
_spec = importlib.util.spec_from_file_location("convert_midi_guide", _TOOL)
convert_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(convert_mod)


def make_conductor(state=None):
    state = state or ProjectState.default()
    out = DummyOutputDevice()
    engine = SimpleEngine(state, out, seed=1)
    conductor = Conductor(state, engine, Renderer(), NullTransport())
    return conductor, out, state


def write_sample_csv(root: Path) -> Path:
    csv_dir = root / "TestCo"
    csv_dir.mkdir(parents=True, exist_ok=True)
    path = csv_dir / "TestSynth.csv"
    header = [
        "manufacturer", "device", "section", "parameter_name", "parameter_description",
        "cc_msb", "cc_lsb", "cc_min_value", "cc_max_value", "cc_default_value",
        "nrpn_msb", "nrpn_lsb", "nrpn_min_value", "nrpn_max_value", "nrpn_default_value",
        "orientation", "notes", "usage",
    ]
    rows = [
        ["TestCo", "TestSynth", "Sound", "Cutoff", "filter cutoff", "74", "", "0", "127",
         "64", "", "", "", "", "", "0-based", "", ""],
        ["TestCo", "TestSynth", "Sound", "Volume", "", "7", "39", "0", "16383", "",
         "", "", "", "", "", "0-based", "", ""],
        ["TestCo", "TestSynth", "NRPN", "Only NRPN", "", "", "", "", "", "",
         "1", "2", "0", "127", "", "0-based", "", ""],
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return path


class TestConverter(unittest.TestCase):
    def test_parse_skips_nrpn_and_keeps_lsb(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = write_sample_csv(root)
            data = convert_mod.parse_csv(path)
        self.assertEqual(data["slug"], "testco-testsynth")
        names = [p["name"] for p in data["cc"]]
        self.assertEqual(names, ["Volume", "Cutoff"])  # sorted by cc: 7 then 74
        volume = data["cc"][0]
        self.assertEqual(volume["cc"], 7)
        self.assertEqual(volume["lsb"], 39)
        self.assertEqual(volume["max"], 16383)

    def test_convert_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src"
            out = root / "out"
            write_sample_csv(source)
            first = convert_mod.convert(source, ["TestCo/TestSynth"], out)
            before = {p.name: p.read_bytes() for p in first}
            second = convert_mod.convert(source, ["TestCo/TestSynth"], out)
            after = {p.name: p.read_bytes() for p in second}
        self.assertEqual(before, after)
        self.assertEqual(set(before), {"testco-testsynth.json"})


class TestBundledMappings(unittest.TestCase):
    def test_data_dir_has_only_json(self):
        # Runtime must find only vendored JSON (never the source CSV/network).
        self.assertTrue(MAPPING_DIR.is_dir())
        names = {p.name for p in MAPPING_DIR.iterdir()}
        self.assertIn("moog-minitaur.json", names)
        self.assertFalse(any(n.endswith(".csv") for n in names))

    def test_load_and_lookup(self):
        mappings = load_mappings()
        self.assertIn("moog-minitaur", mappings)
        minitaur = get_mapping("moog-minitaur")
        self.assertIsNotNone(minitaur)
        self.assertTrue(minitaur.cc)
        self.assertIs(mapping_for("Moog Minitaur"), minitaur)
        self.assertIs(mapping_for("Minitaur MIDI 1"), minitaur)
        self.assertIs(mapping_for("Device 1"), None)
        self.assertEqual(generic_params(3)[0].cc, 1)
        self.assertEqual(generic_params(3)[-1].cc, 3)


class TestDeviceViewCC(unittest.TestCase):
    def test_unmapped_device_sends_generic_ccs(self):
        conductor, out, state = make_conductor()
        conductor.modes.set(DEVICE)
        device = state.devices[0]
        params = device_params(device, DEVICE_CC_COUNT)
        self.assertEqual([p.cc for p in params], [1, 2, 3, 4, 5, 6])
        out.clear()
        conductor.handle(EncoderRotated("Track3 Encoder", 5))
        # Track3 -> first CC param (generic CC 1); value starts at 0 -> 5.
        self.assertIn(("control", 1, 5, device.channel), out.events)
        self.assertEqual(device.cc_values[1], 5)

    def test_mapped_device_sends_mapped_cc(self):
        conductor, out, state = make_conductor()
        conductor.modes.set(DEVICE)
        device = state.devices[0]
        device.mapping = "moog-minitaur"
        params = device_params(device, DEVICE_CC_COUNT)
        first = params[0]
        self.assertEqual(first.name, "Mod wheel")
        out.clear()
        conductor.handle(EncoderRotated("Track3 Encoder", 10))
        self.assertIn(("control", first.cc, 10, device.channel), out.events)
        self.assertEqual(device.cc_values[first.cc], 10)

    def test_cc_values_clamp_to_seven_bit(self):
        conductor, _, state = make_conductor()
        conductor.modes.set(DEVICE)
        device = state.devices[0]
        conductor.handle(EncoderRotated("Track3 Encoder", 10_000))
        self.assertEqual(max(device.cc_values.values()), 127)
        conductor.handle(EncoderRotated("Track3 Encoder", -10_000))
        self.assertEqual(device.cc_values[1], 0)

    def test_channel_and_color_unchanged(self):
        conductor, _, state = make_conductor()
        conductor.modes.set(DEVICE)
        device = state.devices[0]
        device.channel = 0
        device.color = "red"
        conductor.handle(EncoderRotated("Track1 Encoder", 2))
        self.assertEqual(device.channel, 2)
        conductor.handle(EncoderRotated("Track2 Encoder", 1))
        self.assertNotEqual(device.color, "red")


if __name__ == "__main__":
    unittest.main()
