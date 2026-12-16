"""export_lyrics and list_chords (read-only text outputs)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, chords, lyrics
from musescore_mcp.errors import MuseScoreError


class ReadoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.score = cls.dir / "song.mscz"
        abc.create_score_from_abc('X:1\nT:Liedchen\nM:4/4\nL:1/4\nK:C\n"C"C D E F|"G"G A "Am"B c|"C"c4|]\nw:Son-ne scheint, hell und klar |\n', str(cls.score))
        cls.bare = cls.dir / "bare.mscz"
        abc.create_score_from_abc("X:1\nM:4/4\nL:1/4\nK:C\nC D E F|]\n", str(cls.bare))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_export_lyrics(self):
        result = lyrics.export_lyrics(str(self.score), line_breaks="none")
        self.assertIn("Sonne scheint, hell und klar", result["document"])
        self.assertTrue(result["document"].startswith("Liedchen"))
        result = lyrics.export_lyrics(str(self.score), line_breaks="punctuation", title=False)
        self.assertEqual(result["document"].splitlines()[0], "Sonne scheint,")
        out = self.dir / "text.txt"
        lyrics.export_lyrics(str(self.score), str(out))
        self.assertIn("Sonne", out.read_text(encoding="utf-8"))
        with self.assertRaises(MuseScoreError):
            lyrics.export_lyrics(str(self.score), str(out))
        with self.assertRaises(MuseScoreError):
            lyrics.export_lyrics(str(self.bare))

    def test_list_chords(self):
        result = chords.list_chords(str(self.score))
        self.assertEqual(result["total"], 4)
        self.assertEqual(result["chords"][0], {"chord": "C", "count": 2})
        self.assertEqual([m["chords"] for m in result["measures"]], ["C", "G Am@2", "C"])
        with self.assertRaises(MuseScoreError):
            chords.list_chords(str(self.bare))


if __name__ == "__main__":
    unittest.main()
