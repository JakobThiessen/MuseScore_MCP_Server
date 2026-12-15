"""Worksheets: names, spelling, generated sheets with solutions."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import exercises, scores
from musescore_mcp.errors import MuseScoreError


class NamingTests(unittest.TestCase):
    def test_note_names(self):
        de = [exercises.note_name(n, "de") for n in ((6, 0), (6, -1), (2, -1), (5, -1), (3, 1), (6, 1), (2, -2))]
        self.assertEqual(de, ["H", "B", "Es", "As", "Fis", "His", "Eses"])
        self.assertEqual([exercises.note_name(n, "en") for n in ((6, -1), (3, 1))], ["Bb", "F#"])

    def test_intervals_and_chords(self):
        self.assertEqual(exercises._above((28, 0), "M3"), (30, 0))          # C4 -> E4
        self.assertEqual(exercises._above((30, 0), "m3"), (32, 0))          # E4 -> G4
        self.assertEqual(exercises._above((31, 0), "A4"), (34, 0))          # F4 -> B4
        self.assertEqual(exercises._above((34, 0), "P5"), (38, 1))          # B4 -> F#5
        self.assertEqual(exercises._above((33, -1), "M3"), (35, 0))         # Ab4 -> C5
        self.assertEqual([exercises.interval_name(i, "de") for i in ("P5", "M3", "m6", "A4", "d5")], ["r5", "gr3", "kl6", "ü4", "v5"])
        self.assertEqual(exercises.triad_name((0, 1), "minor", "de"), "cis-Moll")
        self.assertEqual(exercises.triad_name((6, 0), "dim", "en"), "B dim")
        self.assertEqual([exercises.key_name(f, "de") for f in (-3, 0, 6)], ["Es-Dur / c-Moll", "C-Dur / a-Moll", "Fis-Dur / dis-Moll"])


class SheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_identify_intervals(self):
        out = self.dir / "iv.mscz"
        result = exercises.create_exercise_sheet(str(out), "intervals", count=6, difficulty="medium", seed=7)
        again = exercises.create_exercise_sheet(str(self.dir / "iv2.mscz"), "intervals", count=6, difficulty="medium", seed=7)
        self.assertEqual(result["answers"], again["answers"])
        solution = self.dir / "iv-loesung.mscz"
        self.assertEqual(Path(result["solution"][0]["path"]), solution)
        sheet_lyrics = [e["name"] for e in scores.list_elements(str(out), types=["Lyrics"])["elements"]]
        solution_lyrics = [e["name"] for e in scores.list_elements(str(solution), types=["Lyrics"])["elements"]]
        self.assertEqual(sheet_lyrics, [exercises.BLANK] * 6)
        self.assertEqual(solution_lyrics, [a["answer"] for a in result["answers"]])
        info = scores.score_info(str(solution))["metadata"]
        self.assertEqual(info["measures"], 6)
        notes = scores.list_elements(str(solution), types=["Note"])["elements"]
        self.assertEqual(len(notes), 12)

    def test_construct_triads_and_keys(self):
        out = self.dir / "tr.mscz"
        result = exercises.create_exercise_sheet(str(out), "triads", task="construct", count=5, difficulty="hard", language="en", seed=3)
        self.assertEqual(len(scores.list_elements(str(out), types=["Note"])["elements"]), 5)
        self.assertEqual(len(scores.list_elements(result["solution"][0]["path"], types=["Note"])["elements"]), 15)
        keys = exercises.create_exercise_sheet(str(self.dir / "k.mscz"), "key_signatures", count=4, seed=1)
        texts = [e["name"] for e in scores.list_elements(keys["solution"][0]["path"], types=["StaffText"])["elements"]]
        for answer in keys["answers"]:
            self.assertIn(answer["answer"], texts)

    def test_errors(self):
        for kwargs in ({"kind": "scales"}, {"kind": "triads", "task": "sing"}, {"kind": "triads", "count": 0}, {"kind": "triads", "clef": "alto"}):
            with self.assertRaises(MuseScoreError):
                exercises.create_exercise_sheet(str(self.dir / "x.mscz"), **kwargs)
        with self.assertRaises(MuseScoreError):
            exercises.create_exercise_sheet(str(self.dir / "x.mscz"), "triads", solution_output=str(self.dir / "x.mscz"))


if __name__ == "__main__":
    unittest.main()
