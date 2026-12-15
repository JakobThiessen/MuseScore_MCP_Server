"""Rehearsal mixes: the levels must arrive in the rendered audio (measured per pitch with a Goertzel filter)."""
import math
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import generate, rehearsal
from musescore_mcp.errors import MuseScoreError

# pitches without shared harmonics, so each part can be measured on its own frequency
VOICES = {"Soprano": ("treble", "D5", 587.33), "Alto": ("treble", "F#4", 369.99), "Bass": ("bass", "C3", 130.81)}


def read_wav(path: Path):
    data = path.read_bytes()
    pos, tag, channels, rate, bits = 12, 1, 2, 44100, 16
    while pos < len(data):
        chunk, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + size]
        if chunk == b"fmt ":
            tag, channels, rate = struct.unpack("<HHI", body[:8])
            bits = struct.unpack("<H", body[14:16])[0]
        if chunk == b"data":
            code = "f" if tag == 3 else {16: "h", 32: "i"}[bits]
            return rate, channels, struct.unpack("<%d%s" % (len(body) // (bits // 8), code), body)
        pos += 8 + size + (size & 1)
    raise AssertionError("no data chunk")


def levels(path: Path, channel: int = 0) -> dict:
    """dB per voice frequency, seconds 1..3 of one channel."""
    rate, channels, data = read_wav(path)
    samples = data[rate * channels + channel:rate * channels * 3:channels]
    result = {}
    for name, (_clef, _pitch, frequency) in VOICES.items():
        k = 2 * math.cos(2 * math.pi * frequency / rate)
        s1 = s2 = 0.0
        for x in samples:
            s1, s2 = x + k * s1 - s2, s1
        power = math.sqrt(max(s1 * s1 + s2 * s2 - k * s1 * s2, 0)) / len(samples)
        result[name] = 20 * math.log10(power + 1e-12)
    return result


class RehearsalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        spec = {"title": "Probe", "tempo_bpm": 120,
                "parts": [{"name": n, "clef": c, "measures": [[{"pitch": p, "duration": "whole"}]] * 2} for n, (c, p, _f) in VOICES.items()]}
        cls.score = cls.dir / "choir.mscz"
        generate.create_score(spec, str(cls.score))
        cls.out = cls.dir / "out"
        cls.out.mkdir()
        cls.result = rehearsal.export_rehearsal_tracks(str(cls.score), str(cls.out), mixes=["emphasize", "omit", "solo"], parts=[2],
                                                       format="wav", others_db=-30, include_full_mix=True)
        cls.files = {(f["part"], f["mix"]): Path(f["path"]) for f in cls.result["files"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_files_and_names(self):
        self.assertEqual(sorted(p.name for p in self.files.values()),
                         ["choir - Alto - emphasized.wav", "choir - Alto - solo.wav", "choir - Alto - without.wav", "choir - full mix.wav"])
        self.assertEqual([p["name"] for p in self.result["parts"]], ["Soprano", "Alto", "Bass"])

    def test_levels_in_audio(self):
        full = levels(self.files[(None, "full")])
        emphasized = levels(self.files[("Alto", "emphasize")])
        without = levels(self.files[("Alto", "omit")])
        solo = levels(self.files[("Alto", "solo")])
        self.assertAlmostEqual(emphasized["Alto"], full["Alto"], delta=1.5)
        for other in ("Soprano", "Bass"):
            self.assertAlmostEqual(emphasized[other], full[other] - 30, delta=3)
            self.assertLess(solo[other], full[other] - 30)
            self.assertAlmostEqual(without[other], full[other], delta=1.5)
        self.assertLess(without["Alto"], full["Alto"] - 30)
        self.assertAlmostEqual(solo["Alto"], full["Alto"], delta=1.5)

    def test_pan(self):
        out = self.dir / "pan"
        out.mkdir()
        result = rehearsal.export_rehearsal_tracks(str(self.score), str(out), parts=[1], format="wav", others_db=0, pan=True)
        path = Path(result["files"][0]["path"])
        left, right = levels(path, 0), levels(path, 1)
        self.assertGreater(left["Soprano"] - right["Soprano"], 10)
        self.assertGreater(right["Alto"] - left["Alto"], 10)

    def test_existing_output_and_arguments(self):
        with self.assertRaises(MuseScoreError) as caught:
            rehearsal.export_rehearsal_tracks(str(self.score), str(self.out), mixes=["solo"], parts=[2], format="wav")
        self.assertEqual(caught.exception.code, "file_exists")
        for kwargs in ({"mixes": ["loud"]}, {"parts": [4]}, {"parts": [1, 1]}, {"pan": True, "mixes": ["solo"]},
                       {"bitrate": 128, "format": "wav"}, {"others_db": -80}):
            with self.assertRaises(MuseScoreError) as caught:
                rehearsal.export_rehearsal_tracks(str(self.score), str(self.out), **kwargs)
            self.assertEqual(caught.exception.code, "invalid_arguments", kwargs)
        with self.assertRaises(MuseScoreError) as caught:
            rehearsal.export_rehearsal_tracks(str(self.score), str(self.out), format="pdf")
        self.assertEqual(caught.exception.code, "unsupported_format")


if __name__ == "__main__":
    unittest.main()
