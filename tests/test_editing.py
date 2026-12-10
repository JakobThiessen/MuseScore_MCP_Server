"""Integration tests for the editing tools (real MuseScore required; skipped otherwise)."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from musescore_mcp import editing, generate, musescore, scores  # noqa: E402
from musescore_mcp.errors import MuseScoreError  # noqa: E402

DATA = ROOT / "tests" / "data"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def names(path, **kwargs):
    return [e["name"] for e in scores.list_elements(str(path), types=["Note"], **kwargs)["elements"]]


def code_of(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except MuseScoreError as error:
        return error.code
    return None


class UnitOptionTests(unittest.TestCase):
    """No MuseScore needed."""

    def test_option_mapping(self):
        self.assertEqual(editing.transpose_options("key", "closest", 2, None, None, True, True, False)["targetKey"], 2)
        options = editing.transpose_options("interval", "up", None, "m3", None, True, True, False)
        self.assertEqual((options["mode"], options["transposeInterval"]), ("by_interval", 7))
        self.assertEqual(editing.transpose_options("interval", "up", None, "P8", None, True, True, False)["transposeInterval"], 25)
        self.assertEqual(editing.transpose_options("diatonic", "down", None, None, 2, True, True, False)["mode"], "diatonically")

    def test_option_errors(self):
        bad = [("key", "closest", None, None, None), ("key", "closest", 9, None, None), ("key", "up", 2, "M2", None),
               ("interval", "closest", None, "M2", None), ("interval", "up", None, "X9", None), ("interval", "up", 2, "M2", None),
               ("diatonic", "up", None, None, None), ("diatonic", "up", None, None, 9), ("other", "up", None, None, None)]
        for mode, direction, key, interval, steps in bad:
            self.assertEqual(code_of(editing.transpose_options, mode, direction, key, interval, steps, True, True, False),
                             "invalid_arguments", (mode, direction, key, interval, steps))

    def test_batch_argument_errors(self):
        self.assertEqual(code_of(editing.batch_export, []), "invalid_arguments")
        self.assertEqual(code_of(editing.batch_export, [{"path": "a"}]), "invalid_arguments")
        self.assertEqual(code_of(editing.batch_export, [{"path": "a", "output": "x.pdf"}, {"path": "b", "output": "X.PDF"}]), "invalid_arguments")

    def test_spec_validation(self):
        good = {"parts": [{"measures": [[{"pitch": "C4", "duration": "whole"}]]}]}
        self.assertIn("<step>C</step>", generate.build_musicxml(good))
        cases = {
            "pitch": {"parts": [{"measures": [[{"pitch": "H4", "duration": "whole"}]]}]},
            "duration": {"parts": [{"measures": [[{"pitch": "C4", "duration": "long"}]]}]},
            "chord": {"parts": [{"measures": [[{"pitch": "C4", "duration": "whole", "chord": "Hm"}]]}]},
            "noevent": {"parts": [{"measures": [[{"duration": "whole"}]]}]},
            "restpitch": {"parts": [{"measures": [[{"rest": True, "pitch": "C4", "duration": "whole"}]]}]},
            "noparts": {"parts": []},
            "clef": {"parts": [{"clef": "soprano", "measures": [[{"rest": True, "duration": "whole"}]]}]},
        }
        for label, spec in cases.items():
            self.assertEqual(code_of(generate.build_musicxml, spec), "invalid_arguments", label)
        mismatch = {"parts": [{"measures": [[{"pitch": "C4", "duration": "half"}]]}]}
        self.assertEqual(code_of(generate.build_musicxml, mismatch), "measure_length_mismatch")
        waltz = {"beats": 3, "parts": [{"measures": [[{"pitch": "C4", "duration": "half", "dots": 1}]]}]}
        self.assertIn("<beats>3</beats>", generate.build_musicxml(waltz))


@unittest.skipIf(musescore.find_musescore() is None, "MuseScore not installed")
class EditingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._directory = tempfile.TemporaryDirectory(prefix="musescore-mcp-edit-")
        cls.work = Path(cls._directory.name)
        cls.simple = cls.work / "simple.mscz"
        cls.two = cls.work / "two.mscz"
        for target, fixture in ((cls.simple, "simple.musicxml"), (cls.two, "two_parts.musicxml")):
            assert musescore.run(["-o", str(target), str(DATA / fixture)], cwd=cls.work).exit_code == 0

    @classmethod
    def tearDownClass(cls):
        cls._directory.cleanup()

    def transposed(self, name, **kwargs):
        before = digest(self.simple)
        result = editing.transpose_score(str(self.simple), str(self.work / name), **kwargs)
        self.assertEqual(digest(self.simple), before, "source must stay untouched")
        return names(result["files"][0]["path"])

    def test_transpose_key(self):
        self.assertEqual(self.transposed("k_closest.mscz", mode="key", target_key=2), ["D4", "E4", "F♯4", "G4", "A4"])
        self.assertEqual(self.transposed("k_up.mscz", mode="key", direction="up", target_key=-3), ["E♭4", "F4", "G4", "A♭4", "B♭4"])
        self.assertEqual(self.transposed("k_down.mscz", mode="key", direction="down", target_key=-3), ["E♭3", "F3", "G3", "A♭3", "B♭3"])

    def test_transpose_interval_table(self):
        cases = {"M2": ["D4", "E4", "F♯4", "G4", "A4"], "m3": ["E♭4", "F4", "G4", "A♭4", "B♭4"],
                 "M3": ["E4", "F♯4", "G♯4", "A4", "B4"], "P5": ["G4", "A4", "B4", "C5", "D5"],
                 "P8": ["C5", "D5", "E5", "F5", "G5"]}
        for number, (interval, expected) in enumerate(cases.items()):
            self.assertEqual(self.transposed(f"i{number}_{interval}.mscz", mode="interval", direction="up", interval=interval), expected, interval)
        self.assertEqual(self.transposed("i_down.mscz", mode="interval", direction="down", interval="P5"), ["F3", "G3", "A3", "B♭3", "C4"])

    def test_transpose_diatonic(self):
        self.assertEqual(self.transposed("d_up.mscz", mode="diatonic", direction="up", steps=2), ["E4", "F4", "G4", "A4", "B4"])

    def test_transpose_other_format_and_overwrite(self):
        result = editing.transpose_score(str(self.simple), str(self.work / "t.musicxml"), mode="key", target_key=2)
        self.assertEqual(result["format"], "musicxml")
        self.assertEqual(code_of(editing.transpose_score, str(self.simple), str(self.work / "t.musicxml"), mode="key", target_key=2), "file_exists")
        editing.transpose_score(str(self.simple), str(self.work / "t.musicxml"), mode="key", target_key=4, overwrite=True)

    def test_extract_parts(self):
        out = self.work / "parts"
        out.mkdir()
        before = digest(self.two)
        result = editing.extract_parts(str(self.two), str(out))
        self.assertEqual([p["part"] for p in result["parts"]], ["Flute", "Cello"])
        files = {p["part"]: Path(p["files"][0]["path"]) for p in result["parts"]}
        self.assertEqual(files["Flute"].name, "two - Flute.mscz")
        self.assertEqual(names(files["Flute"]), ["C5"])
        self.assertEqual(names(files["Cello"]), ["C3", "G2"])
        self.assertEqual(digest(self.two), before)
        self.assertEqual(code_of(editing.extract_parts, str(self.two), str(out)), "file_exists")
        pdfs = editing.extract_parts(str(self.two), str(out), format="pdf")
        self.assertTrue(all(Path(p["files"][0]["path"]).suffix == ".pdf" for p in pdfs["parts"]))

    def test_batch_export(self):
        items = [{"path": str(self.simple), "output": str(self.work / "b1.musicxml")},
                 {"path": str(self.work / "missing.mscz"), "output": str(self.work / "b2.pdf")},
                 {"path": str(self.two), "output": str(self.work / "b3.musicxml")}]
        stopped = editing.batch_export(items)
        self.assertEqual((stopped["processed"], stopped["succeeded"], stopped["failed"], stopped["stopped_early"]), (2, 1, 1, True))
        self.assertEqual(stopped["results"][1]["error"]["code"], "file_not_found")
        self.assertFalse((self.work / "b3.musicxml").exists())
        done = editing.batch_export(items, overwrite=True, continue_on_error=True)
        self.assertEqual((done["processed"], done["succeeded"], done["failed"]), (3, 2, 1))
        self.assertTrue((self.work / "b3.musicxml").exists())

    def test_import_via_export(self):
        result = scores.export_score(str(DATA / "simple.musicxml"), str(self.work / "imported.mscz"))
        self.assertEqual(names(result["files"][0]["path"]), ["C4", "D4", "E4", "F4", "G4"])

    def test_create_score_roundtrip(self):
        spec = {"title": "Walzer", "composer": "Tester", "key_fifths": -3, "beats": 3, "tempo_bpm": 96,
                "parts": [{"name": "Piano", "measures": [
                    [{"pitch": "C4", "duration": "half", "dots": 1, "chord": "Cm", "lyric": "La"}],
                    [{"pitches": ["C4", "Eb4", "G4"], "duration": "half"}, {"rest": True, "duration": "quarter"}],
                    [{"pitch": "Bb3", "duration": "quarter"}, {"pitch": "C#4", "duration": "eighth"}, {"pitch": "D4", "duration": "eighth"}, {"rest": True, "duration": "quarter"}]]}]}
        result = generate.create_score(spec, str(self.work / "waltz.mscz"))
        path = result["files"][0]["path"]
        self.assertEqual((result["parts"], result["measures"]), (1, 3))
        info = scores.score_info(path)["metadata"]
        self.assertEqual((info["title"], info["composer"], info["measures"], info["keysig"]), ("Walzer", "Tester", 3, -3))
        self.assertEqual(info["timesig"], "3/4")
        counts = scores.list_elements(path)["type_counts"]
        # --score-elements lists the notes of a multi-note chord only as one 'Chord' element; list_elements expands it
        # for types=['Note'], the unfiltered counts keep the raw 'Chord' entry.
        self.assertEqual((counts["Note"], counts["Chord"], counts["Rest"], counts["Harmony"], counts["Lyrics"]), (4, 1, 2, 1, 1))
        self.assertEqual(names(path, measure_from=3), ["B♭3", "C♯4", "D4"])
        chord = scores.list_elements(path, types=["Chord"])["elements"]
        self.assertEqual([e["measure"] for e in chord], [2])
        self.assertIn(chord[0]["name"], (None, "C4+E♭4+G4"))   # 4.6.5 gives no pitches for chords, 4.7.x does

    def test_create_score_tempo_time_key_changes_roundtrip(self):
        from musescore_mcp import structure
        q = {"pitch": "C4", "duration": "quarter"}
        spec = {"key_fifths": 0, "beats": 4, "beat_type": 4, "tempo_bpm": 90,
                "changes": [{"measure": 2, "tempo_bpm": 140, "key_fifths": 2}, {"measure": 3, "beats": 3, "beat_type": 4}],
                "parts": [{"measures": [[q, q, q, q], [q, q, q, q], [q, q, q], [q, q, q]]}]}
        generate.create_score(spec, str(self.work / "changes.mscz"))
        by = {m["measure"]: m for m in structure.score_structure(str(self.work / "changes.mscz"))["measures"]}
        self.assertEqual(by[1]["tempo"], 90.0)
        self.assertEqual(by[2]["tempo"], 140.0)
        self.assertEqual(by[2]["key_fifths"], 2)
        self.assertEqual(by[3]["time"], "3/4")
        bad = dict(spec, parts=[{"measures": [[q, q, q, q], [q, q, q, q], [q, q, q, q], [q, q, q]]}])
        self.assertEqual(code_of(generate.create_score, bad, str(self.work / "bad2.mscz")), "measure_length_mismatch")

    def test_create_score_errors_leave_nothing(self):
        before = set(self.work.iterdir())
        bad = {"parts": [{"measures": [[{"pitch": "C4", "duration": "half"}]]}]}
        self.assertEqual(code_of(generate.create_score, bad, str(self.work / "bad.mscz")), "measure_length_mismatch")
        self.assertEqual(set(self.work.iterdir()), before)


if __name__ == "__main__":
    unittest.main()
