import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from musescore_mcp import analysis
from musescore_mcp.errors import MuseScoreError
from test_filemeta import FileMetaTests  # noqa: E402


class AnalysisTests(FileMetaTests):
    def test_list_instruments(self):
        try:
            result = analysis.list_instruments("violin", 50)
        except MuseScoreError as error:
            if getattr(error, "code", "") == "not_found" or "not_found" in str(error):
                self.skipTest("instruments.xml is not a file in this MuseScore build")
            raise
        self.assertTrue(any(i["id"] == "violin" for i in result["instruments"]))
        self.assertEqual(analysis.list_instruments("zzzz-none")["count"], 0)

    def test_chord_names(self):
        self.assertEqual(analysis._chord_name([60, 64, 67]), "C")
        self.assertEqual(analysis._chord_name([57, 60, 64]), "Am")
        self.assertEqual(analysis._chord_name([55, 59, 62, 65]), "G7")
        self.assertEqual(analysis._chord_name([64, 67, 72]), "C/E")
        self.assertIsNone(analysis._chord_name([60, 72]))

    def test_harmony(self):
        # parts A,B,C hold C-E-G in measure 1 and D-F-A in measure 2
        result = analysis.analyze_harmony(str(self.mscz))
        self.assertEqual([c["chord"] for c in result["chords"]], ["C", "Dm"])
        with self.assertRaises(MuseScoreError):
            analysis.analyze_harmony(str(self.mscz), measure_from=9)

    # inherited tests of FileMetaTests are not repeated here
    test_metadata = test_tempo = test_keep_parts = None


if __name__ == "__main__":
    unittest.main()
