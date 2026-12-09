"""File-side structure analysis (matrix B11, J08): reads a score through its MusicXML export, never modifies the source."""
from __future__ import annotations

import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from . import scores
from .errors import MuseScoreError

MAX_RUN_LENGTH = 16


def _load_musicxml(path: str) -> ET.Element:
    """Parse the score as MusicXML; other formats are exported to a temporary MusicXML first."""
    source = scores.resolve_score(path)
    try:
        if source.suffix.lower() in (".musicxml", ".xml"):
            return ET.parse(source).getroot()
        with tempfile.TemporaryDirectory(prefix="musescore-mcp-") as directory:
            target = Path(directory) / "structure.musicxml"
            scores.export_score(str(source), str(target))
            return ET.parse(target).getroot()
    except ET.ParseError as error:
        raise MuseScoreError("musicxml_parse_failed", f"MusicXML could not be parsed: {error}") from error


def _part(root: ET.Element, part: int) -> ET.Element:
    parts = root.findall("part")
    if not 1 <= part <= len(parts):
        raise MuseScoreError("invalid_arguments", f"part must be 1..{len(parts)} (the score has {len(parts)} part(s)).")
    return parts[part - 1]


def _text(element: ET.Element | None) -> str | None:
    return element.text.strip() if element is not None and element.text else None


def score_structure(path: str, part: int = 1) -> dict:
    """Per measure of one part: time/key changes, tempo, repeats, volta endings, segno/coda/jump marks, rehearsal marks, barline styles.

    Only measures with something to report are listed (``measures``); ``summary`` counts the features.
    """
    root = _load_musicxml(path)
    selected = _part(root, part)
    items, counts = [], {}

    def add(entry: dict, key: str, value) -> None:
        entry.setdefault(key, []).append(value) if key in ("marks", "words", "rehearsal") else entry.__setitem__(key, value)
        counts[key] = counts.get(key, 0) + 1

    for index, measure in enumerate(selected.findall("measure"), start=1):
        entry: dict = {}
        attributes = measure.find("attributes")
        if attributes is not None:
            time = attributes.find("time")
            if time is not None:
                add(entry, "time", f"{_text(time.find('beats'))}/{_text(time.find('beat-type'))}")
            key = attributes.find("key")
            if key is not None and key.find("fifths") is not None:
                add(entry, "key_fifths", int(_text(key.find("fifths"))))
        for direction in measure.findall("direction"):
            for sound in direction.findall("sound"):
                if sound.get("tempo"):
                    add(entry, "tempo", float(sound.get("tempo")))
                for attribute in ("segno", "coda", "tocoda", "dacapo", "dalsegno", "fine"):
                    if sound.get(attribute) is not None:
                        add(entry, "marks", attribute if sound.get(attribute) in ("", "yes") else f"{attribute}={sound.get(attribute)}")
            for node in direction.iter():
                if node.tag in ("segno", "coda"):
                    add(entry, "marks", node.tag)
                elif node.tag == "words" and _text(node):
                    text = _text(node)
                    # MuseScore writes Segno/Coda as SMuFL glyphs inside <words>
                    for glyph, mark in (("", "segno"), ("", "coda"), ("", "varcoda")):
                        if glyph in text:
                            add(entry, "marks", mark)
                            text = text.replace(glyph, "").strip()
                    if text:
                        add(entry, "words", text)
                elif node.tag == "rehearsal" and _text(node):
                    add(entry, "rehearsal", _text(node))
        for barline in measure.findall("barline"):
            location = barline.get("location", "right")
            style = _text(barline.find("bar-style"))
            if style in ("light-light", "light-heavy", "heavy-light", "heavy-heavy", "dashed", "dotted"):
                add(entry, "barline_" + location, style)
            repeat = barline.find("repeat")
            if repeat is not None:
                direction_name = repeat.get("direction")
                if direction_name == "forward":
                    add(entry, "repeat_start", True)
                elif direction_name == "backward":
                    add(entry, "repeat_end", True)
                    add(entry, "repeat_times", int(repeat.get("times", "2")))
            ending = barline.find("ending")
            if ending is not None and ending.get("type") == "start":
                add(entry, "volta", ending.get("number", ""))
        if entry:
            entry["measure"] = index
            if measure.get("number") not in (None, str(index)):
                entry["number"] = measure.get("number")
            items.append(entry)
    total = len(selected.findall("measure"))
    transposition = None
    for transpose in selected.iter("transpose"):
        transposition = {"chromatic": int(_text(transpose.find("chromatic")) or 0), "diatonic": int(_text(transpose.find("diatonic")) or 0)}
        if transpose.find("octave-change") is not None:
            transposition["octave_change"] = int(_text(transpose.find("octave-change")))
        break
    entry_part = {"transposition": transposition} if transposition else {}
    return {"path": str(scores.resolve_score(path)), "part": part, "measures_total": total, **entry_part, "measures": items,
            "summary": {"measures_with_structure": len(items), **counts},
            "note": "Read from the MusicXML export; only features MuseScore writes to MusicXML appear. transposition (only for transposing instruments): chromatic = semitones from written to sounding pitch, e.g. -2 for Bb clarinet."}


