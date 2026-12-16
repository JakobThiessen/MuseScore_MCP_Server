"""export_click_track: timing of the WAV file."""
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, clicktrack
from musescore_mcp.errors import MuseScoreError


def duration(path):
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


class ClickTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.score = cls.dir / "s.mscz"
        abc.create_score_from_abc("X:1\nM:3/4\nL:1/4\nQ:1/4=120\nK:C\nC D E|F G A|[Q:1/4=60]B c d|e f g|]\n", str(cls.score))
        cls.repeat = cls.dir / "r.mscz"
        abc.create_score_from_abc("X:1\nM:4/4\nL:1/4\nQ:1/4=60\nK:C\n|:C D E F:|G A B c|]\n", str(cls.repeat))
        cls.compound = cls.dir / "c.mscz"
        abc.create_score_from_abc("X:1\nM:6/8\nL:1/8\nQ:3/8=60\nK:C\nCDE FGA|]\n", str(cls.compound))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_tempo_changes_and_count_in(self):
        out = self.dir / "a.wav"
        result = clicktrack.create_click_track(str(self.score), str(out))
        # count-in 3 beats + measures 1-2 at 120 bpm (6 beats) + measures 3-4 at 60 bpm (6 beats): 9*0.5 + 6*1.0 = 10.5 s (+0.6 tail)
        self.assertEqual((result["clicks"], result["start_tempo_bpm"]), (15, 120))
        self.assertAlmostEqual(duration(out), 10.5 + 0.6, delta=0.05)
        fixed = clicktrack.create_click_track(str(self.score), str(self.dir / "b.wav"), count_in=0, bpm=60, subdivide=True)
        self.assertEqual(fixed["clicks"], 24)       # 12 beats, each with a quiet subdivision click
        self.assertAlmostEqual(duration(self.dir / "b.wav"), 12.0 + 0.6, delta=0.05)

    def test_repeats_and_compound(self):
        out = self.dir / "r.wav"
        self.assertAlmostEqual(clicktrack.create_click_track(str(self.repeat), str(out), count_in=0)["duration_seconds"], 12.6, delta=0.05)       # 3 bars x 4 s
        clicktrack.create_click_track(str(self.repeat), str(self.dir / "r2.wav"), count_in=0, follow_repeats=False)
        self.assertAlmostEqual(duration(self.dir / "r2.wav"), 8.6, delta=0.05)
        result = clicktrack.create_click_track(str(self.compound), str(self.dir / "c.wav"), count_in=0)
        self.assertEqual(result["clicks"], 2)           # one measure x 2 dotted quarters (dotted quarter = 60: 1 s each)
        self.assertAlmostEqual(result["duration_seconds"], 2.6, delta=0.05)

    def test_errors(self):
        out = self.dir / "e.wav"
        for kwargs in ({"count_in": 9}, {"bpm": 10}, {"measure_from": 99}):
            with self.assertRaises(MuseScoreError):
                clicktrack.create_click_track(str(self.score), str(out), **kwargs)
        with self.assertRaises(MuseScoreError):
            clicktrack.create_click_track(str(self.score), str(self.dir / "e.mp3"))
        clicktrack.create_click_track(str(self.score), str(out))
        with self.assertRaises(MuseScoreError):
            clicktrack.create_click_track(str(self.score), str(out))


if __name__ == "__main__":
    unittest.main()
