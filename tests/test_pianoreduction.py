"""create_piano_reduction: SATB -> piano score with two staves."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, pianoreduction, scores
from musescore_mcp.errors import MuseScoreError

SATB = """X:1
T:Choral
C:Bach
M:4/4
L:1/4
Q:1/4=80
K:G
V:S clef=treble name="Sopran"
V:A clef=treble name="Alt"
V:T clef=bass name="Tenor"
V:B clef=bass name="Bass"
[V:S] d2 e F|g4|]
[V:A] B2 c D|B4|]
[V:T] G,2 A, A,|D4|]
[V:B] G,,2 C, D,|G,,4|]
"""


class ReductionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.score = cls.dir / "satb.mscz"
        abc.create_score_from_abc(SATB, str(cls.score))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_reduce(self):
        out = self.dir / "piano.mscz"
        result = pianoreduction.create_piano_reduction(str(self.score), str(out))
        self.assertEqual((result["parts_used"], result["measures"], result["notes_moved_by_rounding"]), ([1, 2, 3, 4], 2, 0))
        info = scores.score_info(str(out))["metadata"]
        self.assertEqual((len(info["parts"]), info["measures"], info["parts"][0]["name"], info["keysig"]), (1, 2, "Piano", 1))
        notes = scores.list_elements(str(out), types=["Note"])["elements"]
        # right hand: 2+2+... every voice note appears once; unison/duplicates would merge
        self.assertEqual(len(notes), 16)
        self.assertEqual((result["max_notes_right_hand"], result["max_notes_left_hand"]), (3, 2))
        self.assertEqual(sorted(n["name"] for n in notes if n["name"].startswith("F")), ["F♯4"])

    def test_subset_and_errors(self):
        out = self.dir / "two.mscz"
        result = pianoreduction.create_piano_reduction(str(self.score), str(out), parts=[1, 4])
        self.assertEqual(result["parts_used"], [1, 4])
        self.assertEqual(result["max_notes_right_hand"], 1)
        for kwargs in ({"split": 10}, {"parts": [9]}):
            with self.assertRaises(MuseScoreError):
                pianoreduction.create_piano_reduction(str(self.score), str(self.dir / "x.mscz"), **kwargs)


if __name__ == "__main__":
    unittest.main()
