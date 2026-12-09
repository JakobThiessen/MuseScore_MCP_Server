"""Structure analysis on hand-made MusicXML (no MuseScore needed for .musicxml input)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import structure  # noqa: E402
from musescore_mcp.errors import MuseScoreError  # noqa: E402


def note(step, octave=4, duration=4):
    return f"<note><pitch><step>{step}</step><octave>{octave}</octave></pitch><duration>{duration}</duration><voice>1</voice></note>"


def measure(number, content, extra=""):
    return f'<measure number="{number}">{extra}{content}</measure>'


FORWARD = '<barline location="left"><repeat direction="forward"/></barline>'
BACKWARD = '<barline location="right"><ending number="1" type="stop"/><repeat direction="backward" times="3"/></barline>'
ATTR = "<attributes><key><fifths>2</fifths></key><time><beats>3</beats><beat-type>4</beat-type></time></attributes>"
DIRS = ('<direction><direction-type><segno/></direction-type></direction>'
        '<direction><direction-type><words>D.S. al Coda</words></direction-type><sound dalsegno="segno" tempo="90"/></direction>'
        '<direction><direction-type><rehearsal>A</rehearsal></direction-type></direction>')
VOLTA = '<barline location="left"><ending number="1, 2" type="start"/></barline>'


def write(body):
    handle = tempfile.NamedTemporaryFile("w", suffix=".musicxml", delete=False, encoding="utf8")
    handle.write(f'<?xml version="1.0"?><score-partwise><part-list/><part id="P1">{body}</part></score-partwise>')
    handle.close()
    return handle.name


class StructureTests(unittest.TestCase):
    def test_structure_features(self):
        path = write(measure(1, note("C"), ATTR + FORWARD + DIRS) + measure(2, note("D"), VOLTA + BACKWARD) + measure(3, note("E")))
        result = structure.score_structure(path)
        by_measure = {m["measure"]: m for m in result["measures"]}
        self.assertEqual(result["measures_total"], 3)
        self.assertNotIn(3, by_measure)
        self.assertEqual(by_measure[1]["time"], "3/4")
        self.assertEqual(by_measure[1]["key_fifths"], 2)
        self.assertTrue(by_measure[1]["repeat_start"])
        self.assertEqual(by_measure[1]["tempo"], 90.0)
        self.assertIn("segno", by_measure[1]["marks"])
        self.assertIn("dalsegno=segno", by_measure[1]["marks"])
        self.assertEqual(by_measure[1]["words"], ["D.S. al Coda"])
        self.assertEqual(by_measure[1]["rehearsal"], ["A"])
        glyph = structure.score_structure(write(measure(1, note("C"), '<direction><direction-type><words></words></direction-type></direction>')))
        self.assertEqual(glyph["measures"][0]["marks"], ["coda"])
        self.assertNotIn("words", glyph["measures"][0])
        self.assertEqual(by_measure[2]["volta"], "1, 2")
        self.assertTrue(by_measure[2]["repeat_end"])
        self.assertEqual(by_measure[2]["repeat_times"], 3)

    def test_transposition_of_part(self):
        path = write(measure(1, note("C"), "<attributes><transpose><diatonic>-1</diatonic><chromatic>-2</chromatic></transpose></attributes>"))
        self.assertEqual(structure.score_structure(path)["transposition"], {"chromatic": -2, "diatonic": -1})
        self.assertNotIn("transposition", structure.score_structure(write(measure(1, note("C")))))

    def test_repeated_blocks_and_identical_measures(self):
        a, b, c = note("C"), note("D"), note("E")
        # A B A B C C C D(rest) -> block AB x2 at 1-4, block C x3 at 5-7
        body = "".join(measure(i + 1, x) for i, x in enumerate([a, b, a, b, c, c, c, "<note><rest/><duration>4</duration></note>"]))
        result = structure.find_repeated_measures(write(body))
        self.assertEqual(result["repeated_blocks"][0], {"start": 1, "length": 2, "occurrences": 2, "measures": "1-4"})
        self.assertEqual(result["repeated_blocks"][1]["start"], 5)
        self.assertEqual(result["repeated_blocks"][1]["occurrences"], 3)
        self.assertEqual(len(result["repeated_blocks"]), 2)
        self.assertIn({"measures": [1, 3]}, result["identical_measures"])
        self.assertIn({"measures": [5, 6, 7]}, result["identical_measures"])

    def test_silent_measures_are_ignored(self):
        rest = "<note><rest/><duration>4</duration></note>"
        result = structure.find_repeated_measures(write(measure(1, rest) + measure(2, rest) + measure(3, rest)))
        self.assertEqual(result["repeated_blocks"], [])
        self.assertEqual(result["identical_measures"], [])

    def test_errors(self):
        path = write(measure(1, note("C")))
        with self.assertRaises(MuseScoreError):
            structure.score_structure(path, part=2)
        with self.assertRaises(MuseScoreError):
            structure.find_repeated_measures(path, max_length=99)
        with self.assertRaises(MuseScoreError):
            structure.score_structure("relative.musicxml")


if __name__ == "__main__":
    unittest.main()
