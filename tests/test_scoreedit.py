import re
import tempfile
import unittest
from pathlib import Path

from musescore_mcp import musescore, scoreedit, scores, spanners
from musescore_mcp.errors import MuseScoreError


def _note(step, typ="quarter", dur=1, extra=""):
    return f'<note><pitch><step>{step}</step><octave>4</octave></pitch><duration>{dur}</duration><type>{typ}</type>{extra}</note>'


class FileEditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        src = self.dir / "src.musicxml"
        m = lambda n, body: f'<measure number="{n}">{body}</measure>'
        attrs = '<attributes><divisions>1</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>'
        src.write_text('<?xml version="1.0" encoding="UTF-8"?><score-partwise version="4.0"><part-list><score-part id="P1"><part-name>Piano</part-name></score-part></part-list><part id="P1">'
                       + m(1, attrs + "".join(_note(s) for s in "CDEF")) + m(2, "".join(_note(s) for s in "GABC")) + m(3, _note("D", "whole", 4)) + m(4, _note("E", "whole", 4))
                       + m(5, _note("F", "whole", 4)) + '</part></score-partwise>', encoding="utf8")
        self.mscz = self.dir / "src.mscz"
        scores.export_score(str(src), str(self.mscz))

    def tearDown(self):
        self.tmp.cleanup()

    def _xml(self, path):
        x = self.dir / (path.stem + ".musicxml")
        scores.export_score(str(path), str(x), overwrite=True)
        return {int(m.group(1)): m.group(0) for m in re.finditer(r'<measure number="(\d+)".*?</measure>', x.read_text(encoding="utf8"), re.S)}

    def test_barlines(self):
        out = self.dir / "b.mscz"
        scoreedit.set_barlines(str(self.mscz), str(out), [{"measure": 1, "style": "double"}, {"measure": 2, "style": "dashed"}, {"measure": 3, "style": "dotted"}, {"measure": 5, "style": "final"}])
        measures = self._xml(out)
        self.assertIn("<bar-style>light-light</bar-style>", measures[1])
        self.assertIn("<bar-style>dashed</bar-style>", measures[2])
        self.assertIn("<bar-style>dotted</bar-style>", measures[3])
        self.assertIn("<bar-style>light-heavy</bar-style>", measures[5])
        with self.assertRaises(MuseScoreError):
            scoreedit.set_barlines(str(self.mscz), str(self.dir / "x.mscz"), [{"measure": 9, "style": "double"}])

    def test_glissando(self):
        out = self.dir / "g.mscz"
        result = spanners.add_spanners(str(self.mscz), str(out), glissandi=[{"measure": 1, "beat": 0, "to_measure": 1, "to_beat": 2}, {"measure": 1, "beat": 3, "to_measure": 2, "to_beat": 0, "style": "wavy"}])
        self.assertEqual(result["verified_in_musescore"].get("Glissando"), 2)
        with self.assertRaises(MuseScoreError):
            spanners.add_spanners(str(self.mscz), str(self.dir / "x.mscz"), glissandi=[{"measure": 1, "beat": 0.5, "to_beat": 2}])

    def test_glissando_chord_and_tuplet(self):
        d = self.dir
        tm = "<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>"
        def n(s, typ="quarter", dur=2, extra="", chord=False):
            return f'<note>{"<chord/>" if chord else ""}<pitch><step>{s}</step><octave>4</octave></pitch><duration>{dur}</duration><type>{typ}</type>{extra}</note>'
        attrs = '<attributes><divisions>2</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>'
        m1 = attrs + n("C", "half", 4) + n("E", "half", 4, chord=True) + n("D", "half", 4) + n("F", "half", 4, chord=True)
        m2 = "".join(n(s, "eighth", 1, tm) for s in "CDE") + "".join(n(s) for s in "FGA")
        src = d / "t.musicxml"
        src.write_text('<?xml version="1.0"?><score-partwise version="4.0"><part-list><score-part id="P1"><part-name>P</part-name></score-part></part-list><part id="P1">'
                       f'<measure number="1">{m1}</measure><measure number="2">{m2}</measure></part></score-partwise>', encoding="utf8")
        mz = d / "t.mscz"
        scores.export_score(str(src), str(mz))
        out = d / "tg.mscz"
        result = spanners.add_spanners(str(mz), str(out), glissandi=[
            {"measure": 1, "beat": 0, "to_measure": 1, "to_beat": 2, "note": 2, "to_note": 2},
            {"measure": 2, "beat": 0, "to_measure": 2, "to_beat": 1 / 3},
            {"measure": 2, "beat": 1 / 3, "to_measure": 2, "to_beat": 2 / 3},
            {"measure": 2, "beat": 2 / 3, "to_measure": 2, "to_beat": 1}])
        self.assertEqual(result["verified_in_musescore"].get("Glissando"), 4)
        x = d / "tg.musicxml"
        scores.export_score(str(out), str(x))
        xml = x.read_text(encoding="utf8")
        self.assertEqual(len(re.findall(r'<slide [^>]*type="start"', xml)), 4)
        # chord glissando joins the second chord notes (E4 -> F4)
        notes = re.findall(r"<note[ >].*?</note>", xml, re.S)
        self.assertIn("<chord/>", notes[1]); self.assertIn('type="start"', notes[1])
        self.assertIn("<step>F</step>", notes[3]); self.assertIn('type="stop"', notes[3])

    def test_glissando_two_voices(self):
        d = self.dir
        tm = "<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>"
        def n(s, o, typ, dur, v, extra=""):
            return f'<note><pitch><step>{s}</step><octave>{o}</octave></pitch><duration>{dur}</duration><voice>{v}</voice><type>{typ}</type>{extra}</note>'
        attrs = '<attributes><divisions>2</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>'
        v1 = n("G", 5, "half", 4, 1) + n("A", 5, "half", 4, 1)
        v2 = "".join(n(s, 4, "eighth", 1, 2, tm) for s in "CDE") + "".join(n(s, 4, "quarter", 2, 2) for s in "FGA")
        src = d / "v.musicxml"
        src.write_text('<?xml version="1.0"?><score-partwise version="4.0"><part-list><score-part id="P1"><part-name>P</part-name></score-part></part-list><part id="P1">'
                       f'<measure number="1">{attrs}{v1}<backup><duration>8</duration></backup>{v2}</measure></part></score-partwise>', encoding="utf8")
        mz = d / "v.mscz"
        scores.export_score(str(src), str(mz))
        out = d / "vg.mscz"
        result = spanners.add_spanners(str(mz), str(out), glissandi=[
            {"measure": 1, "beat": 0, "to_measure": 1, "to_beat": 2, "voice": 1},
            {"measure": 1, "beat": 0, "to_measure": 1, "to_beat": 1 / 3, "voice": 2},
            {"measure": 1, "beat": 1 / 3, "to_measure": 1, "to_beat": 2 / 3, "voice": 2},
            {"measure": 1, "beat": 2 / 3, "to_measure": 1, "to_beat": 1, "voice": 2}])
        self.assertEqual(result["verified_in_musescore"].get("Glissando"), 4)
        x = d / "vg.musicxml"
        scores.export_score(str(out), str(x))
        xml = x.read_text(encoding="utf8")
        self.assertEqual(len(re.findall(r'<slide [^>]*type="start"', xml)), 4)
        first = re.findall(r"<note[ >].*?</note>", xml, re.S)[0]
        self.assertIn("<voice>1</voice>", first); self.assertIn('type="start"', first)

    def test_ghost_notes(self):
        out = self.dir / "n.mscz"
        version = musescore.version() if hasattr(musescore, "version") else ""
        try:
            scoreedit.add_ghost_notes(str(self.mscz), str(out), [{"measure": 1, "beat": 1}, {"measure": 2, "beat": 3}])
        except MuseScoreError as error:
            if error.code == "unsupported_format" and "version 4.60" in error.message:
                self.skipTest("score written by MuseScore 4.6 (needs 4.7 format)")
            raise
        measures = self._xml(out)
        self.assertEqual(measures[1].count('parentheses="yes"'), 1)
        self.assertEqual(measures[2].count('parentheses="yes"'), 1)

    def test_delete_measures(self):
        out = self.dir / "d.mscz"
        result = scoreedit.delete_measures(str(self.mscz), str(out), 3, 4)
        self.assertEqual(result["measures_in_result"], 3)
        measures = self._xml(out)
        self.assertEqual(sorted(measures), [1, 2, 3])
        self.assertIn("<step>F</step>", measures[3])
        for bad in ((1, 2), (2, 9)):
            with self.assertRaises(MuseScoreError):
                scoreedit.delete_measures(str(self.mscz), str(self.dir / "x.mscz"), *bad)
        # a hairpin that crosses the range border blocks the deletion
        marked = self.dir / "h.mscz"
        spanners.add_spanners(str(self.mscz), str(marked), hairpins=[{"kind": "crescendo", "measure": 2, "to_measure": 4}])
        with self.assertRaises(MuseScoreError):
            scoreedit.delete_measures(str(marked), str(self.dir / "y.mscz"), 3, 3)


if __name__ == "__main__":
    unittest.main()
