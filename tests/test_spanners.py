import tempfile
import unittest
import zipfile
from pathlib import Path

from musescore_mcp import scores, spanners
from musescore_mcp.errors import MuseScoreError


class SpannerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = self.dir / "src.musicxml"
        notes = lambda step, n, typ, dur: "".join(f'<note><pitch><step>{step}</step><octave>4</octave></pitch><duration>{dur}</duration><type>{typ}</type></note>' for _ in range(n))
        self.src.write_text('<?xml version="1.0" encoding="UTF-8"?><score-partwise version="4.0"><part-list><score-part id="P1"><part-name>Piano</part-name></score-part></part-list><part id="P1">'
                            '<measure number="1"><attributes><divisions>1</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>' + notes("C", 4, "quarter", 1) + '</measure>'
                            '<measure number="2">' + notes("D", 1, "whole", 4) + '</measure><measure number="3">' + notes("E", 1, "whole", 4) + '</measure>'
                            '<measure number="4">' + notes("F", 4, "quarter", 1) + '</measure></part></score-partwise>', encoding="utf8")
        self.mscz = self.dir / "src.mscz"
        scores.export_score(str(self.src), str(self.mscz))

    def tearDown(self):
        self.tmp.cleanup()

    def test_volta_and_hairpins_roundtrip(self):
        out = self.dir / "out.mscz"
        before = self.mscz.read_bytes()
        result = spanners.add_spanners(str(self.mscz), str(out),
                                       voltas=[{"measure_from": 2, "measure_to": 2, "endings": [1], "closed": True, "repeat_end": True},
                                               {"measure_from": 3, "measure_to": 3, "endings": [2], "closed": False}],
                                       hairpins=[{"kind": "crescendo", "measure": 1, "beat": 1, "to_measure": 1, "to_beat": 3},
                                                 {"kind": "diminuendo", "measure": 4, "beat": 0, "to_measure": 4}])
        self.assertEqual(self.mscz.read_bytes(), before)                                   # source untouched
        counts = result["verified_in_musescore"]
        self.assertEqual((counts.get("Volta"), counts.get("HairPin")), (2, 2))
        xml = self.dir / "o.musicxml"
        scores.export_score(str(out), str(xml))
        import re
        measures = {int(m.group(1)): m.group(0) for m in re.finditer(r'<measure number="(\d+)".*?</measure>', xml.read_text(encoding="utf8"), re.S)}
        sequence = lambda body: ["w:" + a if a else "n" for a in re.findall(r'<note[ >]|<wedge type="(\w+)"', body)]
        self.assertEqual(sequence(measures[1]), ["n", "w:crescendo", "n", "n", "w:stop", "n"])      # beat 2 .. beat 4
        self.assertIn('<ending number="1" type="start"', measures[2])
        self.assertIn('<repeat direction="backward"', measures[2])
        self.assertIn('<ending number="2" type="discontinue"', measures[3])
        self.assertTrue(sequence(measures[4])[0] == "w:diminuendo" and sequence(measures[4])[-1] == "w:stop")
        with zipfile.ZipFile(out) as z:
            self.assertIn("<endRepeat>2</endRepeat>", z.read([n for n in z.namelist() if n.endswith(".mscx")][0]).decode())

    def test_validation(self):
        out = self.dir / "o.mscz"
        with self.assertRaises(MuseScoreError):
            spanners.add_spanners(str(self.mscz), str(out))
        with self.assertRaises(MuseScoreError):
            spanners.add_spanners(str(self.mscz), str(out), hairpins=[{"kind": "crescendo", "measure": 1, "beat": 0.5, "to_beat": 2}])   # not on a note start
        with self.assertRaises(MuseScoreError):
            spanners.add_spanners(str(self.mscz), str(out), voltas=[{"measure_from": 3, "measure_to": 9, "endings": [1]}])
        with self.assertRaises(MuseScoreError):
            spanners.add_spanners(str(self.mscz), str(self.mscz), voltas=[{"measure_from": 1, "measure_to": 1, "endings": [1]}])
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
