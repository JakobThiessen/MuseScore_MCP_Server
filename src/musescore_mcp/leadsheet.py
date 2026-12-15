"""File backend: lead sheet (melody + chord symbols) from a full score.

The score goes through a MusicXML export: the melody part is kept (top note of chords, voice 1 of the first staff), every other
part is removed, and chord symbols are placed above the melody. They come from the score itself (chord symbols in any part) or
from :func:`analysis.chords_on_grid` (template match on all pitched parts). A chord change inside a long melody note is written
with a MusicXML ``offset``. MuseScore then imports the result. The source is never modified.
"""
from __future__ import annotations

import re
import tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from . import analysis, scores
from .abc import CHORD_DEGREES, CHORD_KINDS
from .errors import MuseScoreError

# MusicXML kind -> chord suffix when the file gives no text (the usual spelling, not the first match of CHORD_KINDS)
KIND_SUFFIX = {"major": "", "minor": "m", "augmented": "aug", "diminished": "dim", "dominant": "7", "major-seventh": "maj7",
               "minor-seventh": "m7", "diminished-seventh": "dim7", "augmented-seventh": "aug7", "half-diminished": "m7b5",
               "major-minor": "mmaj7", "major-sixth": "6", "minor-sixth": "m6", "dominant-ninth": "9", "major-ninth": "maj9",
               "minor-ninth": "m9", "dominant-11th": "11", "dominant-13th": "13", "suspended-second": "sus2", "suspended-fourth": "sus4",
               "power": "5", "none": ""}
RHYTHMS = {"beat": Fraction(1), "half": Fraction(2), "measure": None}
STEP_SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _midi(note: ET.Element) -> int:
    pitch = note.find("pitch")
    return (int(pitch.findtext("octave")) + 1) * 12 + STEP_SEMITONES[pitch.findtext("step")] + int(float(pitch.findtext("alter") or 0))


def _harmony_element(name: str) -> ET.Element:
    match = re.match(r"^([A-G])([#b]?)(.*?)(?:/([A-G])([#b]?))?$", name)
    if not match:
        raise MuseScoreError("invalid_arguments", f"Cannot write chord symbol {name!r}.")
    step, accidental, suffix, bass, bass_accidental = match.groups()
    harmony = ET.Element("harmony")
    root = ET.SubElement(harmony, "root")
    ET.SubElement(root, "root-step").text = step
    if accidental:
        ET.SubElement(root, "root-alter").text = "1" if accidental == "#" else "-1"
    kind = next((k for s, k in CHORD_KINDS if s == suffix), "major")
    ET.SubElement(harmony, "kind", {"text": suffix}).text = kind
    if bass:
        element = ET.SubElement(harmony, "bass")
        ET.SubElement(element, "bass-step").text = bass
        if bass_accidental:
            ET.SubElement(element, "bass-alter").text = "1" if bass_accidental == "#" else "-1"
    for value, alter, kind_name in CHORD_DEGREES.get(suffix, []):
        degree = ET.SubElement(harmony, "degree")
        ET.SubElement(degree, "degree-value").text = str(value)
        ET.SubElement(degree, "degree-alter").text = str(alter)
        ET.SubElement(degree, "degree-type").text = kind_name
    return harmony


def _harmony_name(element: ET.Element) -> str | None:
    step = element.findtext("root/root-step")
    if not step:
        return None
    alter = {"1": "#", "-1": "b"}.get((element.findtext("root/root-alter") or "").strip().split(".")[0], "")
    kind = element.find("kind")
    if kind is not None and kind.get("text") is not None:
        suffix = kind.get("text")
    else:
        suffix = KIND_SUFFIX.get((kind.text or "").strip() if kind is not None else "major", "")
        added = [d.findtext("degree-value") for d in element.findall("degree") if d.findtext("degree-type") == "add"]
        if suffix == "" and added == ["9"]:
            suffix = "add9"
    bass = element.findtext("bass/bass-step")
    bass_alter = {"1": "#", "-1": "b"}.get((element.findtext("bass/bass-alter") or "").strip().split(".")[0], "")
    return step + alter + suffix + (f"/{bass}{bass_alter}" if bass else "")


