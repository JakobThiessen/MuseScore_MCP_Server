"""Transformations (retrograde, inversion, augmentation, voices) against an in-memory fake score behind the bridge."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from musescore_mcp import live  # noqa: E402
from musescore_mcp.errors import MuseScoreError  # noqa: E402
from test_live import FakePlugin  # noqa: E402

QUARTERS = {("whole", 0): 4.0, ("half", 1): 3.0, ("half", 0): 2.0, ("quarter", 1): 1.5, ("quarter", 0): 1.0, ("eighth", 1): 0.75,
            ("eighth", 0): 0.5, ("16th", 0): 0.25}
STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def midi(name):
    return live.pitch_to_midi(name)


class FakeScore:
    def __init__(self, measures=4):
        self.measures = measures
        self.voices = {}   # (voice, measure) -> list of (beat, quarters, pitches or None)
        self.calls = []

    def put(self, voice, measure, spec):
        beat, events = 0.0, []
        for pitches, quarters in spec:
            events.append((beat, quarters, pitches))
            beat += quarters
        self.voices[(voice, measure)] = events

    def handler(self, command):
        op, args = command["op"], command["args"]
        self.calls.append(command)
        if op == "info":
            return {"measures": self.measures}
        if op == "append":
            self.measures += args["count"]
            return {"measures": self.measures}
        if op == "read":
            out = []
            for m in range(args["measure_from"], args.get("measure_to", self.measures) + 1):
                for beat, quarters, pitches in self.voices.get((args["voice"], m), []):
                    event = {"measure": m, "beat": beat, "ticks": int(quarters * 480)}
                    if pitches is None:
                        event["type"] = "rest"
                    else:
                        event.update(type="chord", pitches=list(pitches))
                    out.append(event)
            return {"events": out}
        if op == "write":
            beat, events = 0.0, []
            for e in args["events"]:
                q = QUARTERS[(e["duration"], e["dots"])]
                events.append((beat, q, None if e.get("rest") or not e["pitches"] else list(e["pitches"])))
                beat += q
            self.voices[(args["voice"], args["measure"])] = events
            return {"written": len(events)}
        if op == "clear_voice":
            for m in range(args["measure_from"], args["measure_to"] + 1):
                self.voices.pop((args["voice"], m), None)
            return {"removed": 1}
        raise AssertionError(op)

    def spec(self, voice, measure):
        return [(p and [live.midi_to_name(x) for x in p], q) for _, q, p in self.voices.get((voice, measure), [])]


class TransformTests(unittest.TestCase):
    def setUp(self):
        self.bridge = live.LiveBridge(port=0)
        live.BRIDGE, self._old = self.bridge, live.BRIDGE
        self.bridge.start()
        self.score = FakeScore()
        self.plugin = FakePlugin(self.bridge.port, self.score.handler)
        self.plugin.start()
        time.sleep(0.3)

    def tearDown(self):
        self.plugin.running = False
        time.sleep(0.2)
        live.BRIDGE = self._old
        self.bridge.stop()

    def test_retrograde_reverses_events_and_measures(self):
        self.score.put(1, 1, [([midi("C4")], 1), ([midi("D4")], 1), ([midi("E4")], 2)])
        self.score.put(1, 2, [([midi("F4")], 2), ([midi("G4")], 1), (None, 1)])
        live.transform_measures(1, 2, "retrograde", 1, 1, None, None)
        self.assertEqual(self.score.spec(1, 1), [(None, 1.0), (["G4"], 1.0), (["F4"], 2.0)])
        self.assertEqual(self.score.spec(1, 2), [(["E4"], 2.0), (["D4"], 1.0), (["C4"], 1.0)])

    def test_invert_mirrors_around_first_note_or_axis(self):
        self.score.put(1, 1, [([midi("C4")], 1), ([midi("E4")], 1), ([midi("G4"), midi("B4")], 2)])
        result = live.transform_measures(1, 1, "invert", 1, 1, None, None)
        self.assertEqual(result["axis"], "C4")
        self.assertEqual(self.score.spec(1, 1), [(["C4"], 1.0), (["G#3"], 1.0), (["F3", "C#3"], 2.0)])
        live.transform_measures(1, 1, "invert", 1, 1, "D4", 3)   # to measure 3, around D4
        self.assertEqual(self.score.spec(1, 3)[0], (["E4"], 1.0))

    def test_augment_and_diminish(self):
        self.score.put(1, 1, [([midi("C4")], 1), ([midi("D4")], 1), ([midi("E4")], 0.5), ([midi("F4")], 0.5), ([midi("G4")], 1)])
        live.transform_measures(1, 1, "augment", 1, 1, None, 2)
        self.assertEqual(self.score.spec(1, 2), [(["C4"], 2.0), (["D4"], 2.0)])
        self.assertEqual(self.score.spec(1, 3), [(["E4"], 1.0), (["F4"], 1.0), (["G4"], 2.0)])
        live.transform_measures(1, 1, "diminish", 1, 1, None, 4)
        self.assertEqual(self.score.spec(1, 4), [(["C4"], 0.5), (["D4"], 0.5), (["E4"], 0.25), (["F4"], 0.25), (["G4"], 0.5), (None, 2.0)])

    def test_augment_appends_missing_measures(self):
        self.score.measures = 1
        self.score.put(1, 1, [([60], 2), ([62], 2)])
        live.transform_measures(1, 1, "augment", 1, 1, None, 1)
        self.assertEqual(self.score.measures, 2)

    def test_rejections_write_nothing(self):
        self.score.put(1, 1, [([60], 1), ([62], 2), ([64], 1)])
        before = len([c for c in self.score.calls if c["op"] == "write"])
        with self.assertRaises(MuseScoreError):   # half doubled to a whole crosses the barline
            live.transform_measures(1, 1, "augment", 1, 1, None, None)
        with self.assertRaises(MuseScoreError):
            live.transform_measures(1, 2, "retrograde", 1, 1, None, None)   # measure 2 is empty
        with self.assertRaises(MuseScoreError):
            live.transform_measures(2, 1, "invert", 1, 1, None, None)
        with self.assertRaises(MuseScoreError):
            live.transform_measures(1, 1, "bogus", 1, 1, None, None)
        with self.assertRaises(MuseScoreError):
            live.transform_measures(1, 1, "retrograde", 1, 1, "C4", None)
        self.assertEqual(len([c for c in self.score.calls if c["op"] == "write"]), before)

    def test_merge_voices(self):
        self.score.put(1, 1, [([midi("E4")], 2), ([midi("G4")], 2)])
        self.score.put(2, 1, [([midi("C4")], 2), ([midi("D4")], 2)])
        live.rearrange_voices(1, 1, 1, "merge", 1, 2)
        self.assertEqual(self.score.spec(1, 1), [(["C4", "E4"], 2.0), (["D4", "G4"], 2.0)])
        self.assertNotIn((2, 1), self.score.voices)

    def test_merge_rejects_different_rhythm(self):
        self.score.put(1, 1, [([64], 2), ([67], 2)])
        self.score.put(2, 1, [([60], 1), ([62], 3)])
        with self.assertRaises(MuseScoreError):
            live.rearrange_voices(1, 1, 1, "merge", 1, 2)
        self.assertIn((2, 1), self.score.voices)

    def test_split_chords(self):
        self.score.put(1, 1, [([midi("C4"), midi("E4"), midi("G4")], 2), ([midi("D4")], 2)])
        live.rearrange_voices(1, 1, 1, "split", 1, 2)
        self.assertEqual(self.score.spec(1, 1), [(["G4"], 2.0), (["D4"], 2.0)])
        self.assertEqual(self.score.spec(2, 1), [(["C4", "E4"], 2.0), (None, 2.0)])

    def test_clear_voice_and_sections(self):
        with self.assertRaises(MuseScoreError):
            live.clear_voice(1, 2, 1, 1)
        self.assertEqual(live.clear_voice(1, 2, 1, 2), {"removed": 1})

    def test_gap_filling_in_upper_voices(self):
        events = [{"beat": 2.0, "quarters": 2.0, "rest": False, "pitches": [60]}]
        self.assertEqual(live._writable(events)[0], {"duration": "half", "dots": 0, "rest": True})
        self.assertEqual(len(live._writable([{"beat": 1.0, "quarters": 1.0, "rest": False, "pitches": [60]}])), 2)
        self.assertEqual(live._piece_events(2.5), [("half", 0), ("eighth", 0)])


if __name__ == "__main__":
    unittest.main()
