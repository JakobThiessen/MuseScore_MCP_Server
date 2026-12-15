"""Instrument ranges: findings per part, transposing instruments, coloured copy, bundled fallback list."""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, ranges, scores
from musescore_mcp.errors import MuseScoreError

CHOIR = ('X:1\nM:4/4\nL:1/4\nV:S name="Soprano"\nV:B name="Bass" clef=bass\nK:C\n'
         "V:S\nc d b d'|c'4|]\nV:B\nC, E, G, C|E,,4|]\n")
CLARINET = """<?xml version="1.0" encoding="UTF-8"?>
<score-partwise version="4.0"><part-list><score-part id="P1"><part-name>Clarinet</part-name>
<score-instrument id="P1-I1"><instrument-name>Clarinet</instrument-name><instrument-sound>wind.reed.clarinet.bflat</instrument-sound></score-instrument></score-part></part-list>
<part id="P1"><measure number="1"><attributes><divisions>1</divisions><key><fifths>2</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time>
<clef><sign>G</sign><line>2</line></clef><transpose><diatonic>-1</diatonic><chromatic>-2</chromatic></transpose></attributes>
<note><pitch><step>D</step><octave>3</octave></pitch><duration>2</duration><type>half</type></note>
<note><pitch><step>E</step><octave>3</octave></pitch><duration>2</duration><type>half</type></note></measure></part></score-partwise>"""


class RangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.choir = cls.dir / "choir.mscz"
        abc.create_score_from_abc(CHOIR, str(cls.choir))
        (cls.dir / "cl.musicxml").write_text(CLARINET, encoding="utf-8")
        cls.clarinet = cls.dir / "cl.mscz"
        scores.export_score(str(cls.dir / "cl.musicxml"), str(cls.clarinet))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pitch_names(self):
        self.assertEqual([ranges.pitch_name(60), ranges.pitch_name(70, 12), ranges.pitch_name(70, 24), ranges.pitch_name(60, 26)],
                         ["C4", "Bb4", "A#4", "B#3"])

    def test_choir_findings(self):
        result = ranges.check_instrument_ranges(str(self.choir))
        soprano, bass = result["parts"]
        self.assertEqual((soprano["instrument_id"], soprano["range_amateur"], soprano["range_professional"]), ("soprano", ["C4", "G5"], ["C4", "C6"]))
        self.assertEqual((soprano["lowest"], soprano["highest"], bass["lowest"]), ("C5", "D6", "E2"))
        found = [(f["part"], f["measure"], f["beat"], f["pitch"], f["level"], f["direction"]) for f in result["findings"]]
        self.assertEqual(found, [(1, 1, 2.0, "B5", "outside_amateur", "too_high"), (1, 1, 3.0, "D6", "outside_professional", "too_high"),
                                 (1, 2, 0.0, "C6", "outside_amateur", "too_high"), (2, 2, 0.0, "E2", "outside_amateur", "too_low")])
        professional = ranges.check_instrument_ranges(str(self.choir), level="professional")
        self.assertEqual([f["pitch"] for f in professional["findings"]], ["D6"])

    def test_transposing_instrument(self):
        result = ranges.check_instrument_ranges(str(self.clarinet))
        self.assertEqual(result["parts"][0]["transposition_semitones"], -2)
        self.assertEqual([(f["pitch"], f["written_pitch"], f["level"]) for f in result["findings"]], [("C3", "D3", "outside_professional")])

    def test_coloured_copy(self):
        out = self.dir / "marked.mscz"
        result = ranges.check_instrument_ranges(str(self.choir), str(out))
        self.assertEqual(result["coloured_notes"], 4)
        with zipfile.ZipFile(out) as archive:
            text = archive.read([n for n in archive.namelist() if n.endswith(".mscx")][0]).decode("utf-8")
        self.assertEqual(text.count('<color r="220" g="0" b="0"'), 1)
        self.assertEqual(text.count('<color r="230" g="140" b="0"'), 3)
        with self.assertRaises(MuseScoreError) as caught:
            ranges.check_instrument_ranges(str(self.choir), str(out))
        self.assertEqual(caught.exception.code, "file_exists")

    def test_bundled_list_fallback(self):
        with mock.patch.object(ranges, "_instrument_files", return_value=[]):
            table, source = ranges.instrument_table()
        self.assertIn("bundled", source)
        self.assertEqual((table["bb-clarinet"]["amateur"], table["bb-clarinet"]["professional"]), ((50, 89), (50, 94)))
        self.assertTrue(table["snare-drum"]["drumset"])


if __name__ == "__main__":
    unittest.main()
