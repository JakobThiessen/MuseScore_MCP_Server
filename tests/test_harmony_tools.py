"""check_voice_leading and analyze_functions on small ABC scores."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, functions, voiceleading
from musescore_mcp.errors import MuseScoreError

FIFTHS = 'X:1\nM:4/4\nL:1/4\nK:C\nV:1 name="Upper"\nG A B c|]\nV:2 name="Lower"\nC D E C|]\n'
OCTAVES = 'X:1\nM:4/4\nL:1/4\nK:C\nV:1 name="Upper"\nc d e2|]\nV:2 name="Lower"\nC D C2|]\n'
CROSSING = 'X:1\nM:4/4\nL:1/4\nK:C\nV:1 name="Upper"\nE E E E|]\nV:2 name="Lower"\nG G G G|]\n'
CHORDS = "X:1\nM:4/4\nL:1/4\nK:C\n[CEG]4|[FAc]4|[GBd]4|[CEG]4|]\n"
MINOR = "X:1\nM:4/4\nL:1/4\nK:Am\n[A,CE]4|[D,FA]4|[E,^GBd]4|[A,CE]4|]\n"


class HarmonyToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.files = {}
        for name, text in (("fifths", FIFTHS), ("octaves", OCTAVES), ("crossing", CROSSING), ("chords", CHORDS), ("minor", MINOR)):
            cls.files[name] = str(cls.dir / f"{name}.mscz")
            abc.create_score_from_abc(text, cls.files[name])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_parallel_fifths(self):
        result = voiceleading.check_voice_leading(self.files["fifths"])
        self.assertEqual(result["counts"].get("parallel_fifths"), 2)
        first = [i for i in result["issues"] if i["kind"] == "parallel_fifths"][0]
        self.assertEqual((first["measure"], first["beat"]), (1, 1.0))
        self.assertEqual([line["label"] for line in result["lines"]], ["Part 1", "Lower"])  # the first ABC voice name is not carried into the part name (abc.py)

    def test_octaves_crossing_and_filter(self):
        octaves = voiceleading.check_voice_leading(self.files["octaves"], checks=["parallel_octaves"])
        self.assertEqual(octaves["counts"], {"parallel_octaves": 1})
        crossing = voiceleading.check_voice_leading(self.files["crossing"], checks=["crossing", "parallel_fifths"])
        self.assertEqual(crossing["counts"], {"crossing": 1})
        with self.assertRaises(MuseScoreError):
            voiceleading.check_voice_leading(self.files["chords"])  # one line only
        with self.assertRaises(MuseScoreError):
            voiceleading.check_voice_leading(self.files["fifths"], checks=["nope"])

    def test_functions_major(self):
        result = functions.analyze_functions(self.files["chords"])
        self.assertEqual((result["key"]["tonic"], result["key"]["mode"]), ("C", "major"))
        self.assertEqual(result["progression"], "I - IV - V - I")
        self.assertEqual([c["function"] for c in result["chords"]], ["T", "S", "D", "T"])
        self.assertEqual([c["type"] for c in result["cadences"]], ["authentic"])
        self.assertEqual(result["cadences"][0]["measure"], 4)

    def test_functions_minor_and_given_key(self):
        result = functions.analyze_functions(self.files["minor"])
        self.assertEqual((result["key"]["tonic"], result["key"]["mode"]), ("Am", "minor"))
        self.assertEqual(result["progression"], "i - iv - V7 - i")
        self.assertTrue(result["key"]["score_key_signature"] == 0)
        forced = functions.analyze_functions(self.files["chords"], key="G")
        self.assertTrue(forced["key"]["given"])
        self.assertEqual(forced["progression"], "IV - bVII - I - IV")

    def test_roman_numerals(self):
        self.assertEqual(functions.roman_numeral("G7/B", 0, "major"), ("V65", "D"))
        self.assertEqual(functions.roman_numeral("C/G", 0, "major"), ("I64", "T"))
        self.assertEqual(functions.roman_numeral("Bdim", 0, "major"), ("vii\u00b0", "D"))
        self.assertEqual(functions.roman_numeral("Dm7", 0, "major"), ("ii7", "S"))
        self.assertEqual(functions.roman_numeral("Bb", 0, "major"), ("bVII", None))


if __name__ == "__main__":
    unittest.main()
