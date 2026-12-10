import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import measure_repeat, scores  # noqa: E402
from musescore_mcp.errors import MuseScoreError  # noqa: E402


def _bar(number, step, attrs=""):
    return f'<measure number="{number}">{attrs}<note><pitch><step>{step}</step><octave>4</octave></pitch><duration>4</duration><type>whole</type></note></measure>'


class MeasureRepeatTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        attrs = '<attributes><divisions>1</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>'
        steps = "CCDEDE"
        bars = "".join(_bar(i + 1, s, attrs if i == 0 else "") for i, s in enumerate(steps))
        src = self.dir / "s.musicxml"
        src.write_text('<?xml version="1.0"?><score-partwise version="4.0"><part-list><score-part id="P1"><part-name>A</part-name></score-part></part-list>'
                       f'<part id="P1">{bars}</part></score-partwise>', encoding="utf8")
        self.mscz = self.dir / "s.mscz"
        scores.export_score(str(src), str(self.mscz))

    def tearDown(self):
        self.tmp.cleanup()

    def test_signs(self):
        out = self.dir / "o.mscz"
        result = measure_repeat.add_measure_repeats(str(self.mscz), str(out), [{"first_measure": 2, "size": 1}, {"first_measure": 5, "size": 2}])
        self.assertEqual(len(result["groups"]), 2)
        x = self.dir / "o.musicxml"
        scores.export_score(str(out), str(x))
        xml = x.read_text(encoding="utf8")
        self.assertEqual(len(re.findall(r"<measure-repeat[ >][^<]*", xml)) >= 2, True, xml[:200])
        self.assertIn('type="start"', xml)

    def test_errors(self):
        for bad in ([{"first_measure": 3, "size": 1}],        # bar 3 (D) differs from bar 2 (C)
                    [{"first_measure": 1, "size": 1}],        # nothing in front
                    [{"first_measure": 2, "size": 4}]):
            with self.assertRaises(MuseScoreError):
                measure_repeat.add_measure_repeats(str(self.mscz), str(self.dir / "x.mscz"), bad)
        forced = measure_repeat.add_measure_repeats(str(self.mscz), str(self.dir / "f.mscz"), [{"first_measure": 3, "size": 1}], force=True)
        self.assertEqual(forced["groups"], [{"first_measure": 3, "size": 1}])


class TupletAndVoiceTests(unittest.TestCase):
    """Bars with a triplet and with a second voice are replaced; auto finds the groups."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        attrs = '<attributes><divisions>3</divisions><key><fifths>0</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>'

        def trip(step, first):
            tm = '<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>'
            tuplet = {0: '<notations><tuplet type="start"/></notations>', 2: '<notations><tuplet type="stop"/></notations>'}
            out = ""
            for i, st in enumerate(step):
                out += f'<note><pitch><step>{st}</step><octave>4</octave></pitch><duration>1</duration><voice>1</voice><type>eighth</type>{tm}{tuplet.get(i, "")}</note>'
            return out

        def quarters(*steps):
            return "".join(f'<note><pitch><step>{st}</step><octave>4</octave></pitch><duration>3</duration><voice>1</voice><type>quarter</type></note>' for st in steps)

        voice2 = '<backup><duration>12</duration></backup><note><pitch><step>C</step><octave>3</octave></pitch><duration>12</duration><voice>2</voice><type>whole</type></note>'
        bar_a = trip("CDE", True) + quarters("F", "G", "A")
        bar_b = quarters("E", "E", "E", "E") + voice2
        bars = (f'<measure number="1">{attrs}{bar_a}</measure><measure number="2">{bar_a}</measure>'
                f'<measure number="3">{bar_b}</measure><measure number="4">{bar_b}</measure>')
        src = self.dir / "t.musicxml"
        src.write_text('<?xml version="1.0"?><score-partwise version="4.0"><part-list><score-part id="P1"><part-name>A</part-name></score-part></part-list>'
                       f'<part id="P1">{bars}</part></score-partwise>', encoding="utf8")
        self.mscz = self.dir / "t.mscz"
        scores.export_score(str(src), str(self.mscz))

    def tearDown(self):
        self.tmp.cleanup()

    def test_auto(self):
        out = self.dir / "a.mscz"
        result = measure_repeat.add_measure_repeats(str(self.mscz), str(out), auto=True)
        self.assertEqual(result["groups"], [{"first_measure": 2, "size": 1}, {"first_measure": 4, "size": 1}])
        self.assertIn("voice 2", result["dropped_content"])
        x = self.dir / "a.musicxml"
        scores.export_score(str(out), str(x))
        self.assertGreaterEqual(len(re.findall(r"<measure-repeat[ >]", x.read_text(encoding="utf8"))), 2)
        with self.assertRaises(MuseScoreError):
            measure_repeat.add_measure_repeats(str(self.mscz), str(self.dir / "x.mscz"))              # neither groups nor auto
        with self.assertRaises(MuseScoreError):
            measure_repeat.add_measure_repeats(str(self.mscz), str(self.dir / "x.mscz"), auto=True, sizes=[3])


if __name__ == "__main__":
    unittest.main()
