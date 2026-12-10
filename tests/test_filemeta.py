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

    def test_restore_backup(self):
        backup = self.dir / "b.mxl"
        scores.export_score(str(self.mscz), str(backup))
        out = self.dir / "restored.mscz"
        result = filemeta.restore_backup(str(backup), str(out))
        self.assertTrue(out.is_file())
        self.assertEqual(result["backup"], str(backup))
        with self.assertRaises(MuseScoreError):
            filemeta.restore_backup(str(self.dir / "missing.mxl"), str(self.dir / "x.mscz"))
        with self.assertRaises(MuseScoreError):
            filemeta.restore_backup(str(self.mscz), str(self.dir / "x.mscz"))             # not a MusicXML backup
        self.assertIn("backups", filemeta.list_backups())

    def test_transpose_for_instrument(self):
        from musescore_mcp import editing
        out = self.dir / "clarinet.musicxml"
        result = editing.transpose_for_instrument(str(self.mscz), str(out), "clarinet_bb")
        self.assertEqual(result["steps"], ["up M2"])
        self.assertIn("<step>D</step>", out.read_text(encoding="utf8"))                 # C4 -> D4 in the first part
        back = self.dir / "back.musicxml"
        editing.transpose_for_instrument(str(out), str(back), "clarinet_bb", "to_concert")
        self.assertIn("<step>C</step>", back.read_text(encoding="utf8"))
        with self.assertRaises(MuseScoreError):
            editing.transpose_for_instrument(str(self.mscz), str(self.dir / "x.mscz"), "trumpet_c")
        with self.assertRaises(MuseScoreError):
            editing.transpose_for_instrument(str(self.mscz), str(self.dir / "x.mscz"), "kazoo")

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


