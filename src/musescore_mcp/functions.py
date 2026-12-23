"""File backend: key detection, roman numerals, harmonic functions and cadences of a score.

Reads the score through a MusicXML export (the source is never modified). The key comes from a duration-weighted pitch-class
profile (Krumhansl-Schmuckler) with a small bonus for the key signature, or from ``key``. Chords are the template matches of
``analyze_harmony`` on a beat grid, so passing notes are not filtered: a heuristic for orientation, not a full harmonic analysis.
"""
from __future__ import annotations

import math
import re
import tempfile
from fractions import Fraction
from pathlib import Path

from . import scores
from .analysis import FLAT_NAMES, SHARP_NAMES, STEPS, chords_on_grid, respell
from .errors import MuseScoreError
from .voiceleading import read_lines

MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
DEGREES = {"major": ["I", "bII", "II", "bIII", "III", "IV", "#IV", "V", "bVI", "VI", "bVII", "VII"],
           "minor": ["I", "bII", "II", "III", "#III", "IV", "#IV", "V", "VI", "#VI", "VII", "VII"]}
FUNCTION = {"major": {0: "T", 4: "T", 9: "T", 5: "S", 2: "S", 7: "D", 11: "D"},
            "minor": {0: "T", 3: "T", 8: "T", 5: "S", 2: "S", 7: "D", 11: "D"}}
# chord suffix -> (roman suffix, lower case?, seventh chord?)
QUALITY = {"": ("", False, False), "m": ("", True, False), "7": ("7", False, True), "maj7": ("maj7", False, True), "m7": ("7", True, True),
           "dim": ("\u00b0", True, False), "dim7": ("\u00b07", True, True), "m7b5": ("\u00f87", True, True), "aug": ("+", False, False),
           "sus4": ("sus4", False, False), "sus2": ("sus2", False, False), "6": ("6", False, False), "m6": ("6", True, False),
           "5": ("5", False, False), "add9": ("add9", False, False), "9": ("9", False, False)}


def _parse_key(text: str) -> tuple[int, str]:
    match = re.match(r"^\s*([A-Ga-g])([#b]?)\s*(m|min|minor|moll|maj|major|dur)?\s*$", text)
    if not match:
        raise MuseScoreError("invalid_arguments", f"Cannot read key {text!r}; use e.g. C, Am, F#m, Bb, 'd minor'.")
    letter, accidental, mode = match.groups()
    pc = (STEPS[letter.upper()] + {"#": 1, "b": -1, "": 0}[accidental]) % 12
    minor = (mode or "").lower() in ("m", "min", "minor", "moll") or (not mode and letter.islower())
    return pc, "minor" if minor else "major"


def _detect_key(weights: list[float], fifths: int | None) -> tuple[int, str, float]:
    best = None
    for mode, profile in (("major", MAJOR), ("minor", MINOR)):
        mean_p = sum(profile) / 12
        for tonic in range(12):
            rotated = [profile[(pc - tonic) % 12] for pc in range(12)]
            mean_w = sum(weights) / 12
            num = sum((w - mean_w) * (r - mean_p) for w, r in zip(weights, rotated))
            den = math.sqrt(sum((w - mean_w) ** 2 for w in weights) * sum((r - mean_p) ** 2 for r in rotated))
            corr = num / den if den else 0.0
            if fifths is not None:
                if _key_fifths(tonic, mode) == fifths:
                    corr += 0.05
            if best is None or corr > best[2]:
                best = (tonic, mode, corr)
    return best


def _key_fifths(tonic: int, mode: str) -> int:
    major_pc = tonic if mode == "major" else (tonic + 3) % 12
    return ((major_pc * 7 + 6) % 12) - 6


def _parse_chord(name: str) -> tuple[int, str, int]:
    head, _, bass = name.partition("/")
    match = re.match(r"^([A-G][#b]?)(.*)$", head)
    root = (STEPS[match.group(1)[0]] + {"#": 1, "b": -1}.get(match.group(1)[1:], 0)) % 12
    bass_pc = root
    if bass:
        bass_pc = (STEPS[bass[0]] + {"#": 1, "b": -1}.get(bass[1:], 0)) % 12
    return root, match.group(2), bass_pc