def _existing_chords(root: ET.Element) -> list[dict]:
    """Chord symbols already in the score: (measure, beat in quarters, name), first part that has one at a position wins."""
    found: dict[tuple[int, Fraction], str] = {}
    for part in root.findall("part"):
        divisions = Fraction(1)
        for number, measure in enumerate(part.findall("measure"), 1):
            position, last = Fraction(0), Fraction(0)
            for child in measure:
                if child.tag == "attributes" and child.findtext("divisions"):
                    divisions = Fraction(child.findtext("divisions"))
                elif child.tag == "harmony":
                    offset = Fraction(child.findtext("offset") or 0) / divisions
                    name = _harmony_name(child)
                    if name:
                        found.setdefault((number, position + offset), name)
                elif child.tag == "note":
                    if child.find("grace") is not None:
                        continue
                    duration = Fraction(child.findtext("duration") or 0) / divisions
                    if child.find("chord") is None:
                        last = position
                        position += duration
                elif child.tag == "backup":
                    position -= Fraction(child.findtext("duration") or 0) / divisions
                elif child.tag == "forward":
                    position += Fraction(child.findtext("duration") or 0) / divisions
    chords = [{"measure": m, "beat": b, "chord": name} for (m, b), name in sorted(found.items())]
    return [c for i, c in enumerate(chords) if i == 0 or c["chord"] != chords[i - 1]["chord"] or c["measure"] != chords[i - 1]["measure"]]


def _melody_only(part: ET.Element) -> None:
    """Keep voice 1 of staff 1 and the top note of every chord; drop harmonies (they are placed again)."""
    for measure in part.findall("measure"):
        children = list(measure)
        keep: list[ET.Element] = []
        skipping = False
        for child in children:
            if child.tag == "backup":
                skipping = True               # MuseScore writes voice 1 of staff 1 first, then backs up for other voices/staves
                continue
            if skipping and child.tag in ("note", "forward", "direction", "harmony", "figured-bass"):
                continue
            if child.tag == "harmony":
                continue
            if child.tag == "attributes":
                for staves in child.findall("staves"):
                    child.remove(staves)
                for element in list(child):
                    if element.get("number") not in (None, "1") and element.tag in ("clef", "staff-details", "transpose"):
                        child.remove(element)
                    elif element.get("number") == "1":
                        del element.attrib["number"]
            if child.tag == "note":
                for staff in child.findall("staff"):
                    child.remove(staff)
            keep.append(child)
        # top note of each chord
        result: list[ET.Element] = []
        group: list[ET.Element] = []

        def flush():
            if not group:
                return
            pitched = [n for n in group if n.find("pitch") is not None]
            best = max(pitched, key=_midi) if pitched else group[0]
            if best is not group[0]:
                for lyric in group[0].findall("lyric"):
                    best.append(lyric)
                chord_flag = best.find("chord")
                if chord_flag is not None:
                    best.remove(chord_flag)
                # notations of the first note (ties of the whole chord, slurs, articulations) stay with the kept note
                best_notations = best.find("notations")
                for notation in group[0].findall("notations"):
                    if best_notations is None:
                        best.append(notation)
                    else:
                        for item in notation:
                            if item.tag not in ("tied",):
                                best_notations.append(item)
            result.append(best)
            group.clear()

        for child in keep:
            if child.tag == "note" and child.find("chord") is not None and group:
                group.append(child)
                continue
            flush()
            if child.tag == "note":
                group.append(child)
            else:
                result.append(child)
        flush()
        for child in children:
            measure.remove(child)
        for child in result:
            measure.append(child)


