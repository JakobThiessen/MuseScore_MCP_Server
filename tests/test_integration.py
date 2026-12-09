"""Integration tests against a real MuseScore installation (skipped when none is found)."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from musescore_mcp import musescore, scores  # noqa: E402
from musescore_mcp.errors import MuseScoreError  # noqa: E402

FIXTURE = ROOT / "tests" / "data" / "simple.musicxml"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@unittest.skipIf(musescore.find_musescore() is None, "MuseScore not installed")
class FileBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._directory = tempfile.TemporaryDirectory(prefix="musescore-mcp-test-")
        cls.work = Path(cls._directory.name)
        cls.score = cls.work / "simple.mscz"
        result = musescore.run(["-o", str(cls.score), str(FIXTURE)], cwd=cls.work)
        assert result.exit_code == 0 and cls.score.exists(), result

    @classmethod
    def tearDownClass(cls):
        cls._directory.cleanup()

    def test_version(self):
        info = musescore.version_info()
        self.assertTrue(info["version"].startswith("4."), info)

    def test_score_info_and_source_untouched(self):
        before = digest(self.score)
        info = scores.score_info(str(self.score))
        self.assertEqual(info["metadata"]["measures"], 2)
        self.assertEqual(info["metadata"]["title"], "Spike Test")
        self.assertEqual(info["metadata"]["composer"], "Test Composer")
        self.assertEqual(digest(self.score), before)

    def test_list_elements_and_filters(self):
        before = digest(self.score)
        result = scores.list_elements(str(self.score))
        counts = result["type_counts"]
        self.assertEqual(counts["Note"], 5)
        self.assertEqual(counts["Rest"], 1)
        self.assertEqual(counts["Harmony"], 1)
        self.assertEqual(counts["Lyrics"], 1)
        notes = [e for e in result["elements"] if e["type"] == "Note"]
        self.assertEqual([(n["measure"], n["beat"], n["name"]) for n in notes],
                         [(1, 0, "C4"), (1, 1, "D4"), (1, 2, "E4"), (1, 3, "F4"), (2, 0, "G4")])
        self.assertTrue(all(n["staff"] == 1 and n["voice"] == 1 for n in notes))
        only_second = scores.list_elements(str(self.score), types=["Note"], measure_from=2)
        self.assertEqual([e["name"] for e in only_second["elements"]], ["G4"])
        page = scores.list_elements(str(self.score), types=["Note"], limit=2, offset=1)
        self.assertEqual((page["total"], page["returned"], page["truncated"]), (5, 2, True))
        self.assertEqual(scores.list_elements(str(self.score), staff=2)["total"], 0)
        self.assertEqual(digest(self.score), before)

    def test_export_formats(self):
        for name, expected in (("out.musicxml", 1), ("out.pdf", 1), ("out.mid", 1), ("out.mxl", 1), ("out.png", 1)):
            result = scores.export_score(str(self.score), str(self.work / name))
            self.assertEqual(len(result["files"]), expected, name)
            for item in result["files"]:
                self.assertGreater(item["bytes"], 0)
        self.assertTrue(list(self.work.glob("out-*.png")), "png pages are named <stem>-<page>.png")

    def test_export_overwrite_rules(self):
        target = self.work / "twice.musicxml"
        scores.export_score(str(self.score), str(target))
        first = digest(target)
        with self.assertRaises(MuseScoreError) as context:
            scores.export_score(str(self.score), str(target))
        self.assertEqual(context.exception.code, "file_exists")
        self.assertEqual(digest(target), first)
        scores.export_score(str(self.score), str(target), overwrite=True)
        self.assertTrue(target.exists())

    def test_no_temp_leftovers_on_failure(self):
        broken = self.work / "broken.mscz"
        broken.write_bytes(b"not a score")
        before = set(self.work.iterdir())
        with self.assertRaises(MuseScoreError):
            scores.export_score(str(broken), str(self.work / "never.pdf"))
        self.assertEqual(set(self.work.iterdir()), before)

    def test_roundtrip_musicxml_keeps_notes(self):
        exported = self.work / "rt.musicxml"
        scores.export_score(str(self.score), str(exported))
        again = self.work / "rt.mscz"
        self.assertEqual(musescore.run(["-o", str(again), str(exported)], cwd=self.work).exit_code, 0)
        names = lambda p: [e["name"] for e in scores.list_elements(str(p), types=["Note"])["elements"]]
        self.assertEqual(names(again), names(self.score))


if __name__ == "__main__":
    unittest.main()
