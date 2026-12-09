"""Unit tests that need no MuseScore installation."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import scores  # noqa: E402
from musescore_mcp.errors import MuseScoreError  # noqa: E402

NL = chr(10)
SAMPLE = ('{' + NL + '"scoreElements": "[{"instrumentId":"piano","partId":"1","types":[{"Note":[{"beat":0,"measureIdx":0,"name":"C4",'
          '"staffIdx":0,"voiceIdx":0},{"beat":1,"measureIdx":0,"name":"D4","staffIdx":0,"voiceIdx":0}]}]}]"' + NL + '}' + NL)


def code_of(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except MuseScoreError as error:
        return error.code
    return None


class ParsingTests(unittest.TestCase):
    def test_recovers_unescaped_inner_json(self):
        parts = scores.parse_elements_output("noise before" + NL + SAMPLE)
        self.assertEqual(parts[0]["partId"], "1")
        self.assertEqual(parts[0]["types"][0]["Note"][1]["name"], "D4")

    def test_missing_marker(self):
        self.assertEqual(code_of(scores.parse_elements_output, "no json here"), "elements_parse_failed")

    def test_broken_inner_json(self):
        broken = SAMPLE.replace('"name":"C4"', '"name":"C"4"')
        self.assertEqual(code_of(scores.parse_elements_output, broken), "elements_parse_failed")


class ValidationTests(unittest.TestCase):
    def test_relative_and_missing_paths(self):
        self.assertEqual(code_of(scores.score_info, "relative.mscz"), "invalid_arguments")
        self.assertEqual(code_of(scores.score_info, str(Path(tempfile.gettempdir()) / "missing-score.mscz")), "file_not_found")

    def test_unsupported_extension(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "a.txt"
            file.write_text("x")
            self.assertEqual(code_of(scores.score_info, str(file)), "unsupported_format")

    def test_element_argument_ranges(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "a.mscz"
            file.write_bytes(b"x")
            for kwargs in ({"limit": 0}, {"limit": 5000}, {"offset": -1}, {"measure_from": 0}, {"measure_from": 5, "measure_to": 2}):
                self.assertEqual(code_of(scores.list_elements, str(file), **kwargs), "invalid_arguments", kwargs)

    def test_export_argument_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "a.mscz"
            source.write_bytes(b"x")
            out = Path(directory)
            cases = [({"output": "rel.pdf"}, "invalid_arguments"), ({"output": str(out / "x.docx")}, "unsupported_format"),
                     ({"output": str(out / "missing" / "x.pdf")}, "invalid_arguments"), ({"output": str(source)}, "invalid_arguments"),
                     ({"output": str(out / "x.pdf"), "resolution": 300}, "invalid_arguments"),
                     ({"output": str(out / "x.png"), "bitrate": 128}, "invalid_arguments"),
                     ({"output": str(out / "x.mid"), "include_parts": True}, "invalid_arguments")]
            for kwargs, expected in cases:
                self.assertEqual(code_of(scores.export_score, str(source), **kwargs), expected, kwargs)

    def test_export_refuses_existing_target(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "a.mscz"
            source.write_bytes(b"x")
            target = Path(directory) / "x.pdf"
            target.write_bytes(b"old")
            self.assertEqual(code_of(scores.export_score, str(source), str(target)), "file_exists")
            self.assertEqual(target.read_bytes(), b"old")

    def test_list_scores(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.mscz").write_bytes(b"1")
            (root / "b.txt").write_bytes(b"2")
            (root / "sub").mkdir()
            (root / "sub" / "c.mscx").write_bytes(b"3")
            self.assertEqual(scores.list_scores(str(root))["total"], 1)
            self.assertEqual(scores.list_scores(str(root), recursive=True)["total"], 2)
            self.assertEqual(code_of(scores.list_scores, "relative"), "invalid_arguments")


if __name__ == "__main__":
    unittest.main()