def _place(part: ET.Element, chords: list[dict]) -> tuple[int, list[dict]]:
    by_measure: dict[int, list[dict]] = {}
    for chord in chords:
        by_measure.setdefault(chord["measure"], []).append(chord)
    placed, skipped = 0, []
    divisions = Fraction(1)
    for number, measure in enumerate(part.findall("measure"), 1):
        children = list(measure)
        for child in children:
            if child.tag == "attributes" and child.findtext("divisions"):
                divisions = Fraction(child.findtext("divisions"))
        wanted = by_measure.get(number)
        if not wanted:
            continue
        starts = []
        position = Fraction(0)
        for child in children:
            if child.tag == "note" and child.find("chord") is None and child.find("grace") is None:
                duration = Fraction(child.findtext("duration") or 0) / divisions
                starts.append((position, duration, child))
                position += duration
            elif child.tag == "forward":
                position += Fraction(child.findtext("duration") or 0) / divisions
        for chord in wanted:
            beat = Fraction(chord["beat"])
            host = next(((s, d, n) for s, d, n in starts if s <= beat < s + d), None)
            if host is None:
                skipped.append({"measure": number, "beat": float(beat), "chord": chord["chord"], "reason": "no melody note or rest at this position"})
                continue
            element = _harmony_element(chord["chord"])
            if beat > host[0]:
                ET.SubElement(element, "offset").text = str(int((beat - host[0]) * divisions)) if ((beat - host[0]) * divisions).denominator == 1 else "0"
            index = list(measure).index(host[2])
            measure.insert(index, element)
            placed += 1
    return placed, skipped


def create_lead_sheet(path: str, output: str, melody_part: int = 1, chords: str = "auto", chord_rhythm: str = "beat", overwrite: bool = False) -> dict:
    """Write a lead sheet: the melody part with chord symbols (from the score or recognised from all parts)."""
    if chords not in ("auto", "existing", "analysis"):
        raise MuseScoreError("invalid_arguments", "chords must be 'auto', 'existing' or 'analysis'.")
    if chord_rhythm not in RHYTHMS:
        raise MuseScoreError("invalid_arguments", f"chord_rhythm must be one of {', '.join(RHYTHMS)}.")
    source = scores.resolve_score(path)
    with tempfile.TemporaryDirectory(prefix="ms-leadsheet-") as temp:
        work = Path(temp)
        xml_path = work / "full.musicxml"
        scores.export_score(str(source), str(xml_path))
        tree = ET.parse(xml_path)
        root = tree.getroot()
        parts = root.findall("part")
        if not 1 <= melody_part <= len(parts):
            raise MuseScoreError("invalid_arguments", f"melody_part must be 1..{len(parts)}.")
        existing = _existing_chords(root)
        used = chords
        if chords == "existing" or (chords == "auto" and existing):
            found, used = existing, "existing"
            if chord_rhythm == "measure":
                firsts = {}
                for chord in found:
                    firsts.setdefault(chord["measure"], chord)
                found = list(firsts.values())
        else:
            # with accompaniment, the melody stays out of the analysis (its passing notes would change the chord names)
            analysed = xml_path
            if len(parts) > 1:
                accompaniment = ET.ElementTree(ET.fromstring(ET.tostring(root)))
                acc_root = accompaniment.getroot()
                acc_root.remove(acc_root.findall("part")[melody_part - 1])
                analysed = work / "accompaniment.musicxml"
                accompaniment.write(analysed, encoding="utf-8", xml_declaration=True)
            notes, lengths = analysis._read_notes(analysed)
            found, used = analysis.chords_on_grid(notes, lengths, RHYTHMS[chord_rhythm] or Fraction(1), chord_rhythm == "measure"), "analysis"
            fifths = int(root.findtext(".//attributes/key/fifths") or 0)
            for chord in found:
                chord["chord"] = analysis.respell(chord["chord"], fifths)
        melody = parts[melody_part - 1]
        part_id = melody.get("id")
        for part in parts:
            if part is not melody:
                root.remove(part)
        part_list = root.find("part-list")
        for element in list(part_list):
            if element.tag == "score-part" and element.get("id") != part_id:
                part_list.remove(element)
            elif element.tag == "part-group":
                part_list.remove(element)
        _melody_only(melody)
        placed, skipped = _place(melody, found)
        lead = work / "lead.musicxml"
        tree.write(lead, encoding="utf-8", xml_declaration=True)
        exported = scores.export_score(str(lead), output, overwrite=overwrite)
    return {"source": str(source), "files": exported["files"], "melody_part": melody_part, "chords_from": used, "chord_symbols": placed,
            "chords": [{"measure": c["measure"], "beat": float(Fraction(c["beat"]) * 1), "chord": c["chord"]} for c in found][:500],
            "skipped": skipped}
