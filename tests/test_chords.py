"""Chord symbol conversion: capo, transpose, Nashville numbers, roman numerals (with key changes)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, chords, scores
from musescore_mcp.errors import MuseScoreError

TUNE = 'X:1\nM:4/4\nL:1/4\nK:G\n"G"G "Em7"E "C/E"E "D7"D|"Bm7b5"B "F#dim"F "Cmaj7"c "Asus4"A|[K:F]"F"F "C7"C "Gm"G "Bb"B|]\n'


class ChordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.score = cls.dir / "base.mscz"
        abc.create_score_from_abc(TUNE, str(cls.score))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_mode(self, mode, **kwargs):
        out = self.dir / f"{mode}-{len(kwargs)}-{sorted(kwargs.items())}.mscz".replace(" ", "").replace("'", "").replace(":", "").replace(",", "")
        result = chords.convert_chord_symbols(str(self.score), str(out), mode, **kwargs)
        shown = [e["name"] for e in scores.list_elements(str(out), types=["Harmony"])["elements"]]
        self.assertEqual([c["to"] for c in result["chords"]], shown)
        return shown

    def test_tpc_helpers(self):
        self.assertEqual([chords.tpc_name(14), chords.tpc_name(21), chords.tpc_name(12), chords.name_tpc("F#"), chords.tpc_pc(12)], ["C", "C#", "Bb", 20, 10])

    def test_capo_and_transpose(self):
        self.assertEqual(self.run_mode("capo", capo=2), ["F", "Dm7", "Bb/D", "C7", "Am7b5", "Edim", "Bbmaj7", "Gsus4", "Eb", "Bb7", "Fm", "Ab"])
        self.assertEqual(self.run_mode("transpose", semitones=-5)[:4], ["D", "Bm7", "G/B", "A7"])

    def test_nashville_and_roman_follow_key_changes(self):
        self.assertEqual(self.run_mode("nashville"), ["1", "6m7", "4/6", "57", "3ø7", "7°", "4maj7", "2sus4", "1", "57", "2m", "4"])
        self.assertEqual(self.run_mode("roman"), ["I", "vi7", "IV", "V7", "iiiø7", "vii°", "IVmaj7", "IIsus4", "I", "V7", "ii", "IV"])
        self.assertEqual(self.run_mode("roman", key="Em")[:6], ["III", "i7", "VI", "VII7", "vø7", "ii°"])

    def test_errors(self):
        out = str(self.dir / "x.mscz")
        for args in (("transpose", {}), ("transpose", {"semitones": 0}), ("capo", {"capo": 12}), ("capo", {"capo": 2, "key": "G"}),
                     ("roman", {"key": "H"}), ("loud", {})):
            with self.assertRaises(MuseScoreError, msg=args):
                chords.convert_chord_symbols(str(self.score), out, args[0], **args[1])
        plain = self.dir / "plain.mscz"
        abc.create_score_from_abc("X:1\nK:C\nCDEF|]\n", str(plain))
        with self.assertRaises(MuseScoreError):
            chords.convert_chord_symbols(str(plain), out, "roman")


if __name__ == "__main__":
    unittest.main()
