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

    def test_scales(self):
        def spelled(tonic, kind):
            return " ".join(exercises.note_name((i, alter), "en") for i, alter in exercises.scale_notes(tonic, kind))
        self.assertEqual(spelled((0, 0), "major"), "C D E F G A B C")
        self.assertEqual(spelled((1, 0), "major"), "D E F# G A B C# D")
        self.assertEqual(spelled((5, 0), "harmonic"), "A B C D E F G# A")
        self.assertEqual(spelled((5, 0), "melodic"), "A B C D E F# G# A")
        self.assertEqual(spelled((4, -1), "major"), "Gb Ab Bb Cb Db Eb F Gb")        # a rising scale in G: notes keep their letters
        self.assertEqual(spelled((4, 1), "harmonic"), "G# A# B C# D# E F## G#")
        self.assertEqual([exercises.scale_name((1, 0), "natural", "de"), exercises.scale_name((6, -1), "major", "de"), exercises.scale_name((5, 0), "harmonic", "en")],
                         ["d-Moll natürlich", "B-Dur", "A harmonic minor"])

    def test_counting(self):
        self.assertEqual(exercises.counting([(1, False), (0.5, False), (0.5, False), (1, True), (1, False)]), "1 2 + (3) 4")
        self.assertEqual(exercises.counting([(0.25, False)] * 4 + [(0.5, True), (0.25, False), (0.25, False), (2, False)]), "1 e + a (2) + a 3")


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

    def test_scales_and_rhythm_sheets(self):
        out = self.dir / "sc.mscz"
        result = exercises.create_exercise_sheet(str(out), "scales", count=4, difficulty="hard", seed=5)
        solution = result["solution"][0]["path"]
        self.assertEqual(len(scores.list_elements(solution, types=["Note"])["elements"]), 32)       # 8 notes per scale
        self.assertEqual(len(scores.list_elements(str(out), types=["Note"])["elements"]), 32)       # identify: music given
        texts = [e["name"] for e in scores.list_elements(solution, types=["StaffText"])["elements"]]
        for answer in result["answers"]:
            self.assertIn(answer["answer"], texts)
        built = exercises.create_exercise_sheet(str(self.dir / "scc.mscz"), "scales", task="construct", count=3, seed=5)
        self.assertEqual(len(scores.list_elements(str(self.dir / "scc.mscz"), types=["Note"])["elements"]), 0)
        self.assertEqual(len(scores.list_elements(built["solution"][0]["path"], types=["Note"])["elements"]), 24)
        rhythm = exercises.create_exercise_sheet(str(self.dir / "rh.mscz"), "rhythm", count=5, difficulty="medium", seed=2)
        self.assertEqual(scores.score_info(rhythm["solution"][0]["path"])["metadata"]["measures"], 5)
        notes = len(scores.list_elements(rhythm["solution"][0]["path"], types=["Note"])["elements"])
        self.assertEqual(notes, sum(1 for a in rhythm["answers"] for token in a["answer"].split() if not token.startswith("(")))
        self.assertEqual(rhythm["answers"], exercises.create_exercise_sheet(str(self.dir / "rh2.mscz"), "rhythm", count=5, difficulty="medium", seed=2)["answers"])

    def test_more_kinds(self):
        for kind, difficulty in (("inversions", "hard"), ("scales_down", "hard"), ("modes", "hard"), ("triplets", "hard"), ("transposition", "hard")):
            for task in ("identify", "construct"):
                result = exercises.create_exercise_sheet(str(self.dir / f"{kind}-{task}.mscz"), kind, task=task, count=4, difficulty=difficulty, seed=11)
                self.assertEqual(len(result["answers"]), 4, kind)
                self.assertTrue(all(a["answer"] for a in result["answers"]), kind)
        info = lambda p: scores.score_info(str(p))["metadata"]["measures"]          # noqa: E731
        self.assertEqual(info(self.dir / "transposition-identify-loesung.mscz"), 8)
        notes = lambda p: scores.list_elements(str(p), types=["Note"])["elements"]  # noqa: E731
        self.assertEqual(len(notes(self.dir / "transposition-identify-loesung.mscz")), 32)
        self.assertEqual(len(notes(self.dir / "transposition-identify.mscz")), 16)      # motif only
        self.assertEqual(len(notes(self.dir / "modes-identify.mscz")), 32)
        self.assertEqual(len(notes(self.dir / "inversions-identify.mscz")), 12)
        down = exercises.scale_notes((28, 0), "melodic", True)
        self.assertEqual(down, exercises.scale_notes((28, 0), "natural")[::-1])
        self.assertEqual(exercises.scale_name((29, 0), "dorian", "de"), "D dorisch")
        self.assertEqual(exercises.counting([(1, False), (1 / 3, False), (1 / 3, False), (1 / 3, True), (1, False)]), "1 2 trip (let) 3")
        self.assertEqual(exercises._below((30, 0), "M3"), (28, 0))
        self.assertEqual(exercises._above((28, 0), "M3"), (30, 0))

    def test_errors(self):
        for kwargs in ({"kind": "chords"}, {"kind": "triads", "task": "sing"}, {"kind": "triads", "count": 0}, {"kind": "triads", "clef": "alto"}):
            with self.assertRaises(MuseScoreError):
                exercises.create_exercise_sheet(str(self.dir / "x.mscz"), **kwargs)
        with self.assertRaises(MuseScoreError):
            exercises.create_exercise_sheet(str(self.dir / "x.mscz"), "triads", solution_output=str(self.dir / "x.mscz"))


if __name__ == "__main__":
    unittest.main()
