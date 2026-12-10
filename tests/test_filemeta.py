import re
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import filemeta, scores
from musescore_mcp.errors import MuseScoreError


def _note(step, duration=4, typ="whole"):
    return f'<note><pitch><step>{step}</step><octave>4</octave></pitch><duration>{duration}</duration><type>{typ}</type></note>'


class FileMetaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        attrs = '<attributes><divisions>1</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>'
        tempo = '<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>100</per-minute></metronome></direction-type><sound tempo="100"/></direction>'
        src = self.dir / "src.musicxml"
        src.write_text('<?xml version="1.0"?><score-partwise version="4.0"><work><work-title>Alt</work-title></work><identification><creator type="composer">Alter</creator></identification>'
                       '<part-list><score-part id="P1"><part-name>A</part-name></score-part><score-part id="P2"><part-name>B</part-name></score-part><score-part id="P3"><part-name>C</part-name></score-part></part-list>'
                       f'<part id="P1"><measure number="1">{attrs}{tempo}{_note("C")}</measure><measure number="2">{_note("D")}</measure></part>'
                       f'<part id="P2"><measure number="1">{attrs}{_note("E")}</measure><measure number="2">{_note("F")}</measure></part>'
                       f'<part id="P3"><measure number="1">{attrs}{_note("G")}</measure><measure number="2">{_note("A")}</measure></part></score-partwise>', encoding="utf8")
        self.mscz = self.dir / "src.mscz"
        scores.export_score(str(src), str(self.mscz))

    def tearDown(self):
        self.tmp.cleanup()

    def _xml(self, path):
        x = self.dir / (path.stem + ".musicxml")
        scores.export_score(str(path), str(x), overwrite=True)
        return x.read_text(encoding="utf8")

    def test_metadata(self):
        out = self.dir / "m.mscz"
        result = filemeta.set_metadata(str(self.mscz), str(out), {"title": "Neuer Titel", "composer": "Neue Komponistin", "arranger": "Ich"})
        self.assertEqual(result["tags_set"]["workTitle"], "Neuer Titel")
        xml = self._xml(out)
        self.assertIn("<work-title>Neuer Titel</work-title>", xml)
        self.assertIn("Neue Komponistin", xml)
        with self.assertRaises(MuseScoreError):
            filemeta.set_metadata(str(self.mscz), str(self.dir / "x.mscz"), {"bad name": "x"})

    def test_tempo(self):
        out = self.dir / "t.mscz"
        result = filemeta.set_tempo(str(self.mscz), str(out), 1, 132)   # replaces the 100 at measure 1
        self.assertTrue(result["replaced"])
        xml = self._xml(out)
        self.assertEqual(re.findall(r'<sound tempo="([\d.]+)"', xml), ["132"])
        out2 = self.dir / "t2.mscz"
        filemeta.set_tempo(str(self.mscz), str(out2), 2, 60, text="Largo")
        tempos = re.findall(r'<sound tempo="([\d.]+)"', self._xml(out2))
        self.assertEqual(sorted(tempos), ["100", "60"])
        out3 = self.dir / "t3.mscz"
        filemeta.set_tempo(str(self.mscz), str(out3), 2, 60, unit="half")   # 60 half notes per minute = 120 quarters
        self.assertIn("120", re.findall(r'<sound tempo="([\d.]+)"', self._xml(out3)))
        for bad in ((1, 5, 1.5), (9, 100, 0)):
            with self.assertRaises(MuseScoreError):
                filemeta.set_tempo(str(self.mscz), str(self.dir / "x.mscz"), bad[0], bad[1], bad[2])

    def test_keep_parts(self):
        out = self.dir / "k.mscz"
        result = filemeta.keep_parts(str(self.mscz), str(out), [1, 3])
        self.assertEqual(result["kept_parts"], 2)
        xml = self._xml(out)
        self.assertEqual(re.findall(r"<part-name>(.*?)</part-name>", xml), ["A", "C"])
        self.assertIn("<step>G</step>", xml)
        self.assertNotIn("<step>E</step>", xml)
        for bad in ([1, 9], [1, 1], []):
            with self.assertRaises(MuseScoreError):
                filemeta.keep_parts(str(self.mscz), str(self.dir / "x.mscz"), bad)

    def test_keep_without_first_part(self):
        # part 1 holds the tempo mark and title frame: they must move to the new first staff
        out = self.dir / "k2.mscz"
        result = filemeta.keep_parts(str(self.mscz), str(out), None, False, staves=[3])
        self.assertEqual(result["kept_parts"], 1)
        self.assertGreaterEqual(result["system_objects_moved"], 2)
        xml = self._xml(out)
        self.assertEqual(re.findall(r"<part-name[^>]*>(.*?)</part-name>", xml), ["C"])
        self.assertIn("<step>G</step>", xml)
        self.assertIn("Alt", xml)
        self.assertEqual(re.findall(r'<sound tempo="([\d.]+)"', xml), ["100"])
        with self.assertRaises(MuseScoreError):
            filemeta.keep_parts(str(self.mscz), str(self.dir / "x.mscz"), [1], False, staves=[1])

    def test_export_instruments(self):
        out = self.dir / "only_b.musicxml"
        result = filemeta.export_instruments(str(self.mscz), str(out), parts=[2])
        self.assertEqual(result["kept_parts"], 1)
        xml = out.read_text(encoding="utf8")
        self.assertIn("<step>E</step>", xml)
        self.assertNotIn("<step>C</step>", xml)


class FrameAndNumberingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        attrs = '<attributes><divisions>1</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>'
        def mark(text):
            return f'<direction placement="above"><direction-type><rehearsal>{text}</rehearsal></direction-type></direction>'
        fwd = '<barline location="left"><bar-style>heavy-light</bar-style><repeat direction="forward"/></barline>'
        back = '<barline location="right"><bar-style>light-heavy</bar-style><repeat direction="backward"/></barline>'
        measures = (f'<measure number="1">{attrs}{mark("A")}{fwd}{_note("C")}</measure><measure number="2">{_note("D")}{back}</measure>'
                    f'<measure number="3">{mark("B")}{_note("E")}</measure><measure number="4">{_note("F")}</measure>')
        src = self.dir / "r.musicxml"
        src.write_text('<?xml version="1.0"?><score-partwise version="4.0"><part-list><score-part id="P1"><part-name>A</part-name></score-part></part-list>'
                       f'<part id="P1">{measures}</part></score-partwise>', encoding="utf8")
        self.mscz = self.dir / "r.mscz"
        scores.export_score(str(src), str(self.mscz))

    def tearDown(self):
        self.tmp.cleanup()

    def test_text_frame_structure(self):
        out = self.dir / "f.mscz"
        result = filemeta.add_text_frame(str(self.mscz), str(out), text="Song form", position="end", structure=True)
        self.assertEqual(result["sections"], 2)
        x = self.dir / "f.musicxml"
        scores.export_score(str(out), str(x))
        xml = x.read_text(encoding="utf8")
        self.assertIn("A: measure 1-2", xml)
        self.assertIn("B: measure 3-4", xml)
        with self.assertRaises(MuseScoreError):
            filemeta.add_text_frame(str(self.mscz), str(self.dir / "x.mscz"), text="", position="end")

    def test_number_bars_as_played(self):
        out = self.dir / "n.mscz"
        result = filemeta.number_bars_as_played(str(self.mscz), str(out))
        self.assertEqual(result["offsets"], [{"from_measure": 3, "offset": 2}])
        x = self.dir / "n.musicxml"
        scores.export_score(str(out), str(x))
        self.assertEqual(re.findall(r'<measure number="(\d+)"', x.read_text(encoding="utf8")), ["1", "2", "5", "6"])


if __name__ == "__main__":
    unittest.main()
