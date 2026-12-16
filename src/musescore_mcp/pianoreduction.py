"""File backend: reduce several parts (e.g. a choir) to a piano score with two staves.

The score goes through a MusicXML export. All pitched notes of the chosen parts (transposing instruments at concert pitch, ties
joined) are split by pitch: notes from ``split`` (MIDI, default 60 = middle C) up go to the right hand, the rest to the left hand.
Each hand becomes one voice of chords: the time axis is cut wherever a note of that hand starts or ends, sustained notes are tied.
Everything is rounded to a grid of sixteenth notes first (**tuplets and finer rhythms are not kept**; the number of moved notes is
reported). Chords are not thinned out: check the result for hands with more notes than can be played. Lyrics, dynamics, articulations
and other markings are **not** carried over; title, composer, tempo, key and time signatures are. The source is never modified.
The two hands are written as ABC, converted by :mod:`abc` and joined as two staves of one piano part.
"""
from __future__ import annotations

import re
import tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from . import abc, scores
from .errors import MuseScoreError

STEPS = "CDEFGAB"
STEP_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
KEYS = ["Cb", "Gb", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#"]
SHARP_ORDER, FLAT_ORDER = "FCGDAEB", "BEADGCF"
GRID = Fraction(1, 4)                      # sixteenth note in quarters


def _key_alters(fifths: int) -> dict[str, int]:
    alters = {step: 0 for step in STEPS}
    for step in (SHARP_ORDER[:fifths] if fifths > 0 else FLAT_ORDER[:-fifths] if fifths < 0 else ""):
        alters[step] = 1 if fifths > 0 else -1
    return alters


def _abc_pitch(step: str, alter: int, octave: int, state: dict, key: dict[str, int]) -> str:
    current = state.get((step, octave), key[step])
    accidental = ""
    if alter != current:
        accidental = {-2: "__", -1: "_", 0: "=", 1: "^", 2: "^^"}[alter]
        state[(step, octave)] = alter
    if octave >= 5:
        return accidental + step.lower() + "'" * (octave - 5)
    return accidental + step + "," * (4 - octave)


def _read_part(part: ET.Element) -> tuple[list[list], dict[int, Fraction], dict[int, int], dict[int, tuple[int, int]], float | None]:
    """Notes [start, end, midi, step, alter, octave] in quarters from the start, measure lengths, keys, time signatures, first tempo."""
    notes: list[list] = []
    lengths: dict[int, Fraction] = {}
    keys: dict[int, int] = {}
    times: dict[int, tuple[int, int]] = {}
    tempo = None
    divisions, start, transpose = Fraction(1), Fraction(0), (0, 0, 0)
    open_ties: dict[tuple, list] = {}
    for number, measure in enumerate(part.findall("measure"), 1):
        position, last, longest = Fraction(0), Fraction(0), Fraction(0)
        for child in measure:
            if child.tag == "attributes":
                if child.findtext("divisions"):
                    divisions = Fraction(child.findtext("divisions"))
                if child.find("key") is not None:
                    keys[number] = int(child.findtext("key/fifths") or 0)
                if child.find("time") is not None:
                    times[number] = (int(child.findtext("time/beats") or 4), int(child.findtext("time/beat-type") or 4))
                if child.find("transpose") is not None:
                    transpose = (int(child.findtext("transpose/diatonic") or 0), int(child.findtext("transpose/chromatic") or 0), int(child.findtext("transpose/octave-change") or 0))
            elif child.tag == "direction" and tempo is None:
                sound = child.find("sound")
                if sound is not None and sound.get("tempo"):
                    tempo = float(sound.get("tempo"))
            elif child.tag == "note":
                duration = Fraction(child.findtext("duration") or 0) / divisions
                chord = child.find("chord") is not None
                at = last if chord else position
                pitch = child.find("pitch")
                if child.find("grace") is None and pitch is not None:
                    step, octave = pitch.findtext("step"), int(pitch.findtext("octave"))
                    alter = int(float(pitch.findtext("alter") or 0))
                    midi = (octave + 1) * 12 + STEP_PC[step] + alter
                    diatonic, chromatic, octave_change = transpose
                    if diatonic or chromatic or octave_change:
                        index = octave * 7 + STEPS.index(step) + diatonic + 7 * octave_change
                        midi += chromatic + 12 * octave_change
                        step, octave = STEPS[index % 7], index // 7
                        alter = midi - ((octave + 1) * 12 + STEP_PC[step])
                    if abs(alter) <= 2:
                        key = (child.findtext("staff"), child.findtext("voice"), midi)
                        ties = {t.get("type") for t in child.findall("tie")}
                        begin = start + at
                        if "stop" in ties and key in open_ties:
                            record = open_ties[key]
                            record[1] = begin + duration
                        else:
                            record = [begin, begin + duration, midi, step, alter, octave]
                            notes.append(record)
                        if "start" in ties:
                            open_ties[key] = record
                        else:
                            open_ties.pop(key, None)
                if child.find("grace") is None and not chord:
                    last = position
                    position += duration
                    longest = max(longest, position)
            elif child.tag == "backup":
                position -= Fraction(child.findtext("duration") or 0) / divisions
            elif child.tag == "forward":
                position += Fraction(child.findtext("duration") or 0) / divisions
                longest = max(longest, position)
        lengths[number] = longest
        start += longest
    return notes, lengths, keys, times, tempo


def _hand_abc(notes: list[list], bounds: list[tuple[Fraction, Fraction]], keys: dict[int, int], times: dict[int, tuple[int, int]], header: list[str],
              clef: str) -> tuple[str, int]:
    lines = header + [f"K:{KEYS[keys[1] + 7]} clef={clef}"]
    most = 0
    fifths = keys[1]
    meter = times[1]
    parts: list[str] = []
    for number, (begin, end) in enumerate(bounds, 1):
        prefix = ""
        if number > 1 and keys.get(number, fifths) != fifths:
            fifths = keys[number]
            prefix += f"[K:{KEYS[fifths + 7]}] "
        if number > 1 and times.get(number, meter) != meter:
            meter = times[number]
            prefix += f"[M:{meter[0]}/{meter[1]}] "
        inside = [n for n in notes if n[0] < end and n[1] > begin]
        points = sorted({begin, end} | {min(max(n[0], begin), end) for n in inside} | {min(max(n[1], begin), end) for n in inside})
        state: dict = {}
        key = _key_alters(fifths)
        tokens: list[str] = []
        for a, b in zip(points, points[1:]):
            units = int((b - a) / GRID)
            active = sorted((n for n in inside if n[0] <= a < n[1]), key=lambda n: n[2])
            if not active:
                if tokens and tokens[-1].startswith("z"):
                    tokens[-1] = f"z{int(tokens[-1][1:]) + units}"
                else:
                    tokens.append(f"z{units}")
                continue
            most = max(most, len(active))
            body = "".join(_abc_pitch(n[3], n[4], n[5], state, key) for n in active)
            tie = "-" if any(n[1] > b for n in active) else ""
            tokens.append(f"[{body}]{units}{tie}")
        parts.append(prefix + " ".join(tokens))
    rows = []
    for index in range(0, len(parts), 4):
        rows.append(" | ".join(parts[index:index + 4]) + (" |]" if index + 4 >= len(parts) else " |"))
    return "\n".join(lines + rows) + "\n", most


def create_piano_reduction(path: str, output: str, parts: list[int] | None = None, split: int = 60, title: str | None = None,
                           overwrite: bool = False) -> dict:
    if not 36 <= split <= 84:
        raise MuseScoreError("invalid_arguments", "split must be a MIDI pitch 36..84 (60 = middle C).")
    source = scores.resolve_score(path)
    with tempfile.TemporaryDirectory(prefix="ms-reduction-") as directory:
        exported = Path(directory) / "source.musicxml"
        scores.export_score(str(source), str(exported))
        root = ET.parse(exported).getroot()
        xml_parts = root.findall("part")
        if parts:
            bad = [p for p in parts if not 1 <= p <= len(xml_parts)]
            if bad:
                raise MuseScoreError("invalid_arguments", f"parts must be 1..{len(xml_parts)}; got {bad}.")
        chosen = [xml_parts[p - 1] for p in (parts or range(1, len(xml_parts) + 1))]
        notes: list[list] = []
        lengths: dict[int, Fraction] = {}
        keys: dict[int, int] = {}
        times: dict[int, tuple[int, int]] = {}
        tempo = None
        used = []
        for number, part in zip(parts or range(1, len(xml_parts) + 1), chosen):
            part_notes, part_lengths, part_keys, part_times, part_tempo = _read_part(part)
            if part_notes:
                used.append(number)
            notes.extend(part_notes)
            for m, length in part_lengths.items():
                lengths[m] = max(lengths.get(m, Fraction(0)), length)
            if not keys:
                keys, times = part_keys, part_times
            tempo = tempo or part_tempo
        if not notes:
            raise MuseScoreError("invalid_arguments", "The chosen parts have no pitched notes.")
        measures = sorted(lengths)
        if any(lengths[m] == 0 for m in measures):
            raise MuseScoreError("unsupported_format", "A measure without any content was found; cannot reduce this score.")
        keys.setdefault(1, 0)
        times.setdefault(1, (4, 4))
        # round to the sixteenth grid
        moved = 0
        for note in notes:
            start = round(note[0] / GRID) * GRID
            end = max(round(note[1] / GRID) * GRID, start + GRID)
            if (start, end) != (note[0], note[1]):
                moved += 1
            note[0], note[1] = start, end
        bounds, cursor = [], Fraction(0)
        for m in measures:
            length = round(lengths[m] / GRID) * GRID
            bounds.append((cursor, cursor + length))
            cursor += length
        work = root.find("work/work-title")
        name = title or (work.text if work is not None and work.text else None) or root.findtext("movement-title") or "Piano reduction"
        composer = next((c.text for c in root.findall("identification/creator") if c.get("type") == "composer" and c.text), None)
        header = ["X:1", f"T:{name}"] + ([f"C:{composer}"] if composer else []) + [f"M:{times[1][0]}/{times[1][1]}", "L:1/16"] + ([f"Q:1/4={round(tempo)}"] if tempo else [])
        right, most_right = _hand_abc([n for n in notes if n[2] >= split], bounds, keys, times, header, "treble")
        left, most_left = _hand_abc([n for n in notes if n[2] < split], bounds, keys, times, [h for h in header if not h.startswith(("T:", "C:", "Q:"))] + ["T:left"], "bass")
        xml_right, _ = abc.to_musicxml(right)
        xml_left, _ = abc.to_musicxml(left)
        merged = _merge(xml_right, xml_left)
        source_xml = Path(directory) / "reduction.musicxml"
        source_xml.write_text(merged, encoding="utf-8")
        written = scores.export_score(str(source_xml), output, overwrite=overwrite)
    return {"source": str(source), "output": written["files"], "parts_used": used, "measures": len(measures), "split_midi": split,
            "notes": len(notes), "notes_moved_by_rounding": moved, "max_notes_right_hand": most_right, "max_notes_left_hand": most_left,
            "note": "Rounded to sixteenths (tuplets are not kept); lyrics, dynamics and articulations are not carried over. Check hands with more than 4-5 notes."}


def _merge(right: str, left: str) -> str:
    """Join the two single-staff MusicXML documents into one piano part with two staves."""
    tree_right = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", right))
    tree_left = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", left))
    part_right, part_left = tree_right.find("part"), tree_left.find("part")
    for measure_right, measure_left in zip(part_right.findall("measure"), part_left.findall("measure")):
        total = sum(int(n.findtext("duration") or 0) for n in measure_right.findall("note") if n.find("chord") is None and n.find("grace") is None)
        backup = ET.SubElement(measure_right, "backup")
        ET.SubElement(backup, "duration").text = str(total)
        for note in measure_left.findall("note"):
            voice = note.find("voice")
            if voice is not None:
                voice.text = "5"
            staff = ET.Element("staff")
            staff.text = "2"
            notations = note.find("notations")
            if notations is not None:
                note.insert(list(note).index(notations), staff)
            else:
                note.append(staff)
            measure_right.append(note)
        attributes = measure_right.find("attributes")
        if attributes is not None and measure_right.get("number") == "1":
            clef = attributes.find("clef")
            staves = ET.Element("staves")
            staves.text = "2"
            attributes.insert(list(attributes).index(clef), staves)
            clef.set("number", "1")
            second = ET.Element("clef", {"number": "2"})
            ET.SubElement(second, "sign").text = "F"
            ET.SubElement(second, "line").text = "4"
            attributes.insert(list(attributes).index(clef) + 1, second)
    entry = tree_right.find("part-list/score-part")
    entry.find("part-name").text = "Piano"
    instrument = ET.SubElement(entry, "score-instrument", {"id": "P1-I1"})
    ET.SubElement(instrument, "instrument-name").text = "Piano"
    midi = ET.SubElement(entry, "midi-instrument", {"id": "P1-I1"})
    ET.SubElement(midi, "midi-channel").text = "1"
    ET.SubElement(midi, "midi-program").text = "1"
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(tree_right, encoding="unicode")
