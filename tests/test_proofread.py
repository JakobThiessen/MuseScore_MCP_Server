"""Proofreading report: each check finds the problem built into a small choir score."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, proofread
from musescore_mcp.errors import MuseScoreError

CHOIR = '''X:1
M:4/4
L:1/4
V:S name="Soprano"
V:A name="Alto"
V:B name="Bass" clef=bass
K:C
V:S
!mf!.c .d e f|g a b d'|^^c4|]
V:A
.F G A B|c d e f|A4|]
V:B
C, D, E, F,|G, A, B, C|E,,4|]
'''
CLEAN = '''X:1
T:Sauber
M:4/4
L:1/4
Q:1/4=90
V:S name="Soprano"
V:B name="Bass" clef=bass
K:C
V:S
!mp!e d c2|d c B2|c4|]
V:B
!mp!C, G, A,2|G, A, G,2|C,4|]
'''


class ProofreadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.choir, cls.clean, cls.short = cls.dir / "choir.mscz", cls.dir / "clean.mscz", cls.dir / "short.mscz"
        abc.create_score_from_abc(CHOIR, str(cls.choir))
        abc.create_score_from_abc(CLEAN, str(cls.clean))
        abc.create_score_from_abc("X:1\nT:Kurz\nQ:100\nM:4/4\nL:1/4\nK:C\n!p!C D E F|G A B|c4|]\n", str(cls.short))
        cls.result = proofread.proofread_score(str(cls.choir))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def found(self, check):
        return [f for f in self.result["findings"] if f["check"] == check]

    def test_summary(self):
        self.assertEqual(self.result["summary"]["by_check"], {"metadata": 2, "measure_length": 0, "range": 6, "dynamics": 2, "articulation": 3,
                                                               "voice_leading": 10, "leaps": 1, "spelling": 1, "empty_parts": 0,
                                                               "melisma_slurs": 0, "syncopation": 0})
        self.assertEqual(self.result["summary"]["errors"], 1)
        self.assertIn("[error] range: m. 2, beat 4 / Soprano: D6 is too high for the professional range.", self.result["report"])

    def test_voice_leading_and_leaps(self):
        first = self.found("voice_leading")[0]
        self.assertEqual((first["measure"], first["beat"], first["part_name"], first["other_staff"]), (1, 1.0, "Soprano", 2))
        self.assertIn("Parallel fifths", first["message"])
        leap = self.found("leaps")[0]
        self.assertEqual((leap["part_name"], leap["measure"]), ("Bass", 3))
        everything = proofread.proofread_score(str(self.choir), checks=["voice_leading"], voice_leading_parts="all")
        self.assertEqual(everything["summary"]["by_check"], {"voice_leading": 10})

    def test_dynamics_articulation_spelling(self):
        self.assertEqual([f["part_name"] for f in self.found("dynamics")], ["Alto", "Bass"])
        self.assertIn("staccato / none", self.found("articulation")[0]["message"])
        self.assertEqual(self.found("spelling")[0]["message"], "Double accidental: C##5.")

    def test_clean_score_and_measure_length(self):
        clean = proofread.proofread_score(str(self.clean))
        self.assertEqual(clean["findings"], [], clean["report"])
        short = proofread.proofread_score(str(self.short), checks=["measure_length"])
        self.assertEqual([(f["measure"], f["severity"]) for f in short["findings"]], [(2, "warning")])
        self.assertIn("fills 3 of 4 quarters", short["findings"][0]["message"])

    def test_melisma_and_syncopation(self):
        text = "X:1\nT:Chor\nQ:1/4=90\nM:4/4\nL:1/4\nK:C\n!mp!(c d e) f|c d e f|c B2 c|]\nw: A__ men A__ men Lob Lob Lob Lob\n"
        path = self.dir / "melisma.mscz"
        abc.create_score_from_abc(text, str(path))
        result = proofread.proofread_score(str(path), checks=["melisma_slurs", "syncopation"])
        found = [(f["check"], f["measure"]) for f in result["findings"]]
        self.assertIn(("syncopation", 3), found, result["report"])
        self.assertEqual([f for f in found if f[0] == "melisma_slurs"], [("melisma_slurs", 2)], result["report"])

    def test_arguments(self):
        for kwargs in ({"checks": ["nonsense"]}, {"voice_leading_parts": "some"}, {"max_findings": 0}):
            with self.assertRaises(MuseScoreError):
                proofread.proofread_score(str(self.choir), **kwargs)
        limited = proofread.proofread_score(str(self.choir), max_findings=3)
        self.assertEqual((len(limited["findings"]), limited["truncated"], limited["findings_total"]), (3, True, 25))


if __name__ == "__main__":
    unittest.main()
