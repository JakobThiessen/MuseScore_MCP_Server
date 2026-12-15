"""File backend: instrument list of the installed MuseScore and a simple chord analysis of a score.

``analyze_harmony`` reads the score through a MusicXML export (the source is never modified) and names the chord sounding on
every beat from the pitches of all pitched parts. It is a template match on pitch classes (triads, sevenths, sus, power
chords), not a full harmonic analysis: no key/function analysis, passing notes are not filtered.
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from . import musescore, scores
from .errors import MuseScoreError

NOTE_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
# name suffix -> pitch-class set relative to the root; the order is the preference when several match
TEMPLATES = [("", {0, 4, 7}), ("m", {0, 3, 7}), ("7", {0, 4, 7, 10}), ("maj7", {0, 4, 7, 11}), ("m7", {0, 3, 7, 10}),
             ("dim", {0, 3, 6}), ("dim7", {0, 3, 6, 9}), ("m7b5", {0, 3, 6, 10}), ("aug", {0, 4, 8}), ("sus4", {0, 5, 7}),
             ("sus2", {0, 2, 7}), ("6", {0, 4, 7, 9}), ("m6", {0, 3, 7, 9}), ("5", {0, 7}), ("add9", {0, 2, 4, 7}),
             ("9", {0, 2, 4, 7, 10})]


def _instrument_files() -> list[Path]:
    exe = musescore.find_musescore()
    roots: list[Path] = []
    if exe is not None:
        base = exe.resolve().parent
        roots += [base.parent / "instruments", base.parent / "Resources" / "instruments", base.parent / "share" / "mscore-4.7" / "instruments",
                  base.parent / "share" / "musescore-4" / "instruments", base / "instruments"]
        roots += list(base.parent.glob("share/*/instruments"))
        # other layouts (macOS bundle, portable installs): look a few levels around the executable
        for top in (base, base.parent):
            for folder, dirs, files in os.walk(top):
                if folder[len(str(top)):].count(os.sep) >= 5:
                    dirs[:] = []
                if "instruments.xml" in files:
                    roots.append(Path(folder))
    env = os.environ.get("MUSESCORE_INSTRUMENTS")
    if env:
        roots.insert(0, Path(env))
    return [r / "instruments.xml" for r in roots if (r / "instruments.xml").is_file()]


def list_instruments(query: str | None = None, limit: int = 200) -> dict:
    """Instrument ids of the installed MuseScore (usable in ``live_add_instrument``), optionally filtered by text."""
    files = _instrument_files()
    needle = (query or "").strip().lower()
    entries: list[dict] = []
    if files:
        source = str(files[0])
        for group in ET.parse(files[0]).getroot().iter("InstrumentGroup"):
            for inst in group.findall("Instrument"):
                entries.append({"id": inst.get("id"), "name": inst.findtext("longName") or inst.findtext("trackName") or "", "group": group.get("id"),
                                "staves": int(inst.findtext("staves") or 1), "musicxml_id": inst.findtext("musicXMLid") or ""})
    else:
        # the Linux AppImage and some builds embed instruments.xml in the program: fall back to the list shipped with this server
        import json
        data = json.loads((Path(__file__).parent / "instruments_4_7.json").read_text(encoding="utf-8"))
        entries = data["instruments"]
        source = f"bundled list of MuseScore {data['musescore_version']} (instruments.xml of the installation not found)"
    items = [e for e in entries if not needle or needle in " ".join(str(v) for v in e.values()).lower()]
    return {"count": len(items), "instruments": items[:limit], "truncated": len(items) > limit, "source": source}


def _midi(pitch: ET.Element) -> int:
    return (int(pitch.findtext("octave")) + 1) * 12 + STEPS[pitch.findtext("step")] + int(float(pitch.findtext("alter") or 0))


def _chord_name(pitches: list[int]) -> str | None:
    classes = {p % 12 for p in pitches}
    if len(classes) < 2:
        return None
    bass = min(pitches) % 12
    best = None
    for root in range(12):
        shape = {(c - root) % 12 for c in classes}
        for index, (suffix, template) in enumerate(TEMPLATES):
            if shape == template:
                score = (index, 0 if root == bass else 1)
                if best is None or score < best[0]:
                    best = (score, root, suffix)
    if best is None:
        return None
    _, root, suffix = best
    name = NOTE_NAMES[root] + suffix
    return name if root == bass else f"{name}/{NOTE_NAMES[bass]}"


def _read_notes(xml_path: Path) -> tuple[list[tuple[int, Fraction, Fraction, int]], dict[int, Fraction]]:
    """(measure, onset in quarters from the measure start, duration, midi) of all pitched notes and the measure lengths."""
    root = ET.parse(xml_path).getroot()
    notes: list[tuple[int, Fraction, Fraction, int]] = []
    lengths: dict[int, Fraction] = {}
    for part in root.findall("part"):
        divisions = Fraction(1)
        beats, beat_type = 4, 4
        for number, measure in enumerate(part.findall("measure"), 1):
            position = Fraction(0)
            last_onset = Fraction(0)
            longest = Fraction(0)
            for child in measure:
                if child.tag == "attributes":
                    if child.findtext("divisions"):
                        divisions = Fraction(child.findtext("divisions"))
                    if child.find("time") is not None:
                        beats = int(child.findtext("time/beats") or 4)
                        beat_type = int(child.findtext("time/beat-type") or 4)
                elif child.tag == "note":
                    duration = Fraction(child.findtext("duration") or 0) / divisions
                    is_chord = child.find("chord") is not None
                    onset = last_onset if is_chord else position
                    if child.find("grace") is None and child.find("rest") is None and child.find("pitch") is not None:
                        notes.append((number, onset, duration, _midi(child.find("pitch"))))
                    if not is_chord and child.find("grace") is None:
                        last_onset = position
                        position += duration
                        longest = max(longest, position)
                elif child.tag == "backup":
                    position -= Fraction(child.findtext("duration") or 0) / divisions
                elif child.tag == "forward":
                    position += Fraction(child.findtext("duration") or 0) / divisions
                    longest = max(longest, position)
            lengths[number] = max(lengths.get(number, Fraction(0)), Fraction(beats * 4, beat_type), longest if beats == 0 else 0)
    return notes, lengths


def analyze_harmony(path: str, measure_from: int = 1, measure_to: int | None = None, step: float = 1.0) -> dict:
    """Chord names per ``step`` quarter notes from the pitches of all pitched parts; neighbouring equal chords are merged."""
    if not 0.5 <= step <= 8:
        raise MuseScoreError("invalid_arguments", "step must be 0.5..8 quarter notes.")
    source = scores.resolve_score(path)
    with tempfile.TemporaryDirectory(prefix="ms-harmony-") as tmp:
        xml_path = Path(tmp) / "analysis.musicxml"
        scores.export_score(str(source), str(xml_path))
        notes, lengths = _read_notes(xml_path)
    if not lengths:
        raise MuseScoreError("unsupported_format", "No measures found in the score.")
    last = max(lengths)
    measure_to = min(measure_to or last, last)
    if measure_from < 1 or measure_from > measure_to:
        raise MuseScoreError("invalid_arguments", f"measure_from must be 1..{measure_to}.")
    stepf = Fraction(step).limit_denominator(16)
    by_measure: dict[int, list] = {}
    for n in notes:
        by_measure.setdefault(n[0], []).append(n)
    chords: list[dict] = []
    for measure in range(measure_from, measure_to + 1):
        beat = Fraction(0)
        while beat < lengths[measure]:
            sounding = [p for (_, onset, duration, p) in by_measure.get(measure, []) if onset <= beat < onset + duration]
            name = _chord_name(sounding)
            if chords and chords[-1]["chord"] == name:
                chords[-1]["until"] = f"{measure}:{float(beat + stepf):g}"
            else:
                chords.append({"measure": measure, "beat": float(beat), "chord": name, "until": f"{measure}:{float(beat + stepf):g}"})
            beat += stepf
    return {"source": str(source), "measure_from": measure_from, "measure_to": measure_to, "step": step, "chords": chords,
            "note": "Template match on pitch classes; chord None = fewer than two different pitch classes or no known chord."}


SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]


def respell(name: str | None, fifths: int) -> str | None:
    """Spell root and bass of a chord name for a key: sharps in sharp keys, flats in flat keys, else C# Eb F# Ab Bb."""
    if not name:
        return name
    table = SHARP_NAMES if fifths > 0 else FLAT_NAMES if fifths < 0 else NOTE_NAMES

    def fix(text: str) -> str:
        match = re.match(r"^([A-G][#b]?)(.*)$", text)
        if not match:
            return text
        root = match.group(1)
        index = (STEPS[root[0]] + {"#": 1, "b": -1}.get(root[1:], 0)) % 12
        return table[index] + match.group(2)

    head, _, bass = name.partition("/")
    return fix(head) + ("/" + fix(bass) if bass else "")


def chords_on_grid(notes: list, lengths: dict, step: Fraction, per_measure: bool = False) -> list[dict]:
    """Chord names at every ``step`` quarter notes (or one per measure: the first recognisable chord), consecutive repeats dropped."""
    by_measure: dict[int, list] = {}
    for n in notes:
        by_measure.setdefault(n[0], []).append(n)
    result: list[dict] = []
    for measure in sorted(lengths):
        beat = Fraction(0)
        while beat < lengths[measure]:
            sounding = [p for (_, onset, duration, p) in by_measure.get(measure, []) if onset <= beat < onset + duration]
            name = _chord_name(sounding)
            if name and (not result or result[-1]["chord"] != name):
                result.append({"measure": measure, "beat": beat, "chord": name})
                if per_measure:
                    break
            elif name and per_measure:
                break
            beat += Fraction(1) if per_measure else step
    return result
