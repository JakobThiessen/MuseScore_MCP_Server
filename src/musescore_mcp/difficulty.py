"""File backend: a rough difficulty estimate per part and for the whole score (read-only).

Per part the score file is measured: range in semitones and notes outside the amateur range of the instrument, smallest note value
and share of fast notes (16th or shorter), tuplets, leaps in voice 1 (largest and mean), chromatic notes (outside the key signature),
notes per measure, simultaneous notes and voices. For the whole score: key and time signature changes and the fastest tempo mark.

The factors are weighted into a value 0..1 and mapped to a level 1 (very easy) .. 5 (very hard). It is a **heuristic** for orientation
(which part needs more rehearsal, which piece suits a choir), not a verdict: musical difficulty also depends on style, harmony and
ensemble, which are not measured.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from fractions import Fraction

from . import ranges
from .errors import MuseScoreError
from .lyrics import _read_score
from .spanners import _DURATIONS, _text

LABELS = {1: "very easy", 2: "easy", 3: "medium", 4: "hard", 5: "very hard"}
WEIGHTS = {"range": 0.15, "fast_notes": 0.2, "tuplets": 0.05, "leaps": 0.2, "chromatic": 0.15, "density": 0.15, "tempo": 0.1}
FAST = Fraction(1, 16)


def _level(value: float) -> int:
    return 1 + min(4, int(value * 5))


def _clip(value: float) -> float:
    return max(0.0, min(1.0, value))


def _key_signatures(score: ET.Element) -> list[tuple[int, int]]:
    """(measure, fifths) of every key signature change in the first staff."""
    changes, current = [], None
    for number, measure in enumerate(score.findall("Staff")[0].findall("Measure"), 1):
        for sig in measure.iter("KeySig"):
            value = _text(sig, "concertKey") or _text(sig, "accidental")
            if value is not None and int(value) != current:
                changes.append((number, int(value)))
                current = int(value)
    return changes


def analyze_difficulty(path: str) -> dict:
    source, score = _read_score(path)
    table, _source = ranges.instrument_table()
    parts = ranges._parts(score)
    by_staff = {s: p for p in parts for s in p["staves"]}
    key_changes = _key_signatures(score)
    key_at = {}
    current = 0
    changes = dict(key_changes)
    measures_total = len(score.findall("Staff")[0].findall("Measure"))
    for number in range(1, measures_total + 1):
        current = changes.get(number, current)
        key_at[number] = current
    time_changes = 0
    previous = None
    for measure in score.findall("Staff")[0].findall("Measure"):
        for sig in measure.iter("TimeSig"):
            now = (_text(sig, "sigN"), _text(sig, "sigD"))
            if previous is not None and now != previous:
                time_changes += 1
            previous = now
    tempos: list[float] = []
    for element in score.iter("Tempo"):
        value = _text(element, "tempo")
        if value:
            tempos.append(float(value) * 60)
    stats = {p["number"]: {"notes": 0, "measures": set(), "pitches": [], "fast": 0, "smallest": Fraction(1), "tuplets": 0, "leaps": [],
                           "chromatic": 0, "simultaneous": 0, "voices": set(), "last": {}} for p in parts}
    for staff, measure, voice, _tick, duration, element in ranges.iter_events(score):
        part = by_staff.get(staff)
        if part is None or element.tag != "Chord":
            continue
        info = stats[part["number"]]
        notes = element.findall("Note")
        if not notes or duration == 0:
            continue
        kind = _text(element, "durationType")
        base = _DURATIONS.get(kind or "")
        info["notes"] += 1
        info["measures"].add(measure)
        info["voices"].add((staff, voice))
        info["simultaneous"] = max(info["simultaneous"], len(notes))
        if base is not None:
            info["smallest"] = min(info["smallest"], base)
            if base <= FAST:
                info["fast"] += 1
            dots = int(_text(element, "dots", "0") or 0)
            if duration != base * (2 - Fraction(1, 2 ** dots)):
                info["tuplets"] += 1
        if part["drumset"]:
            continue
        pitches = [int(_text(n, "pitch") or 0) for n in notes]
        info["pitches"].extend(pitches)
        fifths = key_at.get(measure, 0)
        for note in notes:
            tpc = _text(note, "tpc")
            if tpc is not None and not fifths + 13 <= int(tpc) <= fifths + 19:             # diatonic tonal pitch classes of the key: F..B shifted by the fifths
                info["chromatic"] += 1
        if voice == 1:
            top = max(pitches)
            before = info["last"].get(staff)
            if before is not None:
                info["leaps"].append(abs(top - before))
            info["last"][staff] = top
    fastest = max(tempos) if tempos else None
    tempo_factor = _clip(((fastest or 100) - 80) / 100)
    results = []
    for part in parts:
        info = stats[part["number"]]
        if not info["notes"]:
            continue
        known = table.get(part["instrument_id"] or "", {})
        pitched = bool(info["pitches"])
        low, high = (min(info["pitches"]), max(info["pitches"])) if pitched else (None, None)
        span = (high - low) if pitched else 0
        notes_per_measure = info["notes"] / max(1, len(info["measures"]))
        leaps = info["leaps"]
        factors = {
            "range": _clip((span - 12) / 24) if pitched else 0.0,
            "fast_notes": _clip(info["fast"] / info["notes"] * 2.5),
            "tuplets": _clip(info["tuplets"] / info["notes"] * 5),
            "leaps": _clip(((max(leaps) - 5) / 14) * 0.5 + ((sum(leaps) / len(leaps)) / 6) * 0.5) if leaps else 0.0,
            "chromatic": _clip(info["chromatic"] / info["notes"] * 4) if pitched else 0.0,
            "density": _clip(notes_per_measure / 12 + (info["simultaneous"] - 1) * 0.05),
            "tempo": tempo_factor,
        }
        value = sum(WEIGHTS[k] * v for k, v in factors.items())
        entry = {"part": part["number"], "name": part["name"], "instrument": known.get("name") or part["instrument_id"], "notes": info["notes"],
                 "measures_with_notes": len(info["measures"]), "notes_per_measure": round(notes_per_measure, 1),
                 "smallest_value": f"1/{int(1 / info['smallest'])}" if info["smallest"] < 1 else "1", "fast_notes": info["fast"], "tuplet_notes": info["tuplets"],
                 "max_simultaneous_notes": info["simultaneous"], "level": _level(value), "label": LABELS[_level(value)], "score": round(value, 2),
                 "factors": {k: round(v, 2) for k, v in factors.items()}}
        if pitched:
            entry.update({"lowest": ranges.pitch_name(low), "highest": ranges.pitch_name(high), "range_semitones": span, "chromatic_notes": info["chromatic"],
                          "largest_leap": max(leaps) if leaps else 0, "mean_leap": round(sum(leaps) / len(leaps), 1) if leaps else 0})
            amateur = part["own"].get("amateur") or known.get("amateur")
            if amateur:
                outside = sum(1 for p in info["pitches"] if not amateur[0] <= p <= amateur[1])
                entry["notes_outside_amateur_range"] = outside
        else:
            entry["note"] = "drum set: only rhythm and density are measured"
        results.append(entry)
    if not results:
        raise MuseScoreError("invalid_arguments", "The score has no notes to analyse.")
    hardest = max(results, key=lambda r: r["score"])
    overall = round(sum(r["score"] for r in results) / len(results) * 0.5 + hardest["score"] * 0.5, 2)
    return {"source": str(source), "parts": results,
            "score": {"measures": measures_total, "key_signature_changes": max(0, len(key_changes) - 1), "time_signature_changes": time_changes,
                      "fastest_tempo_bpm": round(fastest) if fastest else None, "hardest_part": {"part": hardest["part"], "name": hardest["name"]},
                      "level": _level(overall), "label": LABELS[_level(overall)], "value": overall},
            "note": "Heuristic: level 1 (very easy) to 5 (very hard) from range, fast notes, tuplets, leaps, chromatic notes, density and tempo. Harmony, style and ensemble are not measured."}