class KeepPartsSystemObjectsTests(unittest.TestCase):
    """The first part leaves: voltas, repeats, rehearsal marks and the tempo move to the kept part, which keeps its triplets and voices."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        attrs = '<attributes><divisions>3</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>'
        tempo = '<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>90</per-minute></metronome></direction-type><sound tempo="90"/></direction>'
        mark = '<direction placement="above"><direction-type><rehearsal>A</rehearsal></direction-type></direction>'
        whole = lambda st: f'<note><pitch><step>{st}</step><octave>4</octave></pitch><duration>12</duration><voice>1</voice><type>whole</type></note>'
        tm = '<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>'
        trip = "".join(f'<note><pitch><step>{st}</step><octave>5</octave></pitch><duration>1</duration><voice>1</voice><type>eighth</type>{tm}</note>' for st in "CDE")
        quarters = "".join(f'<note><pitch><step>G</step><octave>4</octave></pitch><duration>3</duration><voice>1</voice><type>quarter</type></note>' for _ in range(3))
        voice2 = '<backup><duration>12</duration></backup><note><pitch><step>C</step><octave>3</octave></pitch><duration>12</duration><voice>2</voice><type>whole</type></note>'
        fwd = '<barline location="left"><bar-style>heavy-light</bar-style><repeat direction="forward"/></barline>'
        v1 = '<barline location="left"><ending number="1" type="start"/></barline>'
        v1e = '<barline location="right"><bar-style>light-heavy</bar-style><ending number="1" type="stop"/><repeat direction="backward"/></barline>'
        v2 = '<barline location="left"><ending number="2" type="start"/></barline>'
        v2e = '<barline location="right"><ending number="2" type="stop"/></barline>'
        p1 = (f'<measure number="1">{attrs}{tempo}{mark}{fwd}{whole("C")}</measure><measure number="2">{v1}{whole("D")}{v1e}</measure>'
              f'<measure number="3">{v2}{whole("E")}{v2e}</measure>')
        p2 = (f'<measure number="1">{attrs}{trip}{quarters}</measure><measure number="2">{trip}{quarters}{voice2}</measure>'
              f'<measure number="3">{trip}{quarters}</measure>')
        src = self.dir / "k.musicxml"
        src.write_text('<?xml version="1.0"?><score-partwise version="4.0"><work><work-title>Titel</work-title></work><part-list><score-part id="P1"><part-name>A</part-name></score-part><score-part id="P2"><part-name>B</part-name></score-part></part-list>'
                       f'<part id="P1">{p1}</part><part id="P2">{p2}</part></score-partwise>', encoding="utf8")
        self.mscz = self.dir / "k.mscz"
        scores.export_score(str(src), str(self.mscz))

    def tearDown(self):
        self.tmp.cleanup()

    def test_system_objects_move(self):
        out = self.dir / "o.musicxml"
        result = filemeta.export_instruments(str(self.mscz), str(out), parts=[2])
        xml = out.read_text(encoding="utf8")
        self.assertEqual(result["kept_parts"], 1)
        self.assertEqual(xml.count("<time-modification>"), 9)            # three triplets in three bars survived
        self.assertIn("<voice>2</voice>", xml)                            # the second voice survived
        self.assertIn('<sound tempo="90"', xml)                           # tempo moved
        self.assertIn(">A</rehearsal>", xml)                              # rehearsal mark moved
        self.assertIn('<ending number="1"', xml)                          # volta moved
        self.assertIn("Titel", xml)

    def test_move_repeats_and_jumps(self):
        import xml.etree.ElementTree as ET
        src = ET.fromstring('<Staff id="1"><VBox><height>10</height></VBox><Measure><startRepeat/><voice><Tempo><tempo>1.5</tempo></Tempo><Chord><durationType>whole</durationType></Chord></voice></Measure>'
                            '<Measure><endRepeat>2</endRepeat><Marker><label>fine</label></Marker><voice><Chord><durationType>whole</durationType></Chord></voice></Measure></Staff>')
        dst = ET.fromstring('<Staff id="2"><Measure><voice><Chord><durationType>whole</durationType></Chord></voice></Measure>'
                            '<Measure><voice><Chord><durationType>whole</durationType></Chord></voice></Measure></Staff>')
        moved = filemeta._move_system_objects(src, dst)
        self.assertEqual(moved, 5)
        self.assertIsNotNone(dst.find("VBox"))
        first, second = dst.findall("Measure")
        self.assertIsNotNone(first.find("startRepeat"))
        self.assertIsNotNone(first.find("voice/Tempo"))
        self.assertEqual(second.findtext("endRepeat"), "2")
        self.assertIsNotNone(second.find("Marker"))
        self.assertIsNone(src.find("Measure/startRepeat"))


def _measures(*specs):
    import xml.etree.ElementTree as ET
    return [ET.fromstring(f"<Measure>{spec}</Measure>") for spec in specs]


VOLTA1 = '<voice><Spanner type="Volta"><Volta><endings>1</endings></Volta><next><location><measures>1</measures></location></next></Spanner></voice>'
VOLTA2 = '<voice><Spanner type="Volta"><Volta><endings>2</endings></Volta><next><location><measures>1</measures></location></next></Spanner></voice>'


class PlayingOrderTests(unittest.TestCase):
    def test_repeat(self):
        m = _measures("<startRepeat/>", "<endRepeat>3</endRepeat>", "")
        self.assertEqual(filemeta.playing_order(m), [0, 1, 0, 1, 0, 1, 2])

    def test_volta(self):
        m = _measures("<startRepeat/>", "<endRepeat>2</endRepeat>" + VOLTA1, VOLTA2, "")
        self.assertEqual(filemeta.playing_order(m), [0, 1, 0, 2, 3])

    def test_two_sections(self):
        m = _measures("<startRepeat/>", "<endRepeat>2</endRepeat>", "<startRepeat/>", "<endRepeat>2</endRepeat>")
        self.assertEqual(filemeta.playing_order(m), [0, 1, 0, 1, 2, 3, 2, 3])

    def test_da_capo_al_fine(self):
        m = _measures("<startRepeat/>", "<endRepeat>2</endRepeat>" + VOLTA1, VOLTA2, "<Marker><label>fine</label></Marker>",
                      "<Jump><jumpTo>start</jumpTo><playUntil>fine</playUntil><continueAt></continueAt></Jump>")
        self.assertEqual(filemeta.playing_order(m), [0, 1, 0, 2, 3, 4, 0, 2, 3])

    def test_dal_segno_al_coda(self):
        m = _measures("", "<Marker><label>segno</label></Marker>", "<Marker><label>coda</label></Marker>",
                      "<Jump><jumpTo>segno</jumpTo><playUntil>coda</playUntil><continueAt>codab</continueAt></Jump>", "<Marker><label>codab</label></Marker>")
        self.assertEqual(filemeta.playing_order(m), [0, 1, 2, 3, 1, 2, 4])


if __name__ == "__main__":
    unittest.main()
