"""File backend: an easier version of a score (MusicXML round trip, the source is never modified).

Steps (each optional):

- ``remove_ornaments``: ornaments (trills, mordents, turns, tremolo), arpeggio signs and grace notes go.
- ``min_duration``: every voice is put on a grid (16th, eighth, quarter or half note): per grid cell the first note (or chord) stays and
  lasts until the next one; shorter notes and tuplets disappear. Lyrics of dropped notes are lost (counted in the result).
- ``chords="top"``: chords keep only their highest note.
- ``fit_range``: notes outside the amateur range of the instrument are moved by octaves into it (MuseScore's ranges, see :mod:`ranges`).
- ``remove_articulations``: staccato, accents, tenuto and similar marks go.
"""
from __future__ import annotations

import tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from . import ranges, scores
from .errors import MuseScoreError
from .spanners import _read

GRIDS = {"none": None, "16th": Fraction(1, 4), "eighth": Fraction(1, 2), "quarter": Fraction(1), "half": Fraction(2)}
DIV = 48                       # divisions per quarter in the written file
TYPES = [(Fraction(4), "whole"), (Fraction(2), "half"), (Fraction(1), "quarter"), (Fraction(1, 2), "eighth"), (Fraction(1, 4), "16th"),
         (Fraction(1, 8), "32nd"), (Fraction(1, 16), "64th")]
WRITABLE = sorted([(b * f, name, dots) for b, name in TYPES for f, dots in ((Fraction(1), 0), (Fraction(3, 2), 1), (Fraction(7, 4), 2)) if b * f <= 4],
                  key=lambda x: -x[0])
STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
STRUCTURE = ("attributes", "print", "barline", "backup", "forward")


def _midi(note: ET.Element) -> int | None:
    pitch = note.find("pitch")
    if pitch is None:
        return None
    return (int(pitch.findtext("octave")) + 1) * 12 + STEPS[pitch.findtext("step")] + int(float(pitch.findtext("alter") or 0))


def _pieces(length: Fraction) -> list[tuple[Fraction, str, int]]:
    pieces, remaining = [], length
    while remaining > 0:
        piece = next((w for w in WRITABLE if w[0] <= remaining), None)
        if piece is None:
            break
        pieces.append(piece)
        remaining -= piece[0]
    return pieces


class _Stats:
    def __init__(self):
        self.ornaments = self.grace = self.articulations = self.dropped = self.lyrics_lost = self.chord_notes = self.octaved = 0


def _clean_note(note: ET.Element, stats: _Stats, remove_ornaments: bool, remove_articulations: bool) -> None:
    for notations in note.findall("notations"):
        for child in list(notations):
            if remove_ornaments and child.tag in ("ornaments", "arpeggiate", "non-arpeggiate", "glissando", "slide"):
                stats.ornaments += 1
                notations.remove(child)
            elif remove_articulations and child.tag == "articulations":
                stats.articulations += len(list(child))
                notations.remove(child)
            elif child.tag == "tuplet":
                notations.remove(child)
        if not list(notations):
            note.remove(notations)


def _ties(note: ET.Element) -> set[str]:
    return {tie.get("type") for tie in note.findall("tie")}


def _continues(previous: dict, group: dict) -> bool:
    """True if every note of ``group`` is the tied end of a note in ``previous`` (same pitch)."""
    notes = [n for n in group["notes"] if n.find("pitch") is not None]
    before = {_midi(n) for n in previous["notes"] if "start" in _ties(n)}
    return bool(notes) and all("stop" in _ties(n) and _midi(n) in before for n in notes)


def _untie(previous: dict, group: dict) -> None:
    """Carry the tie state of the dropped continuation over to the kept note (start stays only if the continuation went on)."""
    going_on = {_midi(n) for n in group["notes"] if "start" in _ties(n)}
    for note in previous["notes"]:
        if _midi(note) in going_on:
            continue
        for tie in [x for x in note.findall("tie") if x.get("type") == "start"]:
            note.remove(tie)
        for notations in note.findall("notations"):
            for tied in [x for x in notations.findall("tied") if x.get("type") == "start"]:
                notations.remove(tied)


def _rescale(element: ET.Element, factor: Fraction) -> None:
    for offset in element.iter("offset"):
        offset.text = str(round(Fraction(offset.text or "0") * factor))


