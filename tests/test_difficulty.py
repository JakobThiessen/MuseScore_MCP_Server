"""analyze_difficulty: easy and hard pieces get different levels."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, difficulty
from musescore_mcp.errors import MuseScoreError


class DifficultyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.easy = cls.dir / "easy.mscz"
        abc.create_score_from_abc("X:1\nM:4/4\nL:1/4\nQ:1/4=70\nK:C\nC D E F|G F E D|C4|]\n", str(cls.easy))
        cls.hard = cls.dir / "hard.mscz"
        abc.create_score_from_abc("X:1\nM:4/4\nL:1/16\nQ:1/4=168\nK:Eb\n^C^D e^f g^a b^c' c'b ^ag ^fe ^D^C|c'2 C2 (3^D^F^A c'4 _B,2 e2|]\n", str(cls.hard))
        cls.empty = cls.dir / "empty.mscz"
        abc.create_score_from_abc("X:1\nM:4/4\nL:1/4\nK:C\nz4|]\n", str(cls.empty))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_levels(self):
        easy = difficulty.analyze_difficulty(str(self.easy))
        hard = difficulty.analyze_difficulty(str(self.hard))
        self.assertLess(easy["score"]["value"], hard["score"]["value"])
        self.assertLessEqual(easy["score"]["level"], 2)
        self.assertGreaterEqual(hard["score"]["level"], 3)
        part = hard["parts"][0]
        self.assertGreater(part["fast_notes"], 8)
        self.assertEqual(part["smallest_value"], "1/16")
        self.assertGreaterEqual(part["tuplet_notes"], 3)
        self.assertGreater(part["chromatic_notes"], 4)
        self.assertEqual(hard["score"]["fastest_tempo_bpm"], 168)
        self.assertEqual(easy["parts"][0]["chromatic_notes"], 0)
        self.assertEqual(easy["parts"][0]["largest_leap"], 2)

    def test_empty(self):
        with self.assertRaises(MuseScoreError):
            difficulty.analyze_difficulty(str(self.empty))


if __name__ == "__main__":
    unittest.main()
