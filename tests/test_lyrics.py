"""add_lyrics: syllable splitting and placement under the notes."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, lyrics, scores
from musescore_mcp.errors import MuseScoreError


class HyphenationTests(unittest.TestCase):
    def test_german(self):
        words = "Sonnenschein Wasser Zucker Mädchen Freude Götterfunken Strophe Weihnachten Fenster Feuer Halleluja Tochter,"
        self.assertEqual(" ".join("-".join(lyrics.builtin_syllables(w)) for w in words.split()),
                         "Son-nen-schein Was-ser Zu-cker Mäd-chen Freu-de Göt-ter-fun-ken Stro-phe Weih-nach-ten Fens-ter Feu-er Hal-le-lu-ja Toch-ter,")

    def test_english(self):
        self.assertEqual(["-".join(lyrics.builtin_syllables(w, "en")) for w in ("singing", "happy", "love", "wonderful")], ["sing-ing", "hap-py", "love", "won-der-ful"])

    def test_tokens(self):
        syllables, split = lyrics.syllabify("Freu-de schö-ner Göt-ter_ * und~so Feuer")
        self.assertEqual(syllables, [("Freu", "begin"), ("de", "end"), ("schö", "begin"), ("ner", "end"), ("Göt", "begin"), ("ter", "end"), None, None,
                                     ("und so", "single"), ("Feu", "begin"), ("er", "end")])
        self.assertEqual(split, ["Feu-er"])
        self.assertEqual(lyrics.syllabify("Feuer", hyphenator="none")[0], [("Feuer", "single")])
        for kwargs in ({"language": "fr"}, {"hyphenator": "tex"}):
            with self.assertRaises(MuseScoreError):
                lyrics.syllabify("x", **kwargs)


class AddLyricsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.score = cls.dir / "song.mscz"
        abc.create_score_from_abc("X:1\nM:4/4\nL:1/4\nK:F\nF G A- A|{c}B A G F|c4|]\nw:al-te Wor-te\n", str(cls.score))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def lyric_list(self, path):
        return [(e["measure"], e["beat"], e["name"]) for e in scores.list_elements(str(path), types=["Lyrics"])["elements"]]

    def test_place_replace_and_second_verse(self):
        out = self.dir / "v1.mscz"
        result = lyrics.add_lyrics(str(self.score), str(out), "Sonnenschein am Morgen, Gold")
        self.assertEqual((result["syllables_placed"], result["replaced"], result["unused_syllables"], result["notes_without_text"]), (7, 4, 0, 1))   # 8 notes, 7 syllables; 4 old syllables replaced
        self.assertEqual(result["split_words"], ["Son-nen-schein", "Mor-gen,"])
        names = self.lyric_list(out)
        # the tie continuation (measure 1, beat 3) and the grace note get nothing
        self.assertEqual([n[:2] for n in names], [(1, 0), (1, 1), (1, 2), (2, 0), (2, 1), (2, 2), (2, 3)][:len(names)])
        self.assertIn("Son", [n[2] for n in names])
        out2 = self.dir / "v2.mscz"
        result = lyrics.add_lyrics(str(out), str(out2), "Lie-der sin-gen _ wir dir zu", verse=2, measure_from=1)
        self.assertEqual(result["replaced"], 0)
        self.assertEqual(scores.score_info(str(out2))["metadata"]["parts"][0]["lyricCount"], 7 + 7)

    def test_errors(self):
        for kwargs in ({"staff": 3}, {"measure_from": 9}, {"verse": 0}, {"text": "  "}):
            args = {"text": "la", **kwargs}
            with self.assertRaises(MuseScoreError):
                lyrics.add_lyrics(str(self.score), str(self.dir / "x.mscz"), **args)


if __name__ == "__main__":
    unittest.main()
