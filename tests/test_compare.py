"""compare_scores: differences between two versions."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, chords, compare, lyrics
from musescore_mcp.errors import MuseScoreError

BASE = 'X:1\nT:Eins\nM:4/4\nL:1/4\nQ:1/4=90\nK:C\n"C"C D E F|"G"G A B c|c4|]\n'


class CompareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.a = cls.dir / "a.mscz"
        abc.create_score_from_abc(BASE, str(cls.a))
        cls.b = cls.dir / "b.mscz"
        abc.create_score_from_abc(BASE.replace("T:Eins", "T:Zwei").replace("G A B c", "G A c c").replace("Q:1/4=90", "Q:1/4=100"), str(cls.b))
        cls.c = cls.dir / "c.mscz"
        lyrics.add_lyrics(str(cls.a), str(cls.c), "la la la la la la la la")
        cls.d = cls.dir / "d.mscz"
        chords.convert_chord_symbols(str(cls.a), str(cls.d), "transpose", semitones=2)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_identical(self):
        result = compare.compare_scores(str(self.a), str(self.a))
        self.assertTrue(result["identical"])
        self.assertEqual(result["differences"], [])

    def test_notes_tempo_title(self):
        result = compare.compare_scores(str(self.a), str(self.b))
        self.assertFalse(result["identical"])
        self.assertEqual(result["metadata"], [{"field": "workTitle", "from": "Eins", "to": "Zwei"}])
        kinds = {(d["category"], d["measure"]) for d in result["differences"]}
        self.assertEqual(kinds, {("notes", 2), ("tempo", 1)})
        notes = next(d for d in result["differences"] if d["category"] == "notes")
        self.assertEqual((notes["removed"], notes["added"]), (["v1@2 B4 quarter"], ["v1@2 C5 quarter"]))
        self.assertEqual(result["changed_measures"], {"1": [1, 2]})

    def test_lyrics_chords_ignore(self):
        result = compare.compare_scores(str(self.a), str(self.c))
        self.assertEqual(set(result["summary"]["by_category"]), {"lyrics"})
        result = compare.compare_scores(str(self.a), str(self.d))
        self.assertEqual(set(result["summary"]["by_category"]), {"chords"})
        self.assertTrue(compare.compare_scores(str(self.a), str(self.d), ignore=["chords"])["identical"])
        with self.assertRaises(MuseScoreError):
            compare.compare_scores(str(self.a), str(self.d), ignore=["colour"])


if __name__ == "__main__":
    unittest.main()
