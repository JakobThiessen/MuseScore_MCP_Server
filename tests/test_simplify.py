"""simplify_score: rhythm grid, ornaments, chords, octave moves into the instrument range."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, scores, simplify
from musescore_mcp.errors import MuseScoreError

TUNE = '''X:1
T:Schwer
M:4/4
L:1/16
V:S name="Soprano"
V:P name="Piano"
K:D
V:S
TA4 {g}f2e2 (3d2c2B2 !accent!A4|d'8 [Ad]8|]
w:La la le li lo lu lo la Hoch
V:P
[DFA]16|[DFA]8 z8|]
'''


class SimplifyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.score = cls.dir / "hard.mscz"
        abc.create_score_from_abc(TUNE, str(cls.score))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def notes(self, path, staff):
        return [(e["measure"], e["beat"], e["name"]) for e in scores.list_elements(str(path), types=["Note"], staff=staff)["elements"]]

    def test_full_simplification(self):
        out = self.dir / "easy.mscz"
        result = simplify.simplify_score(str(self.score), str(out), chords="top", remove_articulations=True)
        self.assertEqual(result["changes"], {"ornaments_removed": 1, "grace_notes_removed": 1, "articulations_removed": 1, "notes_dropped_by_rhythm": 1,
                                             "lyrics_lost": 1, "chord_notes_removed": 5, "notes_moved_by_octave": 1})
        self.assertEqual(self.notes(out, 1), [(1, 0, "A4"), (1, 1, "F♯5"), (1, 1.5, "E5"), (1, 2, "D5"), (1, 2.5, "B4"), (1, 3, "A4"), (2, 0, "D5"), (2, 2, "D5")])
        self.assertEqual(self.notes(out, 2), [(1, 0, "A4"), (2, 0, "A4")])
        counts = {t: len(scores.list_elements(str(out), types=[t])["elements"]) for t in ("Ornament", "Articulation", "Tuplet", "Lyrics")}
        self.assertEqual(counts, {"Ornament": 0, "Articulation": 0, "Tuplet": 0, "Lyrics": 8})

    def test_quarter_grid_ties_and_keep(self):
        out = self.dir / "quarter.mscz"
        result = simplify.simplify_score(str(self.score), str(out), min_duration="quarter", remove_ornaments=False, fit_range=False)
        self.assertEqual(result["changes"]["notes_moved_by_octave"], 0)
        self.assertEqual([n[2] for n in self.notes(out, 1)], ["A4", "F♯5", "G5", "D5", "A4", "D6", "A4", "D5"])   # grace G5 kept, D6 not moved
        self.assertEqual(self.notes(out, 2)[:3], [(1, 0, "D4"), (1, 0, "F♯4"), (1, 0, "A4")])
        dotted = self.dir / "dotted.mscz"
        abc.create_score_from_abc("X:1\nM:3/4\nL:1/16\nK:C\nC5 D E6|]\n", str(dotted))
        out = self.dir / "dotted-out.mscz"
        simplify.simplify_score(str(dotted), str(out), min_duration="quarter", fit_range=False)
        info = scores.score_info(str(out))["metadata"]
        self.assertEqual(info["measures"], 1)
        self.assertEqual([n[1:] for n in self.notes(out, 1)], [(0, "C4"), (1, "D4")])     # tied C = one note; E shares D's grid cell and goes

    def test_errors(self):
        for kwargs in ({"min_duration": "32nd"}, {"chords": "bottom"}):
            with self.assertRaises(MuseScoreError):
                simplify.simplify_score(str(self.score), str(self.dir / "x.mscz"), **kwargs)


if __name__ == "__main__":
    unittest.main()
