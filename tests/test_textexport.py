"""export_notation: ABC round trip through the own importer, LilyPond structure."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, scores, textexport
from musescore_mcp.errors import MuseScoreError

SOURCE = '''X:1
T:Probe
C:Test
M:3/4
L:1/8
Q:1/4=90
K:G
V:1 name="Melodie"
|:"G"G2 B2 d2|"D7"(3ABc d2 c2-|c2 "G"B2 !p!z2:|
w: Ein Lied vom Mor-gen
w: Zwei-te Stro-phe hier x
V:2 name="Bass" clef=bass
|:G,6|D,6|G,,6:|
'''


def events(model):
    """Comparable view: per voice the (pitches, rest, quarters, tied, tuplet, lyric text) of every event."""
    result = []
    for voice in model["voices"]:
        line = []
        for info in model["measures"]:
            for e in voice.measures[info["number"]]:
                line.append((sorted(e["pitches"]), e["rest"], e["dur"], e["tied_from"], e["tuplet"], [(l[0], l[1]) for l in e["lyrics"]]))
        result.append(line)
    return result


def model_of(path):
    import tempfile as tf
    with tf.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "m.musicxml"
        scores.export_score(str(path), str(xml))
        return textexport.read_model(xml)


class TextExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.score = cls.dir / "probe.mscz"
        abc.create_score_from_abc(SOURCE, str(cls.score))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_abc_round_trip(self):
        target = self.dir / "probe.abc"
        result = textexport.export_notation(str(self.score), "abc", str(target))
        self.assertEqual((result["voices"], result["measures"]), (2, 3))
        text = target.read_text(encoding="utf-8")
        self.assertIn("(3:2:3", text)
        self.assertIn('"D7"', text)
        self.assertIn("w: ", text)
        again = self.dir / "again.mscz"
        abc.create_score_from_abc(text, str(again))
        a, b = model_of(self.score), model_of(again)
        self.assertEqual(events(a), events(b))
        self.assertEqual([m["start_repeat"] for m in a["measures"]], [m["start_repeat"] for m in b["measures"]])
        self.assertEqual([m["end_repeat"] for m in a["measures"]], [m["end_repeat"] for m in b["measures"]])

    def test_lilypond_structure(self):
        result = textexport.export_notation(str(self.score), "lilypond")
        text = result["text"]
        self.assertEqual(text.count("{"), text.count("}"))
        self.assertEqual(text.count("<<"), text.count(">>"))
        for part in ('\\key g \\major', "\\time 3/4", "\\tuplet 3/2 {", "a'8 b'8 c''8", "c''4~", "\\clef bass", "\\addlyrics", "\\chordmode", "d1*3/4:7", '\\bar ":|."'):
            self.assertIn(part, text)
        self.assertIn("not compiled", result["note"])

    def test_errors_and_overwrite(self):
        with self.assertRaises(MuseScoreError):
            textexport.export_notation(str(self.score), "xml")
        target = self.dir / "x.abc"
        textexport.export_notation(str(self.score), "abc", str(target))
        with self.assertRaises(MuseScoreError):
            textexport.export_notation(str(self.score), "abc", str(target))
        with self.assertRaises(MuseScoreError):
            textexport.export_notation(str(self.score), "lilypond", str(self.dir / "x.abc"))
        textexport.export_notation(str(self.score), "abc", str(target), overwrite=True)


if __name__ == "__main__":
    unittest.main()
