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


if __name__ == "__main__":
    unittest.main()
