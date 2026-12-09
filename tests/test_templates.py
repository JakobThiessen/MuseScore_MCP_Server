"""Templates: listing and conversion through the real MuseScore CLI."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import scores, templates  # noqa: E402
from musescore_mcp.errors import MuseScoreError  # noqa: E402


class TemplateTests(unittest.TestCase):
    def test_list_and_resolve(self):
        listing = templates.list_templates()
        if not listing["count"]:
            self.skipTest("no MuseScore templates found")
        names = [t["name"] for t in listing["templates"]]
        self.assertTrue(any("Jazz_Combo" in n for n in names))
        self.assertTrue(templates.resolve_template("Jazz_Combo").is_file())
        with self.assertRaises(MuseScoreError) as ctx:
            templates.resolve_template("no_such_template_xyz")
        self.assertEqual(ctx.exception.code, "template_not_found")
        with self.assertRaises(MuseScoreError) as ctx:
            templates.resolve_template("Quartet")
        self.assertEqual(ctx.exception.code, "template_ambiguous")

    def test_create_from_template_roundtrip(self):
        if not templates.list_templates()["count"]:
            self.skipTest("no MuseScore templates found")
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "quartet.mscz"
            result = templates.create_from_template("String_Quartet", str(out))
            self.assertTrue(out.is_file())
            self.assertEqual(result["format"], "mscz")
            parts = scores.score_info(str(out))["metadata"]["parts"]
            self.assertEqual(len(parts), 4)


if __name__ == "__main__":
    unittest.main()