def _simplify_measure(measure: ET.Element, state: dict, grid: Fraction | None, stats: _Stats, options: dict, part_range) -> None:
    children = list(measure)
    leading, trailing, pending = [], [], []
    groups: list[dict] = []                    # {voice, onset, duration, notes, attached}
    position = Fraction(0)
    last_onset = Fraction(0)
    for child in children:
        tag = child.tag
        if tag == "attributes":
            if child.findtext("divisions"):
                state["divisions"] = Fraction(child.findtext("divisions"))
                child.find("divisions").text = str(DIV)
            if child.find("time") is not None:
                beats = sum(int(b) for b in (child.findtext("time/beats") or "4").split("+"))
                state["length"] = Fraction(beats * 4, int(child.findtext("time/beat-type") or 4))
            (leading if not groups else pending).append(child)
        elif tag == "print" or (tag == "barline" and child.get("location") == "left"):
            leading.append(child)
        elif tag == "barline":
            trailing.append(child)
        elif tag == "backup":
            position -= Fraction(child.findtext("duration") or 0) / state["divisions"]
        elif tag == "forward":
            position += Fraction(child.findtext("duration") or 0) / state["divisions"]
        elif tag == "note":
            if child.find("grace") is not None:
                if options["remove_ornaments"]:
                    stats.grace += 1
                    continue
                pending.append(child)
                continue
            duration = Fraction(child.findtext("duration") or 0) / state["divisions"]
            if child.find("chord") is not None and groups:
                groups[-1]["notes"].append(child)
                continue
            groups.append({"voice": child.findtext("voice") or "1", "onset": position, "duration": duration, "notes": [child], "attached": pending})
            pending = []
            last_onset = position
            position += duration
        else:
            _rescale(child, Fraction(DIV) / state["divisions"])
            pending.append(child)
    trailing = pending + trailing
    length = state.get("length", Fraction(4))
    if measure.get("implicit") == "yes":
        length = max((g["onset"] + g["duration"] for g in groups), default=length)
    # per voice, in order
    voices: dict[str, list[dict]] = {}
    for group in groups:
        voices.setdefault(group["voice"], []).append(group)
    for measure_child in children:
        measure.remove(measure_child)
    for element in leading:
        measure.append(element)
    first_voice = True
    for voice, items in voices.items():
        items.sort(key=lambda g: g["onset"])
        if grid:
            kept: list[dict] = []
            for group in items:
                if kept and _continues(kept[-1], group):
                    # a tied continuation inside the measure is part of the previous note (its length follows the grid anyway)
                    _untie(kept[-1], group)
                    kept[-1]["attached"] += group["attached"]
                    continue
                cell = (group["onset"] / grid).__floor__() * grid
                rest = group["notes"][0].find("rest") is not None
                if kept and kept[-1]["onset"] == cell:
                    previous_rest = kept[-1]["notes"][0].find("rest") is not None
                    if previous_rest and not rest:
                        # a note wins over a rest in the same cell
                        stats.dropped += 1
                        group["attached"] = kept[-1]["attached"] + group["attached"]
                        group["onset"] = cell
                        kept[-1] = group
                        continue
                    stats.dropped += len(group["notes"]) if not rest else 0
                    stats.lyrics_lost += sum(len(n.findall("lyric")) for n in group["notes"])
                    kept[-1]["attached"] += group["attached"]
                    continue
                group["onset"] = cell
                kept.append(group)
            for index, group in enumerate(kept):
                end = kept[index + 1]["onset"] if index + 1 < len(kept) else min(length, ((group["onset"] + group["duration"]) / grid).__ceil__() * grid)
                group["duration"] = max(end - group["onset"], grid)
            items = kept
        if not first_voice:
            backup = ET.Element("backup")
            ET.SubElement(backup, "duration").text = str(int(length * DIV))
            measure.append(backup)
        first_voice = False
        position = Fraction(0)
        for group in items:
            if group["onset"] > position:
                forward = ET.Element("forward")
                ET.SubElement(forward, "duration").text = str(int((group["onset"] - position) * DIV))
                ET.SubElement(forward, "voice").text = voice
                measure.append(forward)
            for element in group["attached"]:
                measure.append(element)
            notes = group["notes"]
            if options["chords"] == "top" and len(notes) > 1:
                pitched = [n for n in notes if _midi(n) is not None]
                if pitched:
                    top = max(pitched, key=_midi)
                    stats.chord_notes += len(notes) - 1
                    if top is not notes[0]:
                        for lyric in notes[0].findall("lyric"):
                            top.append(lyric)
                        flag = top.find("chord")
                        if flag is not None:
                            top.remove(flag)
                    notes = [top]
            if part_range:
                for note in notes:
                    pitch = _midi(note)
                    if pitch is None:
                        continue
                    low, high = part_range
                    shift = 0
                    while pitch + shift > high:
                        shift -= 12
                    while pitch + shift < low:          # a range under an octave may end above it: low wins
                        shift += 12
                    if shift:
                        octave = note.find("pitch/octave")
                        octave.text = str(int(octave.text) + shift // 12)
                        stats.octaved += 1
            pieces = _pieces(group["duration"]) if grid or group["notes"][0].find("time-modification") is None else None
            for note in notes:
                _clean_note(note, stats, options["remove_ornaments"], options["remove_articulations"])
            if pieces is None:
                # no grid: keep tuplets and the original written values
                for note in notes:
                    note.find("duration").text = str(int(group["duration"] * DIV))
                    measure.append(note)
                position = group["onset"] + group["duration"]
                continue
            for piece_index, (value, name, dots) in enumerate(pieces):
                first, last = piece_index == 0, piece_index == len(pieces) - 1
                for note_index, note in enumerate(notes):
                    copy = note if first else ET.fromstring(ET.tostring(note))
                    if not first:
                        for tag in ("lyric", "notations"):
                            for element in copy.findall(tag):
                                copy.remove(element)
                    for tag in ("time-modification", "dot", "type"):
                        for element in copy.findall(tag):
                            copy.remove(element)
                    copy.find("duration").text = str(int(value * DIV))
                    if note_index and copy.find("chord") is None:
                        copy.insert(0, ET.Element("chord"))
                    elif not note_index:
                        for flag in copy.findall("chord"):
                            copy.remove(flag)
                    is_rest = copy.find("rest") is not None
                    # element order: ... duration, tie, voice, type, dot ...
                    children_now = list(copy)
                    anchor = next((i for i, c in enumerate(children_now) if c.tag in ("accidental", "time-modification", "stem", "notehead", "staff", "beam", "notations", "lyric")), len(children_now))
                    type_element = ET.Element("type")
                    type_element.text = name
                    insert = [type_element] + [ET.Element("dot") for _ in range(dots)]
                    for offset, element in enumerate(insert):
                        copy.insert(anchor + offset, element)
                    if not is_rest and len(pieces) > 1:
                        ties = []
                        if not first:
                            ties.append("stop")
                        if not last:
                            ties.append("start")
                        for kind in ties:
                            if not any(t.get("type") == kind for t in copy.findall("tie")):
                                index = list(copy).index(copy.find("duration")) + 1
                                copy.insert(index, ET.Element("tie", {"type": kind}))
                                notations = copy.find("notations")
                                if notations is None:
                                    notations = ET.Element("notations")
                                    lyric = copy.find("lyric")
                                    copy.insert(list(copy).index(lyric) if lyric is not None else len(copy), notations)
                                notations.insert(0, ET.Element("tied", {"type": kind}))
                    measure.append(copy)
            position = group["onset"] + group["duration"]
    for element in trailing:
        measure.append(element)


def simplify_score(path: str, output: str, min_duration: str = "eighth", remove_ornaments: bool = True, chords: str = "keep",
                   fit_range: bool = True, remove_articulations: bool = False, overwrite: bool = False) -> dict:
    if min_duration not in GRIDS:
        raise MuseScoreError("invalid_arguments", f"min_duration must be one of {', '.join(GRIDS)}.")
    if chords not in ("keep", "top"):
        raise MuseScoreError("invalid_arguments", "chords must be 'keep' or 'top'.")
    source = scores.resolve_score(path)
    with tempfile.TemporaryDirectory(prefix="ms-simplify-") as temp:
        work = Path(temp)
        base = source
        if source.suffix.lower() not in (".mscz", ".mscx"):
            base = work / "source.mscz"
            scores.export_score(str(source), str(base))
        part_ranges = []
        if fit_range:
            tree, _inner = _read(base)
            parts = ranges._parts(tree.getroot().find("Score"))
            table, _ = ranges.instrument_table()
            for part in parts:
                known = table.get(part["instrument_id"] or "", {})
                part_ranges.append(None if part["drumset"] or known.get("drumset") else (part["own"].get("amateur") or known.get("amateur")))
        xml_path = work / "full.musicxml"
        scores.export_score(str(base), str(xml_path))
        tree = ET.parse(xml_path)
        root = tree.getroot()
        stats = _Stats()
        options = {"remove_ornaments": remove_ornaments, "remove_articulations": remove_articulations, "chords": chords}
        for index, part in enumerate(root.findall("part")):
            state = {"divisions": Fraction(1)}
            part_range = part_ranges[index] if index < len(part_ranges) else None
            for measure in part.findall("measure"):
                _simplify_measure(measure, state, GRIDS[min_duration], stats, options, part_range)
        result_xml = work / "simple.musicxml"
        tree.write(result_xml, encoding="utf-8", xml_declaration=True)
        exported = scores.export_score(str(result_xml), output, overwrite=overwrite)
    return {"source": str(source), "files": exported["files"], "min_duration": min_duration, "chords": chords,
            "changes": {"ornaments_removed": stats.ornaments, "grace_notes_removed": stats.grace, "articulations_removed": stats.articulations,
                        "notes_dropped_by_rhythm": stats.dropped, "lyrics_lost": stats.lyrics_lost, "chord_notes_removed": stats.chord_notes,
                        "notes_moved_by_octave": stats.octaved}}
