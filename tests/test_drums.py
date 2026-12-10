"""Drum charts: pattern validation and a real MuseScore round trip."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import drums, scores  # noqa: E402
from musescore_mcp.errors import MuseScoreError  # noqa: E402

ROCK = {"hihat": "x.x.x.x.x.x.x.x.", "snare": "....x.......x...", "kick": "x.......x......."}


class DrumTests(unittest.TestCase):
    def test_validation(self):
        for bad in ({"pattern": {}}, {"pattern": {"banjo": "x" * 16}}, {"pattern": {"kick": "x..."}}, {"pattern": {"kick": "y" * 16}},
                    {"pattern": {"kick": "x" * 16}, "bars": 0}):
            with self.assertRaises(MuseScoreError) as ctx:
                drums.build_musicxml(bad)
            self.assertEqual(ctx.exception.code, "invalid_arguments")

    def test_gaps_fill_aligned(self):
        self.assertEqual(drums._fill(7, 1), [1, 2, 4])
        self.assertEqual(drums._fill(16, 0), [16])

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "rock.mscz"
            result = drums.create_drum_chart({"pattern": ROCK, "bars": 2, "tempo_bpm": 100, "title": "Rock"}, str(out))
            self.assertEqual(result["hits"], (8 + 2 + 2) * 2)
            notes = scores.list_elements(str(out), ["Note"])["elements"]
            # 4.7.x lists the hi-hat + snare chords with their notes (24); 4.6.5 lists chords without pitches (16 single notes)
            self.assertIn(len(notes), (16, 24))
            self.assertEqual({n["voice"] for n in notes}, {1, 2})
            chords = scores.list_elements(str(out), ["Chord"])["elements"]
            self.assertTrue(chords and all(c["name"] is None or "+" in c["name"] for c in chords))
            self.assertEqual(scores.score_info(str(out))["metadata"]["measures"], 2)


if __name__ == "__main__":
    unittest.main()
