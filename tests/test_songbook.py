"""Songbook PDF: page order, table of contents, page numbers, bookmarks and links."""
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pypdf import PdfReader

from musescore_mcp import abc, songbook
from musescore_mcp.errors import MuseScoreError


class SongbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        long = "X:1\nT:Langes Stück über Größe\nM:4/4\nL:1/4\nK:C\n" + "C D E F|G A B c|" * 60 + "]\n"
        abc.create_score_from_abc(long, str(cls.dir / "a.mscz"))
        abc.create_score_from_abc("X:1\nT:Kurzer Walzer\nM:3/4\nL:1/4\nK:G\nG A B|d3|]\n", str(cls.dir / "b.mscz"))
        abc.create_score_from_abc("X:1\nM:2/4\nL:1/8\nK:F\nFGAB|c4|]\n", str(cls.dir / "c.musicxml"))
        cls.items = [{"path": str(cls.dir / "a.mscz")}, {"path": str(cls.dir / "b.mscz")}, {"path": str(cls.dir / "c.musicxml"), "title": "Drittes"}]
        cls.book = cls.dir / "book.pdf"
        cls.result = songbook.create_songbook(cls.items, str(cls.book), title="Mein Liederbuch")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_structure(self):
        self.assertEqual((self.result["pages"], self.result["table_of_contents_pages"]), (5, 1))
        self.assertEqual([(e["title"], e["first_page"], e["pages"]) for e in self.result["entries"]],
                         [("Langes Stück über Größe", 2, 2), ("Kurzer Walzer", 4, 1), ("Drittes", 5, 1)])
        reader = PdfReader(str(self.book))
        self.assertEqual(len(reader.pages), 5)
        self.assertEqual(reader.pages[0].extract_text().splitlines(), ["Mein Liederbuch", "Langes Stück über Größe 2", "Kurzer Walzer 4", "Drittes 5"])
        self.assertEqual([(o.title, reader.get_destination_page_number(o)) for o in reader.outline],
                         [("Langes Stück über Größe", 1), ("Kurzer Walzer", 3), ("Drittes", 4)])
        self.assertEqual(len(reader.pages[0]["/Annots"]), 3)
        self.assertEqual(reader.metadata.title, "Mein Liederbuch")

    def test_page_numbers(self):
        reader = PdfReader(str(self.book))
        for index in range(1, 5):
            stamps = re.findall(rb"\((\d+)\) Tj", reader.pages[index].get_contents().get_data())
            self.assertEqual(stamps[-1], str(index + 1).encode(), index)

    def test_musescore_page_number_removed(self):
        plain = self.dir / "plain.mscz"
        songbook._without_page_numbers(self.dir / "a.mscz", plain)
        with zipfile.ZipFile(plain) as archive:
            style = archive.read("score_style.mss").decode("utf-8")
        self.assertIn("<showPageNumber>0</showPageNumber>", style)
        self.assertNotRegex(style, r"<(even|odd)(Header|Footer)[LCR]>[^<]*\$[pPn]")

    def test_without_toc_and_numbers(self):
        out = self.dir / "plain.pdf"
        result = songbook.create_songbook(self.items[1:], str(out), table_of_contents=False, page_numbers=False)
        self.assertEqual((result["pages"], [e["first_page"] for e in result["entries"]]), (2, [1, 2]))

    def test_errors(self):
        with self.assertRaises(MuseScoreError) as caught:
            songbook.create_songbook(self.items, str(self.book))
        self.assertEqual(caught.exception.code, "file_exists")
        for items, output in (([], str(self.dir / "x.pdf")), (self.items, str(self.dir / "x.png")), ([{"title": "no path"}], str(self.dir / "x.pdf"))):
            with self.assertRaises(MuseScoreError):
                songbook.create_songbook(items, output)


if __name__ == "__main__":
    unittest.main()
