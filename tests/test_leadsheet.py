"""Lead sheet (file) and recognised chords written live (simulated plugin)."""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, analysis, leadsheet, live, scores
from musescore_mcp.errors import MuseScoreError
from test_live import FakePlugin

SONG = '''X:1
T:Lied
M:4/4
L:1/4
V:M name="Flute"
V:P name="Piano" clef=bass
K:F
V:M
c2 A F|G4|A B c d|[ca]4|]
w:Hei-ssa La-la Lu-la-lei-a Ende
V:P
[F,A,C]4|[C,E,G,_B,]4|[F,A,C]2 [_B,,D,F,]2|[F,A,C]4|]
'''


class LeadSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.song = cls.dir / "song.mscz"
        abc.create_score_from_abc(SONG, str(cls.song))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_respell(self):
        self.assertEqual([analysis.respell("C#m7/G#", -3), analysis.respell("Ebmaj7", 2), analysis.respell("Bb7/D", 0)], ["Dbm7/Ab", "D#maj7", "Bb7/D"])

    def test_analysis_lead_sheet(self):
        out = self.dir / "lead.mscz"
        result = leadsheet.create_lead_sheet(str(self.song), str(out))
        self.assertEqual(result["chords_from"], "analysis")
        self.assertEqual([(c["measure"], c["beat"], c["chord"]) for c in result["chords"]], [(1, 0, "F"), (2, 0, "C7"), (3, 0, "F"), (3, 2, "Bb"), (4, 0, "F")])
        info = scores.score_info(str(out))["metadata"]
        self.assertEqual((len(info["parts"]), info["parts"][0]["name"], info["parts"][0]["lyricCount"]), (1, "Flute", 9))
        self.assertEqual([(e["measure"], e["beat"], e["name"]) for e in scores.list_elements(str(out), types=["Harmony"])["elements"]],
                         [(1, 0, "F"), (2, 0, "C7"), (3, 0, "F"), (3, 2, "Bb"), (4, 0, "F")])
        # the two-note chord in the last measure keeps its top note only
        notes = [e["name"] for e in scores.list_elements(str(out), types=["Note"], measure_from=4)["elements"]]
        self.assertEqual(notes, ["A5"])

    def test_measure_rhythm_and_offset(self):
        # one chord per measure from the existing symbols; a chord change inside the whole note of measure 2 needs an offset
        source = self.dir / "chords.mscz"
        abc.create_score_from_abc('X:1\nM:4/4\nL:1/4\nK:C\n"C"C D "Am"E F|G4|]\nV:2\nz4|"F"x2 "G7"x2|]\n', str(source))
        out = self.dir / "lead2.mscz"
        result = leadsheet.create_lead_sheet(str(source), str(out), chord_rhythm="beat")
        self.assertEqual(result["chords_from"], "existing")
        self.assertEqual([(c["measure"], c["beat"], c["chord"]) for c in result["chords"]], [(1, 0, "C"), (1, 2, "Am"), (2, 0, "F"), (2, 2, "G7")])
        harmonies = [(e["measure"], e["name"]) for e in scores.list_elements(str(out), types=["Harmony"])["elements"]]
        self.assertEqual(harmonies, [(1, "C"), (1, "Am"), (2, "F"), (2, "G7")])
        per_measure = leadsheet.create_lead_sheet(str(source), str(self.dir / "lead3.mscz"), chord_rhythm="measure")
        self.assertEqual([c["chord"] for c in per_measure["chords"]], ["C", "F"])

    def test_errors(self):
        for kwargs in ({"melody_part": 3}, {"chords": "magic"}, {"chord_rhythm": "bar"}):
            with self.assertRaises(MuseScoreError):
                leadsheet.create_lead_sheet(str(self.song), str(self.dir / "x.mscz"), **kwargs)


class LiveHarmonyTests(unittest.TestCase):
    EVENTS = {
        (1, 1): [{"measure": 1, "beat": 0, "type": "chord", "pitches": [72], "ticks": 960}, {"measure": 1, "beat": 2, "type": "chord", "pitches": [74], "ticks": 960},
                 {"measure": 2, "beat": 0, "type": "chord", "pitches": [72], "ticks": 1920, "chord_symbols": ["C"]}],
        (2, 1): [{"measure": 1, "beat": 0, "type": "chord", "pitches": [48, 52, 55], "ticks": 960}, {"measure": 1, "beat": 2, "type": "chord", "pitches": [43, 47, 50, 53], "ticks": 480},
                 {"measure": 1, "beat": 3, "type": "chord", "pitches": [50, 53, 57], "ticks": 480},
                 {"measure": 2, "beat": 0, "type": "chord", "pitches": [53, 57, 60], "ticks": 1920}],
        (3, 1): [{"measure": 1, "beat": 0, "type": "chord", "pitches": [36], "ticks": 1920}, {"measure": 2, "beat": 0, "type": "chord", "pitches": [38], "ticks": 1920}],
    }

    def setUp(self):
        self.bridge = live.LiveBridge(port=0)
        live.BRIDGE, self._old = self.bridge, live.BRIDGE
        self.bridge.start()
        self.calls = []

        def handler(command):
            self.calls.append(command)
            args = command.get("args", {})
            if command["op"] == "info":
                return {"measures": 2, "staves": 3, "parts": [{"index": 1, "instrument": "flute", "first_staff": 1}, {"index": 2, "instrument": "piano", "first_staff": 2},
                                                              {"index": 3, "instrument": "drumset", "first_staff": 3}]}
            if command["op"] == "read":
                return {"events": [dict(e) for e in self.EVENTS.get((args["staff"], args["voice"]), [])]}
            return {"ok": True}

        self.plugin = FakePlugin(self.bridge.port, handler)
        self.plugin.start()
        time.sleep(0.3)

    def tearDown(self):
        self.plugin.running = False
        time.sleep(0.2)
        live.BRIDGE = self._old
        self.bridge.stop()

    def test_apply(self):
        result = live.apply_harmony(1, None, staff=1)
        self.assertEqual(result["source_staves"], [1, 2])                  # the drum part (staff 3) is left out
        self.assertEqual([(c["measure"], c["beat"], c["text"]) for c in result["chord_symbols"]], [(1, 0.0, "C"), (1, 2.0, "G7")])
        self.assertEqual([(s["measure"], s["beat"], s["chord"]) for s in result["skipped"]], [(1, 3.0, "Dm"), (2, 0.0, "F")])
        self.assertIn("no note or rest", result["skipped"][0]["reason"])
        self.assertIn("already has chord symbol C", result["skipped"][1]["reason"])
        writes = [c["args"] for c in self.calls if c["op"] == "chords"]
        self.assertEqual(writes, [{"measure": 1, "symbols": [{"beat": 0.0, "text": "C"}, {"beat": 2.0, "text": "G7"}], "staff": 1}])

    def test_dry_run_and_errors(self):
        result = live.apply_harmony(1, 2, staff=1, dry_run=True, key_fifths=-1)
        self.assertEqual((result["undo_steps"], [c for c in self.calls if c["op"] == "chords"]), (0, []))
        for kwargs in ({"staff": 9}, {"step": 0.1}, {"source_staves": [7]}, {"key_fifths": 9}):
            with self.assertRaises(MuseScoreError):
                live.apply_harmony(1, None, **kwargs)


if __name__ == "__main__":
    unittest.main()
