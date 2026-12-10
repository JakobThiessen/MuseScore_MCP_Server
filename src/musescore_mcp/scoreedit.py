"""File backend: barlines, ghost-note parentheses and deleting measures by editing the score XML.

Like :mod:`spanners`, these are things the MuseScore 4.7 plugin API cannot do (``BarLine.subtype`` is read-only, parentheses
cannot be set, measures cannot be removed). The source is never modified; a new .mscz/.mscx file is written and re-opened by
MuseScore as a check.
"""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path
import xml.etree.ElementTree as ET

from . import scores
from .errors import MuseScoreError
from .spanners import _Staff, _chord_note, _read, _write

# tool name -> BarLine <subtype> in the file ("normal" = no explicit BarLine element)
BARLINE_STYLES = {"normal": None, "double": "double", "dashed": "dashed", "dotted": "dotted", "final": "end",
                  "heavy": "heavy", "reverse_final": "reverse-end", "short": "short", "tick": "tick"}
MAX_ITEMS = 128


def _prepare(path: str, output: str, overwrite: bool):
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
    if score is None or not score.findall("Staff"):
        raise MuseScoreError("unsupported_format", "No <Score>/<Staff> content found (is this a MuseScore 4 file?).")
    return source, target, tree, inner, score


def _finish(source: Path, target: Path, tree: ET.ElementTree, inner: str, **result) -> dict:
    _write(source, tree, inner, target)
    info = scores.score_info(str(target))
    return {"source": str(source), "output": str(target), **result, "measures_in_result": (info.get("metadata") or {}).get("measures")}


def set_barlines(path: str, output: str, items: list[dict], overwrite: bool = False) -> dict:
    """Set the barline at the end of measures (all staves). ``normal`` removes an explicit barline."""
    if not 1 <= len(items) <= MAX_ITEMS:
        raise MuseScoreError("invalid_arguments", f"items must contain 1..{MAX_ITEMS} entries.")
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    staves = score.findall("Staff")
    count = len(staves[0].findall("Measure"))
    for item in items:
        style = item.get("style")
        if style not in BARLINE_STYLES:
            raise MuseScoreError("invalid_arguments", f"style must be one of {', '.join(BARLINE_STYLES)}.")
        measure = item["measure"]
        if not 1 <= measure <= count:
            raise MuseScoreError("invalid_arguments", f"measure must be 1..{count}.")
        for staff in staves:
            voice = staff.findall("Measure")[measure - 1].find("voice")
            if voice is None:
                raise MuseScoreError("unsupported_content", f"Measure {measure} has no voice element.")
            for old in voice.findall("BarLine"):
                voice.remove(old)
            subtype = BARLINE_STYLES[style]
            if subtype is not None:
                bar = ET.SubElement(voice, "BarLine")
                ET.SubElement(bar, "subtype").text = subtype
    return _finish(source, target, tree, inner, barlines_set=len(items))


def add_ghost_notes(path: str, output: str, items: list[dict], overwrite: bool = False) -> dict:
    """Put parentheses around notes (ghost notes, optional accidentals). Needs a MuseScore 4.7 score file."""
    if not 1 <= len(items) <= MAX_ITEMS:
        raise MuseScoreError("invalid_arguments", f"items must contain 1..{MAX_ITEMS} entries.")
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    version = tree.getroot().get("version", "0")
    try:
        major_minor = tuple(int(part) for part in version.split("."))
    except ValueError:
        major_minor = (0,)
    if major_minor < (4, 70):
        raise MuseScoreError("unsupported_format", f"Note parentheses are written in the MuseScore 4.7 file format; this file is version {version}. Open and save it with MuseScore 4.7 first.")
    staves = {s.get("id"): _Staff(s) for s in score.findall("Staff")}
    for item in items:
        staff = staves.get(str(item.get("staff", 1)))
        if staff is None:
            raise MuseScoreError("invalid_arguments", f"Staff {item.get('staff', 1)} does not exist (1..{len(staves)}).")
        measure, voice = item["measure"] - 1, item.get("voice", 1) - 1
        if not 0 <= measure < len(staff.measures):
            raise MuseScoreError("invalid_arguments", f"measure must be 1..{len(staff.measures)}.")
        position = Fraction(item.get("beat", 0)).limit_denominator(64) / 4
        note = _chord_note(staff, measure, voice, position, item.get("note", 1), "ghost note")
        if note.find("parentheses") is not None:
            continue
        paren = ET.Element("parentheses")
        paren.text = "both"
        note.insert(0, paren)
        # the chord needs a NoteParenGroup listing the parenthesised note indexes (0-based, file order)
        chord = next(c for c in staff.voice(measure, voice) if c.tag == "Chord" and note in list(c.findall("Note")))
        index = list(chord.findall("Note")).index(note)
        group = chord.find("NoteParenGroup")
        if group is None:
            group = ET.Element("NoteParenGroup")
            ET.SubElement(group, "Notes")
            last_note = list(chord.findall("Note"))[-1]
            chord.insert(list(chord).index(last_note) + 1, group)
        ET.SubElement(group.find("Notes"), "NoteIdx").text = str(index)
    return _finish(source, target, tree, inner, ghost_notes_set=len(items))


def _spanner_extent(measure_index: int, spanner: ET.Element) -> tuple[int, int]:
    delta = 0
    for side in ("next", "prev"):
        element = spanner.find(side)
        if element is not None:
            measures = element.find("location/measures")
            delta = int(measures.text) if measures is not None and measures.text else 0
    return min(measure_index, measure_index + delta), max(measure_index, measure_index + delta)


def delete_measures(path: str, output: str, measure_from: int, measure_to: int, overwrite: bool = False) -> dict:
    """Remove measures from all staves. Refused when a clef/time/key change lies in the range, when measure 1 is included, or when a slur, tie, hairpin, volta etc. crosses the range border."""
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    staves = score.findall("Staff")
    count = len(staves[0].findall("Measure"))
    if not (2 <= measure_from <= measure_to <= count):
        raise MuseScoreError("invalid_arguments", f"measure range must lie within 2..{count} (measure 1 carries clef, time and key and cannot be deleted).")
    if measure_to - measure_from + 1 >= count:
        raise MuseScoreError("invalid_arguments", "The score must keep at least one measure.")
    low, high = measure_from - 1, measure_to - 1
    for staff in staves:
        measures = staff.findall("Measure")
        for index, measure in enumerate(measures):
            for spanner in measure.iter("Spanner"):
                lo, hi = _spanner_extent(index, spanner)
                inside, outside = low <= lo and hi <= high, hi < low or lo > high
                if not inside and not outside:
                    raise MuseScoreError("unsupported_content", f"A spanner ({spanner.get('type')}) starting in measure {lo + 1} and ending in measure {hi + 1} crosses the range {measure_from}-{measure_to}; remove or move it first.")
        for index in range(low, high + 1):
            for tag in ("TimeSig", "KeySig", "Clef"):
                if measures[index].find(f".//{tag}") is not None:
                    raise MuseScoreError("unsupported_content", f"Measure {index + 1} contains a {tag} change; deleting it would change the following measures.")
    for staff in staves:
        measures = staff.findall("Measure")
        for index in range(high, low - 1, -1):
            staff.remove(measures[index])
    return _finish(source, target, tree, inner, deleted=measure_to - measure_from + 1)
