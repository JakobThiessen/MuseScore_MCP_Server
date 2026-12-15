"""ABC import: parser checks on the generated MusicXML and a round trip through MuseScore."""
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import abc, scores, structure
from musescore_mcp.errors import MuseScoreError

TUNE = """X:1
T:Probe
C:Tester
M:3/4
L:1/8
Q:1/4=100
K:G
D2|:"G"G2 B2 d2|"D7"(3cBA F2 A2|"Em"!p!E4- E2|1"D"A4 D2:|2"G"G6|]
w:Al-le mei-ne Ent-chen schwim-men auf dem See_
"""


def notes(xml: str, part: int = 0) -> list[ET.Element]:
    root = ET.fromstring(xml)
    return list(root.findall("part")[part].iter("note"))


def pitch(note: ET.Element) -> str:
    p = note.find("pitch")
    if p is None:
        return "r"
    alter = {"1": "#", "-1": "b", "2": "##", "-2": "bb"}.get(p.findtext("alter") or "", "")
    return p.findtext("step") + alter + p.findtext("octave")


class AbcParserTests(unittest.TestCase):
    def test_basic_tune(self):
        xml, report = abc.to_musicxml(TUNE)
        self.assertEqual(report["irregular_measures"], [])
        self.assertEqual((report["title"], report["composer"], report["tempo_bpm"], report["measures"]), ("Probe", "Tester", 100.0, 6))
        root = ET.fromstring(xml)
        measures = root.find("part").findall("measure")
        self.assertEqual(measures[0].get("implicit"), "yes")                     # pickup
        self.assertEqual([pitch(n) for n in notes(xml)][:9], ["D4", "G4", "B4", "D5", "C5", "B4", "A4", "F#4", "A4"])
        triplet = notes(xml)[4]
        self.assertEqual((triplet.findtext("type"), triplet.findtext("time-modification/actual-notes")), ("eighth", "3"))
        self.assertEqual(root.find(".//repeat").get("direction"), "forward")
        self.assertEqual([e.get("number") + e.get("type") for e in root.iter("ending")], ["1start", "1stop", "2start", "2discontinue"])
        tied = [n for n in notes(xml) if n.find("tie") is not None]
        self.assertEqual([t.find("tie").get("type") for t in tied], ["start", "stop"])
        lyrics = [n.findtext("lyric/text") for n in notes(xml) if n.find("lyric") is not None]
        self.assertEqual(lyrics[:4], ["Al", "le", "mei", "ne"])
        self.assertNotIn("lyric", [c.tag for c in tied[1]])                       # tied continuation gets no syllable
        self.assertEqual([h.findtext("kind") for h in root.iter("harmony")][:2], ["major", "dominant"])

    def test_accidentals_keys_rhythm(self):
        xml, report = abc.to_musicxml("X:1\nM:4/4\nL:1/4\nK:Ddor\n^F F =F F|A>B c<d|[CEG]2 z2|{/c}B3/2 B/ x2|]\n")
        self.assertEqual(report["irregular_measures"], [])
        # D dorian = no accidentals; ^F holds for the rest of the measure until =F
        self.assertEqual([pitch(n) for n in notes(xml)][:4], ["F#4", "F#4", "F4", "F4"])
        durations = [int(n.findtext("duration")) for n in notes(xml) if n.find("grace") is None]
        quarter = abc.DIV
        self.assertEqual(durations[4:8], [quarter * 3 // 2, quarter // 2, quarter // 2, quarter * 3 // 2])
        chord = notes(xml)[8:11]
        self.assertEqual(([pitch(n) for n in chord], [n.find("chord") is not None for n in chord]), (["C4", "E4", "G4"], [False, True, True]))
        grace = [n for n in notes(xml) if n.find("grace") is not None]
        self.assertEqual((len(grace), grace[0].find("grace").get("slash")), (1, "yes"))
        hidden = [n for n in notes(xml) if n.get("print-object") == "no"]
        self.assertEqual(len(hidden), 1)

    def test_key_modes(self):
        for key, fifths in (("C", 0), ("Am", 0), ("Bb", -2), ("Emin", 1), ("Gmix", 0), ("F#", 6), ("Eb dorian", -5), ("D lyd", 3)):
            xml, _ = abc.to_musicxml(f"X:1\nK:{key}\nC4|\n")
            self.assertEqual(ET.fromstring(xml).findtext(".//key/fifths"), str(fifths), key)

    def test_voices_split_notes_and_mrest(self):
        text = ('X:1\nT:Zwei\nM:4/4\nL:1/4\nV:S name="Sopran"\nV:B name="Bass" clef=bass\nK:F\n'
                "V:S\nc5 B3|Z2|f4|]\nV:B\nF,4|F,4|F,4|C,4|]\n")
        xml, report = abc.to_musicxml(text)
        self.assertEqual([p["name"] for p in report["parts"]], ["Sopran", "Bass"])
        root = ET.fromstring(xml)
        self.assertEqual(root.findall("part")[1].findtext(".//clef/sign"), "F")
        soprano = notes(xml, 0)
        # c5 (5 quarters) crosses nothing but is not one note value: written as whole + quarter, tied
        self.assertEqual([(n.findtext("type"), n.find("tie") is not None) for n in soprano[:2]], [("whole", True), ("quarter", True)])
        self.assertEqual(report["irregular_measures"][0]["measure"], 1)          # 8 quarters in 4/4 is reported
        self.assertEqual(len([n for n in soprano if n.find("rest") is not None and n.find("rest").get("measure") == "yes"]), 2)
        self.assertEqual(pitch(soprano[2]), "Bb4")

    def test_errors_and_warnings(self):
        for text in ("", "X:1\nT:no key\nCDE|\n", "X:1\nK:H\nC|\n", "X:1\nM:7\nK:C\nC|\n", "X:1\nK:C\n|]\n"):
            with self.assertRaises(MuseScoreError, msg=text):
                abc.to_musicxml(text)
        _, report = abc.to_musicxml("X:1\nK:C\nC D !wiggle! E F|]\n")
        self.assertTrue(any("wiggle" in w for w in report["warnings"]))
        with self.assertRaises(MuseScoreError):
            abc.to_musicxml("X:1\nK:C\nC|\nX:2\nK:G\nG|\n", tune=3)
        xml, _ = abc.to_musicxml("X:1\nK:C\nC|\nX:2\nK:G\nG|\n", tune=2)
        self.assertEqual(pitch(notes(xml)[0]), "G4")


class AbcRoundTripTests(unittest.TestCase):
    def test_musescore_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "probe.mscz"
            result = abc.create_score_from_abc(TUNE, str(out))
            self.assertEqual(result["format"], "mscz")
            info = scores.score_info(str(out))["metadata"]
            self.assertEqual((info["title"], info["composer"], info["keysig"], info["timesig"]), ("Probe", "Tester", 1, "3/4"))
            self.assertEqual(info["textFramesData"]["titles"], ["Probe"])
            names = [e["name"] for e in scores.list_elements(str(out), types=["Note"])["elements"]]
            self.assertEqual(names[:5], ["D4", "G4", "B4", "D5", "C5"])
            marks = {m["measure"]: m for m in structure.score_structure(str(out))["measures"]}
            self.assertTrue(marks[2].get("repeat_start"))
            self.assertEqual((marks[5]["volta"], marks[6]["volta"]), ("1", "2"))


if __name__ == "__main__":
    unittest.main()