def _signature(measure: ET.Element) -> tuple:
    """Pitches, durations and voices of a measure; ornaments, lyrics and text are ignored."""
    notes = []
    for note in measure.findall("note"):
        if note.find("rest") is not None:
            pitch = "rest"
        else:
            pitch_node = note.find("pitch")
            if pitch_node is None:
                pitch = "unpitched"
            else:
                pitch = f"{_text(pitch_node.find('step'))}{_text(pitch_node.find('alter')) or '0'}/{_text(pitch_node.find('octave'))}"
        notes.append((_text(note.find("voice")) or "1", _text(note.find("staff")) or "1", pitch, _text(note.find("duration")) or "0",
                      note.find("chord") is not None))
    return tuple(notes)


def find_repeated_measures(path: str, part: int = 1, max_length: int = 8) -> dict:
    """Find identical measures and runs where a block of measures repeats right after itself (candidates for repeat signs).

    ``identical_measures``: groups of measures with the same notes (ignoring lyrics, chord symbols, text). ``repeated_blocks``: a block
    of ``length`` measures starting at ``start`` that occurs ``occurrences`` times in a row. Measures that are only rests are ignored.
    """
    if not 1 <= max_length <= MAX_RUN_LENGTH:
        raise MuseScoreError("invalid_arguments", f"max_length must be 1..{MAX_RUN_LENGTH}.")
    selected = _part(_load_musicxml(path), part)
    signatures = [_signature(m) for m in selected.findall("measure")]
    silent = [all(n[2] == "rest" for n in s) for s in signatures]
    groups: dict[tuple, list[int]] = {}
    for index, signature in enumerate(signatures):
        if not silent[index]:
            groups.setdefault(signature, []).append(index + 1)
    identical = [{"measures": numbers} for numbers in groups.values() if len(numbers) > 1]
    blocks, i, n = [], 0, len(signatures)
    while i < n:
        best = None
        for length in range(1, min(max_length, (n - i) // 2) + 1):
            block = signatures[i:i + length]
            if all(silent[i:i + length]):
                continue
            reps = 1
            while signatures[i + reps * length:i + (reps + 1) * length] == block:
                reps += 1
            if reps >= 2 and (best is None or reps * length > best[0] * best[1]):
                best = (reps, length)
        if best:
            blocks.append({"start": i + 1, "length": best[1], "occurrences": best[0],
                           "measures": f"{i + 1}-{i + best[0] * best[1]}"})
            i += best[0] * best[1]
        else:
            i += 1
    return {"path": str(scores.resolve_score(path)), "part": part, "measures_total": n,
            "identical_measures": identical, "repeated_blocks": blocks,
            "note": "Suggestions only (nothing is changed). Use live_set_repeats to apply repeat signs."}
