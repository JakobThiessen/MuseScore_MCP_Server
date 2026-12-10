"""File backend: add voltas (repeat endings) and hairpins (crescendo/diminuendo) by editing the score XML.

The MuseScore 4.7 plugin API cannot create these elements (docs/LIMITS.md), but the file format can express them. The
source is never modified: the result is a new .mscz/.mscx file. The XML layout was taken from scores that MuseScore 4.7.8
wrote itself (MusicXML import of wedges and endings); positions are relative ``location`` entries (measures + fractions of
a whole note). Measure-precise placement works everywhere; beat-precise hairpins need voices without tuplets.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from fractions import Fraction
from pathlib import Path
import xml.etree.ElementTree as ET

from . import scores
from .errors import MuseScoreError

_DURATIONS = {"whole": Fraction(1), "half": Fraction(1, 2), "quarter": Fraction(1, 4), "eighth": Fraction(1, 8),
              "16th": Fraction(1, 16), "32nd": Fraction(1, 32), "64th": Fraction(1, 64), "128th": Fraction(1, 128),
              "256th": Fraction(1, 256), "512th": Fraction(1, 512), "1024th": Fraction(1, 1024)}
MAX_ITEMS = 64


def _fmt(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def _text(element: ET.Element, tag: str, default: str | None = None) -> str | None:
    child = element.find(tag)
    return child.text.strip() if child is not None and child.text else default


def _content_duration(element: ET.Element, scale: Fraction, measure_len: Fraction) -> Fraction:
    kind = _text(element, "durationType")
    if kind == "measure":
        text = _text(element, "duration")
        return Fraction(text) if text else measure_len
    if kind not in _DURATIONS:
        raise MuseScoreError("unsupported_content", f"Unknown duration type '{kind}' in the score.")
    dots = int(_text(element, "dots", "0") or 0)
    return _DURATIONS[kind] * (2 - Fraction(1, 2 ** dots)) * scale


class _Staff:
    """A parsed <Staff> element: measure lengths and tick lookup inside voices."""

    def __init__(self, staff: ET.Element):
        self.measures = staff.findall("Measure")
        self.lengths: list[Fraction] = []
        current = Fraction(4, 4)
        for measure in self.measures:
            for voice in measure.findall("voice"):
                for sig in voice.findall("TimeSig"):
                    n, d = _text(sig, "sigN"), _text(sig, "sigD")
                    if n and d:
                        current = Fraction(int(n), int(d))
            override = _text(measure, "len")
            self.lengths.append(Fraction(override) if override else current)

    def voice(self, measure: int, voice: int) -> ET.Element:
        voices = self.measures[measure].findall("voice")
        if voice >= len(voices):
            raise MuseScoreError("invalid_arguments", f"Measure {measure + 1} has no voice {voice + 1}.")
        return voices[voice]

    def insertion_index(self, measure: int, voice: int, position: Fraction) -> int:
        """Child index in the voice before which an element at ``position`` (fraction of a whole note) is inserted."""
        voice_element = self.voice(measure, voice)
        length = self.lengths[measure]
        if position < 0 or position > length:
            raise MuseScoreError("invalid_arguments", f"Position {_fmt(position)} lies outside measure {measure + 1} (length {_fmt(length)}).")
        tick = Fraction(0)
        scales = [Fraction(1)]
        in_tuplet = False
        for index, child in enumerate(list(voice_element)):
            if child.tag == "Tuplet":
                in_tuplet = True
                normal, actual = _text(child, "normalNotes"), _text(child, "actualNotes")
                scales.append(scales[-1] * Fraction(int(normal or 1), int(actual or 1)))
            elif child.tag == "endTuplet":
                if len(scales) > 1:
                    scales.pop()
            elif child.tag in ("Chord", "Rest"):
                duration = _content_duration(child, scales[-1], length)
                if tick == position:
                    return index
                if tick < position < tick + duration:
                    raise MuseScoreError("invalid_arguments", f"Position {_fmt(position)} in measure {measure + 1} does not fall on a note or rest start (use the beat of a note).")
                tick += duration
        if in_tuplet and position != length and position != 0:
            raise MuseScoreError("unsupported_content", f"Measure {measure + 1} voice {voice + 1} contains tuplets: use whole measures or another voice.")
        return len(list(voice_element))


def _location(delta_measures: int, fractions: Fraction) -> ET.Element:
    location = ET.Element("location")
    if delta_measures:
        ET.SubElement(location, "measures").text = str(delta_measures)
    if fractions:
        ET.SubElement(location, "fractions").text = _fmt(fractions)
    return location


def _spanner(kind: str, body: ET.Element | None, side: str, delta_measures: int, fractions: Fraction) -> ET.Element:
    spanner = ET.Element("Spanner", {"type": kind})
    if body is not None:
        spanner.append(body)
    ET.SubElement(spanner, side).append(_location(delta_measures, fractions))
    return spanner


def _end_anchor(staff: _Staff, measure: int, position: Fraction):
    """The end of a measure that has a successor is written as the start of the next measure (as MuseScore does)."""
    if position == staff.lengths[measure] and measure + 1 < len(staff.measures):
        return measure + 1, Fraction(0)
    return measure, position


def _add_hairpin(staff: _Staff, item: dict) -> None:
    voice = item.get("voice", 1) - 1
    start_m = item["measure"] - 1
    end_m = item.get("to_measure", item["measure"]) - 1
    if not (0 <= start_m < len(staff.measures) and 0 <= end_m < len(staff.measures)):
        raise MuseScoreError("invalid_arguments", f"Hairpin measures must lie within 1..{len(staff.measures)}.")
    start_pos = Fraction(item.get("beat", 0)).limit_denominator(64) / 4
    if item.get("to_beat") is not None:
        end_pos = Fraction(item["to_beat"]).limit_denominator(64) / 4
    else:
        end_pos = staff.lengths[end_m]               # default: to the end of the last measure
    end_m, end_pos = _end_anchor(staff, end_m, end_pos)
    if (end_m, end_pos) <= (start_m, start_pos):
        raise MuseScoreError("invalid_arguments", "A hairpin must end after it starts.")
    delta, fractions = end_m - start_m, end_pos - start_pos
    body = ET.Element("HairPin")
    ET.SubElement(body, "subtype").text = "0" if item["kind"] == "crescendo" else "1"
    ET.SubElement(body, "direction").text = {"above": "up", "below": "down"}[item.get("placement", "below")]
    start_index = staff.insertion_index(start_m, voice, start_pos)       # both indexes first, then insert
    end_index = staff.insertion_index(end_m, voice, end_pos)
    end_voice, start_voice = staff.voice(end_m, voice), staff.voice(start_m, voice)
    # the end lies behind the start (also inside one voice), so inserting it first keeps start_index valid
    end_voice.insert(end_index, _spanner("HairPin", None, "prev", -delta, -fractions))
    start_voice.insert(start_index, _spanner("HairPin", body, "next", delta, fractions))


def _add_volta(staff: _Staff, item: dict) -> None:
    start_m, end_m = item["measure_from"] - 1, item["measure_to"] - 1
    if not (0 <= start_m <= end_m < len(staff.measures)):
        raise MuseScoreError("invalid_arguments", f"Volta measures must lie within 1..{len(staff.measures)} with measure_from <= measure_to.")
    endings = item["endings"]
    if not endings or any(not isinstance(e, int) or not 1 <= e <= 9 for e in endings) or len(set(endings)) != len(endings):
        raise MuseScoreError("invalid_arguments", "endings must be distinct integers 1..9, e.g. [1] or [1, 2].")
    text = ", ".join(str(e) for e in sorted(endings))
    anchor_m, end_pos = _end_anchor(staff, end_m, staff.lengths[end_m])
    delta = anchor_m - start_m
    fractions = end_pos if delta == 0 else Fraction(0)
    body = ET.Element("Volta")
    if item.get("closed", True):
        ET.SubElement(body, "endHookType").text = "1"
    ET.SubElement(body, "beginText").text = text
    ET.SubElement(body, "endings").text = text
    start_index = staff.insertion_index(start_m, 0, Fraction(0))
    end_index = staff.insertion_index(anchor_m, 0, end_pos)
    staff.voice(anchor_m, 0).insert(end_index, _spanner("Volta", None, "prev", -delta, -fractions))
    staff.voice(start_m, 0).insert(start_index, _spanner("Volta", body, "next", delta, fractions))
    if item.get("repeat_end"):
        measure = staff.measures[end_m]
        if measure.find("endRepeat") is None:
            repeat = ET.Element("endRepeat")
            repeat.text = "2"
            measure.insert(list(measure).index(measure.find("voice")), repeat)


def _chord_note(staff: _Staff, measure: int, voice: int, position: Fraction, note: int, what: str) -> ET.Element:
    """The <Note> (1-based, file order, usually lowest first) of the chord that starts at ``position``."""
    voice_element = staff.voice(measure, voice)
    index = staff.insertion_index(measure, voice, position)
    children = list(voice_element)
    if index >= len(children) or children[index].tag != "Chord":
        raise MuseScoreError("invalid_arguments", f"{what}: no note starts at measure {measure + 1}, beat {float(position * 4):g} in voice {voice + 1}.")
    notes = children[index].findall("Note")
    if not 1 <= note <= len(notes):
        raise MuseScoreError("invalid_arguments", f"{what}: the chord has {len(notes)} note(s), note {note} does not exist.")
    return notes[note - 1]


def _add_glissando(staff: _Staff, item: dict) -> None:
    voice = item.get("voice", 1) - 1
    start_m = item["measure"] - 1
    end_m = item.get("to_measure", item["measure"]) - 1
    if not (0 <= start_m < len(staff.measures) and 0 <= end_m < len(staff.measures)):
        raise MuseScoreError("invalid_arguments", f"Glissando measures must lie within 1..{len(staff.measures)}.")
    start_pos = Fraction(item["beat"]).limit_denominator(64) / 4
    end_pos = Fraction(item["to_beat"]).limit_denominator(64) / 4
    if (end_m, end_pos) <= (start_m, start_pos):
        raise MuseScoreError("invalid_arguments", "A glissando must end on a later note than it starts.")
    first = _chord_note(staff, start_m, voice, start_pos, item.get("note", 1), "glissando start")
    last = _chord_note(staff, end_m, voice, end_pos, item.get("to_note", 1), "glissando end")
    delta, fractions = end_m - start_m, end_pos - start_pos
    body = ET.Element("Glissando")
    if item.get("text"):
        ET.SubElement(body, "text").text = item["text"]
    if item.get("style", "straight") == "wavy":
        ET.SubElement(body, "subtype").text = "1"
    ET.SubElement(body, "diagonal").text = "1"
    last.append(_spanner("Glissando", None, "prev", -delta, -fractions))
    first.append(_spanner("Glissando", body, "next", delta, fractions))


def _read(source: Path) -> tuple[ET.ElementTree, str]:
    if source.suffix.lower() == ".mscx":
        return ET.parse(source), ""
    with zipfile.ZipFile(source) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith(".mscx") and "/" not in n]
        if not names:
            raise MuseScoreError("unsupported_format", "The .mscz archive contains no .mscx score.")
        return ET.ElementTree(ET.fromstring(archive.read(names[0]))), names[0]


def _write(source: Path, tree: ET.ElementTree, inner: str, target: Path) -> None:
    ET.indent(tree, space="  ")
    data = ET.tostring(tree.getroot(), encoding="utf-8", xml_declaration=True)
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-") as directory:
        work = Path(directory) / target.name
        if target.suffix.lower() == ".mscx":
            work.write_bytes(data)
        else:
            with zipfile.ZipFile(work, "w", zipfile.ZIP_DEFLATED) as out:
                if source.suffix.lower() == ".mscx":
                    out.writestr("META-INF/container.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<container><rootfiles><rootfile full-path="score.mscx"/></rootfiles></container>')
                    out.writestr("score.mscx", data)
                else:
                    with zipfile.ZipFile(source) as archive:
                        for info in archive.infolist():
                            out.writestr(info.filename, data if info.filename == inner else archive.read(info.filename))
        os.replace(work, target) if work.drive == target.drive else shutil.move(str(work), target)


def add_spanners(path: str, output: str, voltas: list[dict] | None = None, hairpins: list[dict] | None = None,
                 overwrite: bool = False, glissandi: list[dict] | None = None) -> dict:
    """Write a copy of the score with voltas, hairpins and/or glissandi added. The source is never modified."""
    voltas, hairpins, glissandi = voltas or [], hairpins or [], glissandi or []
    if not voltas and not hairpins and not glissandi:
        raise MuseScoreError("invalid_arguments", "Give voltas, hairpins and/or glissandi.")
    if len(voltas) + len(hairpins) + len(glissandi) > MAX_ITEMS:
        raise MuseScoreError("invalid_arguments", f"At most {MAX_ITEMS} spanners at once.")
    source = scores.resolve_score(path)
    target = Path(output)
    if not target.is_absolute():
        raise MuseScoreError("invalid_arguments", "output must be an absolute path.")
    if target.suffix.lower() not in (".mscz", ".mscx"):
        raise MuseScoreError("unsupported_format", "output must end in .mscz or .mscx.")
    if not target.parent.is_dir():
        raise MuseScoreError("invalid_arguments", f"Output directory does not exist: {target.parent}")
    if target.resolve() == source.resolve():
        raise MuseScoreError("invalid_arguments", "output must differ from the source score.")
    if target.exists() and not overwrite:
        raise MuseScoreError("file_exists", f"Output exists: {target}; pass overwrite=true to replace it.", path=str(target))
    tree, inner = _read(source)
    score = tree.getroot().find("Score")
    if score is None:
        raise MuseScoreError("unsupported_format", "No <Score> element found (is this a MuseScore 4 file?).")
    staves = {s.get("id"): s for s in score.findall("Staff")}
    if not staves:
        raise MuseScoreError("unsupported_format", "The score has no <Staff> content.")
    parsed: dict[str, _Staff] = {}

    def staff_for(number: int) -> _Staff:
        key = str(number)
        if key not in staves:
            raise MuseScoreError("invalid_arguments", f"Staff {number} does not exist (1..{len(staves)}).")
        if key not in parsed:
            parsed[key] = _Staff(staves[key])
        return parsed[key]

    for item in voltas:
        _add_volta(staff_for(1), item)
    for item in hairpins:
        if item.get("kind") not in ("crescendo", "diminuendo"):
            raise MuseScoreError("invalid_arguments", "hairpin kind must be 'crescendo' or 'diminuendo'.")
        if item.get("placement", "below") not in ("above", "below"):
            raise MuseScoreError("invalid_arguments", "hairpin placement must be 'above' or 'below'.")
        _add_hairpin(staff_for(item.get("staff", 1)), item)
    for item in glissandi:
        _add_glissando(staff_for(item.get("staff", 1)), item)
    _write(source, tree, inner, target)
    found = scores.list_elements(str(target), ["HairPin", "Volta", "Glissando"], limit=500)
    return {"source": str(source), "output": str(target), "voltas_added": len(voltas), "hairpins_added": len(hairpins), "glissandi_added": len(glissandi),
            "verified_in_musescore": found["type_counts"]}