def roman_numeral(chord: str, tonic: int, mode: str) -> tuple[str, str | None]:
    """Roman numeral (with inversion figures) and function T/S/D of a chord name in a key."""
    root, suffix, bass = _parse_chord(chord)
    offset = (root - tonic) % 12
    base = DEGREES[mode][offset]
    function = FUNCTION[mode].get(offset)
    ending, lower, seventh = QUALITY.get(suffix, (suffix, False, False))
    if lower:
        base = re.sub(r"[A-Z]+$", lambda m: m.group(0).lower(), base)
    inversion = (bass - root) % 12
    figure = ""
    if inversion:
        third, fifth, sev = {3, 4}, {6, 7, 8}, {9, 10, 11}
        if seventh:
            figure = "65" if inversion in third else "43" if inversion in fifth else "42" if inversion in sev else ""
            ending = ending.replace("7", "") if figure else ending
        else:
            figure = "6" if inversion in third else "64" if inversion in fifth else ""
    return base + ending + figure, function


def analyze_functions(path: str, key: str | None = None, measure_from: int = 1, measure_to: int | None = None, step: float = 1.0) -> dict:
    """Key, chords as roman numerals with function (T/S/D) per ``step`` quarter notes, and cadences."""
    if not 0.5 <= step <= 8:
        raise MuseScoreError("invalid_arguments", "step must be 0.5..8 quarter notes.")
    source = scores.resolve_score(path)
    with tempfile.TemporaryDirectory(prefix="ms-functions-") as tmp:
        xml_path = Path(tmp) / "functions.musicxml"
        scores.export_score(str(source), str(xml_path))
        data = read_lines(xml_path)
    if not data["notes"]:
        raise MuseScoreError("invalid_arguments", "The score has no pitched notes.")
    last = max(data["lengths"])
    measure_to = min(measure_to or last, last)
    if measure_from < 1 or measure_from > measure_to:
        raise MuseScoreError("invalid_arguments", f"measure_from must be 1..{measure_to}.")
    weights = [0.0] * 12
    for _m, _onset, duration, midi in data["notes"]:
        weights[midi % 12] += float(duration)
    given = key is not None
    if given:
        tonic, mode = _parse_key(key)
        corr = None
    else:
        tonic, mode, corr = _detect_key(weights, data["fifths"])
    fifths = _key_fifths(tonic, mode)
    names = SHARP_NAMES if fifths > 0 else FLAT_NAMES
    tonic_name = names[tonic] + ("m" if mode == "minor" else "")
    lengths = {m: v for m, v in data["lengths"].items() if measure_from <= m <= measure_to}
    notes = [n for n in data["notes"] if measure_from <= n[0] <= measure_to]
    grid = chords_on_grid(notes, lengths, Fraction(step).limit_denominator(16))
    chords, symbols = [], []
    for entry in grid:
        name = respell(entry["chord"], fifths)
        roman, function = roman_numeral(name, tonic, mode)
        chords.append({"measure": entry["measure"], "beat": float(entry["beat"]), "chord": name, "roman": roman, "function": function})
        symbols.append(roman)
    cadences = []
    for before, after in zip(chords, chords[1:]):
        if after["beat"] != 0:
            continue
        a, b = _parse_chord(before["chord"]), _parse_chord(after["chord"])
        o1, o2 = (a[0] - tonic) % 12, (b[0] - tonic) % 12
        kind = None
        if o1 == 7 and o2 == 0:
            kind = "authentic"
        elif o1 == 11 and o2 == 0:
            kind = "authentic (leading-tone chord)"
        elif o1 == 5 and o2 == 0:
            kind = "plagal"
        elif o1 == 7 and o2 == (9 if mode == "major" else 8):
            kind = "deceptive"
        if kind:
            cadences.append({"measure": after["measure"], "type": kind, "chords": f"{before['roman']} - {after['roman']}"})
    if chords and (chords[-1]["function"] == "D") and (_parse_chord(chords[-1]["chord"])[0] - tonic) % 12 == 7:
        cadences.append({"measure": chords[-1]["measure"], "type": "half (ends on the dominant)", "chords": chords[-1]["roman"]})
    progression = []
    for symbol in symbols:
        if not progression or progression[-1] != symbol:
            progression.append(symbol)
    return {"source": str(source), "key": {"tonic": tonic_name, "mode": mode, "signature_fifths": fifths, "given": given,
                                           "correlation": None if corr is None else round(corr, 3),
                                           "score_key_signature": data["fifths"]},
            "chords": chords[:500], "truncated": len(chords) > 500, "progression": " - ".join(progression),
            "cadences": cadences,
            "note": "Heuristic: chords are template matches on a beat grid (passing notes are not filtered); the key comes from a pitch-class profile unless given. "
                    "Function T/S/D only for diatonic roots; modulations are not tracked (one key for the whole range)."}
