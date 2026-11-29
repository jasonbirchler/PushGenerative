import random
import unittest

from pushgen.core.scale import scale_pitch_classes, snap_to_scale
from pushgen.core.state import Clip, Device, ProjectState
from pushgen.sequencers import get_sequencer


class P:
    def __init__(self, root=0, scale="major"):
        self.root = root
        self.scale = scale


def euclid_clip(params):
    return Clip(col=0, row=0, sequencer="euclid", params=params)


SEQ = get_sequencer("euclid")


class TestLead(unittest.TestCase):
    def test_golden_lead_pattern(self):
        clip = euclid_clip({"type": "lead", "steps": 8, "pulses": 3, "rate": "1/16",
                            "notes": [60, 62, 64]})
        device = Device(name="d", color="red", channel=3)
        lanes = SEQ.lanes(clip, device, P())
        self.assertEqual(len(lanes), 1)
        self.assertEqual(lanes[0].channel, 3)
        self.assertEqual(lanes[0].notes,
                         (None, None, 60, None, None, 62, None, 64))

    def test_notes_emitted_per_step_on_device_channel(self):
        clip = euclid_clip({"type": "lead", "steps": 8, "pulses": 3, "rate": "1/16",
                            "notes": [60, 62, 64]})
        device = Device(name="d", color="red", channel=3)
        emitted = [
            (s, [(n.note, n.channel) for n in SEQ.notes(clip, s, device, P(), random.Random(1))])
            for s in range(8)
        ]
        self.assertEqual(emitted[2], (2, [(60, 3)]))
        self.assertEqual(emitted[0], (0, []))


class TestRhythm(unittest.TestCase):
    def test_golden_two_drums(self):
        clip = euclid_clip({
            "type": "rhythm", "steps": 8, "rate": "1/16",
            "drums": [
                {"pulses": 4, "note": 36, "channel": 9},
                {"pulses": 3, "note": 38, "channel": 10},
            ],
        })
        device = Device(name="d", color="red", channel=0)
        lanes = SEQ.lanes(clip, device, P())
        self.assertEqual([lane.channel for lane in lanes], [9, 10])
        self.assertEqual(lanes[0].notes, (None, 36, None, 36, None, 36, None, 36))
        self.assertEqual(lanes[1].notes, (None, None, 38, None, None, 38, None, 38))

    def test_eight_drums_on_eight_channels(self):
        drums = [{"pulses": i + 1, "note": 36 + i, "channel": i} for i in range(8)]
        clip = euclid_clip({"type": "rhythm", "steps": 8, "rate": "1/16", "drums": drums})
        device = Device(name="d", color="red")
        lanes = SEQ.lanes(clip, device, P())
        self.assertEqual(len(lanes), 8)
        self.assertEqual([lane.channel for lane in lanes], list(range(8)))
        for i, lane in enumerate(lanes):
            hits = [n for n in lane.notes if n is not None]
            self.assertEqual(len(hits), i + 1)
            self.assertTrue(all(n in (snap_to_scale(36 + i, 0, "major"),) for n in hits))


class TestRate(unittest.TestCase):
    def test_eighth_rate_fires_every_other_step(self):
        clip = euclid_clip({"type": "lead", "steps": 8, "pulses": 8, "rate": "1/8",
                            "notes": [60, 62]})
        device = Device(name="d", color="red")
        lanes = SEQ.lanes(clip, device, P())
        self.assertEqual(lanes[0].division, 2)
        self.assertEqual(lanes[0].step_beats, 0.5)
        self.assertEqual(SEQ.notes(clip, 1, device, P(), random.Random(1)), [])
        self.assertEqual([n.note for n in SEQ.notes(clip, 2, device, P(), random.Random(1))],
                         [62])


class TestScaleLock(unittest.TestCase):
    def test_snap_ties_go_down(self):
        self.assertEqual(snap_to_scale(61, 0, "major"), 60)
        self.assertEqual(snap_to_scale(66, 0, "major"), 65)
        self.assertEqual(snap_to_scale(60, 0, "major"), 60)

    def test_every_emitted_note_is_in_scale(self):
        notes = list(range(30, 90))
        for root in (0, 2, 7, 11):
            for scale in ("major", "minor"):
                pcs = scale_pitch_classes(root, scale)
                clip = euclid_clip({"type": "lead", "steps": 8, "pulses": 8,
                                    "rate": "1/16", "notes": notes})
                device = Device(name="d", color="red")
                for lane in SEQ.lanes(clip, device, P(root, scale)):
                    for n in lane.notes:
                        if n is not None:
                            self.assertIn(n % 12, pcs)


class TestDefaultClip(unittest.TestCase):
    def test_default_clip_produces_lead_lane(self):
        state = ProjectState.default()
        device = state.devices[0]
        clip = state.active_clip(device)
        lanes = SEQ.lanes(clip, device, state)
        self.assertEqual(len(lanes), 1)
        self.assertTrue(any(n is not None for n in lanes[0].notes))


if __name__ == "__main__":
    unittest.main()
