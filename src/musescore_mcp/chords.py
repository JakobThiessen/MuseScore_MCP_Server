"""File backend: convert the chord symbols of a score (notes stay unchanged).

Modes:

- ``transpose``: every chord symbol moves by ``semitones`` (roots and bass notes, spelled for the resulting key).
- ``capo``: chord shapes for a guitar with a capo on ``capo`` frets (= transpose down by that many semitones).
- ``nashville``: Nashville numbers relative to the key (``1``, ``4/6``, ``6m``, ``57``); MuseScore shows them above the staff.
- ``roman``: roman numerals (``I``, ``vi``, ``V7``, ``vii°``, ``iiø7``); MuseScore shows them below the staff like an analysis.

The key is the key signature in force at each chord (as major) unless ``key`` is given (``"G"``, ``"Em"``, ``"Bb"``, ``"F#m"``).
MuseScore stores chord symbols as ``<Harmony>`` with ``harmonyInfo/root`` and ``bass`` as tonal pitch classes; roman numerals
and Nashville numbers as ``harmonyType`` 1/2 with the text in ``harmonyInfo/name`` (probed with MuseScore 4.7.8). The source is
never modified; a new file is written and re-opened by MuseScore as a check.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from .errors import MuseScoreError
from .scoreedit import _finish, _prepare
from .spanners import _text

MODES = ("transpose", "capo", "nashville", "roman")
LINE_OF_FIFTHS = {"F": 13, "C": 14, "G": 15, "D": 16, "A": 17, "E": 18, "B": 19}
STEP_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
NEUTRAL = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
# interval above the tonic -> scale degree label (major key / natural minor key)
DEGREES_MAJOR = ["1", "b2", "2", "b3", "3", "4", "#4", "5", "b6", "6", "b7", "7"]
DEGREES_MINOR = ["1", "b2", "2", "3", "#3", "4", "#4", "5", "6", "#6", "7", "#7"]
ROMAN = {"1": "I", "2": "II", "3": "III", "4": "IV", "5": "V", "6": "VI", "7": "VII"}
TONIC_FIFTHS = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7, "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5,
                "Gb": -6, "Cb": -7}


def tpc_pc(tpc: int) -> int:
    step = "FCGDAEB"[(tpc + 1) % 7]
    return (STEP_PC[step] + (tpc + 1) // 7 - 2) % 12


def tpc_name(tpc: int) -> str:
    step = "FCGDAEB"[(tpc + 1) % 7]
    return step + {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}[(tpc + 1) // 7 - 2]


def name_tpc(name: str) -> int:
    return LINE_OF_FIFTHS[name[0]] + 7 * {"": 0, "#": 1, "b": -1, "##": 2, "bb": -2}[name[1:]]


def _spell(pc: int, fifths: int) -> int:
    table = SHARP if fifths > 0 else FLAT if fifths < 0 else NEUTRAL
    return name_tpc(table[pc % 12])


def _parse_key(key: str) -> tuple[int, bool]:
    """'G' / 'Em' / 'Bb' / 'F#m' -> (tonic pitch class, minor)."""
    match = re.match(r"^([A-G])([#b]?)(m|min|minor)?$", key.strip())
    if not match:
        raise MuseScoreError("invalid_arguments", f"key must look like 'G', 'Em', 'Bb' or 'F#m', not {key!r}.")
    return (STEP_PC[match.group(1)] + {"#": 1, "b": -1, "": 0}[match.group(2)]) % 12, bool(match.group(3))


def _quality(suffix: str) -> tuple[str, bool]:
    """Chord suffix -> (suffix without the minor mark, is minor/diminished: lower-case roman numeral)."""
    lowered = suffix.lower()
    for prefix, mark in (("m7b5", "ø7"), ("min7b5", "ø7"), ("ø7", "ø7"), ("ø", "ø"), ("dim7", "°7"), ("dim", "°"), ("°7", "°7"), ("°", "°")):
        if lowered.startswith(prefix):
            return mark + suffix[len(prefix):], True
    if suffix.startswith(("maj", "Maj", "M7", "M9", "^")):
        return suffix, False
    for prefix in ("min", "mi", "m", "-"):
        if suffix.startswith(prefix):
            return suffix[len(prefix):], True
    if lowered.startswith("aug"):
        return "+" + suffix[3:], False
    return suffix, False


def _degree(pc: int, tonic: int, minor: bool) -> str:
    return (DEGREES_MINOR if minor else DEGREES_MAJOR)[(pc - tonic) % 12]


def _key_by_measure(score: ET.Element) -> dict[int, int]:
    """Measure (1-based) -> key signature in fifths, from the first staff (concert key)."""
    keys, current = {}, 0
    staff = score.findall("Staff")[0]
    for index, measure in enumerate(staff.findall("Measure"), 1):
        for sig in measure.iter("KeySig"):
            value = _text(sig, "concertKey") or _text(sig, "accidental")
            if value is not None:
                current = int(value)
        keys[index] = current
    return keys


def convert_chord_symbols(path: str, output: str, mode: str, semitones: int | None = None, capo: int | None = None, key: str | None = None,
                          overwrite: bool = False) -> dict:
    if mode not in MODES:
        raise MuseScoreError("invalid_arguments", f"mode must be one of {', '.join(MODES)}.")
    if mode == "transpose" and (semitones is None or not -11 <= semitones <= 11 or semitones == 0):
        raise MuseScoreError("invalid_arguments", "transpose needs semitones -11..11 (not 0).")
    if mode == "capo" and (capo is None or not 1 <= capo <= 11):
        raise MuseScoreError("invalid_arguments", "capo needs the fret 1..11.")
    if mode in ("transpose", "capo") and key is not None:
        raise MuseScoreError("invalid_arguments", "key applies to nashville and roman only.")
    fixed = _parse_key(key) if key else None
    shift = semitones if mode == "transpose" else -capo if mode == "capo" else 0
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    keys = _key_by_measure(score)
    converted, skipped = [], []
    for staff_number, staff in enumerate(score.findall("Staff"), 1):
        for measure_number, measure in enumerate(staff.findall("Measure"), 1):
            for harmony in measure.iter("Harmony"):
                info = harmony.find("harmonyInfo")
                if (_text(harmony, "harmonyType") or "0") != "0" or info is None or _text(info, "root") is None:
                    skipped.append({"staff": staff_number, "measure": measure_number, "reason": "not a standard chord symbol with a root"})
                    continue
                root, bass = int(_text(info, "root")), _text(info, "bass")
                suffix = _text(info, "name") or ""
                before = tpc_name(root) + suffix + (f"/{tpc_name(int(bass))}" if bass else "")
                fifths = keys.get(measure_number, 0)
                if mode in ("transpose", "capo"):
                    new_fifths = (fifths + 7 * shift + 6) % 12 - 6
                    for tag, value in (("root", root), ("bass", int(bass) if bass else None)):
                        if value is not None:
                            info.find(tag).text = str(_spell(tpc_pc(value) + shift, new_fifths))
                    after = tpc_name(int(_text(info, "root"))) + suffix + (f"/{tpc_name(int(_text(info, 'bass')))}" if bass else "")
                else:
                    tonic, minor = fixed if fixed else ((TONIC_FIFTHS_PC[fifths]), False)
                    degree = _degree(tpc_pc(root), tonic, minor)
                    rest, lower = _quality(suffix)
                    if mode == "nashville":
                        mark = "m" if lower and not rest.startswith(("ø", "°")) else ""
                        after = degree + mark + rest + (f"/{_degree(tpc_pc(int(bass)), tonic, minor)}" if bass else "")
                    else:
                        accidental, number = degree[:-1], degree[-1]
                        numeral = ROMAN[number].lower() if lower else ROMAN[number]
                        after = accidental + numeral + rest
                    for child in list(info):
                        info.remove(child)
                    ET.SubElement(info, "name").text = after
                    for old in harmony.findall("harmonyType"):
                        harmony.remove(old)
                    element = ET.Element("harmonyType")
                    element.text = "1" if mode == "roman" else "2"
                    harmony.insert(0, element)
                converted.append({"staff": staff_number, "measure": measure_number, "from": before, "to": after})
    if not converted:
        raise MuseScoreError("invalid_arguments", "The score has no chord symbols to convert.")
    result = _finish(source, target, tree, inner, mode=mode, converted=len(converted))
    result["chords"] = converted[:500]
    result["skipped"] = skipped[:100]
    if mode in ("nashville", "roman"):
        result["key"] = key or "key signature of each measure (major)"
    return result


# key signature in fifths -> tonic pitch class of the major key
TONIC_FIFTHS_PC = {f: (7 * f) % 12 for f in range(-7, 8)}


def _harmony_text(harmony: ET.Element) -> str | None:
    info = harmony.find("harmonyInfo")
    if info is not None and _text(info, "root") is not None and (_text(harmony, "harmonyType") or "0") == "0":
        bass = _text(info, "bass")
        return tpc_name(int(_text(info, "root"))) + (_text(info, "name") or "") + (f"/{tpc_name(int(bass))}" if bass else "")
    if info is not None and _text(info, "name"):
        return _text(info, "name")
    return _text(harmony, "text")


def read_chord_symbols(score: ET.Element) -> list[dict]:
    """Chord symbols in score order (first staff that has any): measure (1-based), beat in quarters from the measure start, name, staff."""
    from fractions import Fraction
    from .spanners import _Staff, _content_duration
    found: list[dict] = []
    for staff_number, staff_element in enumerate(score.findall("Staff"), 1):
        staff = _Staff(staff_element)
        for index, measure in enumerate(staff.measures):
            for voice in measure.findall("voice"):
                tick, scales = Fraction(0), [Fraction(1)]
                for child in voice:
                    if child.tag == "location":
                        moved = _text(child, "fractions")
                        if moved:
                            tick += Fraction(moved)
                    elif child.tag == "Tuplet":
                        scales.append(scales[-1] * Fraction(int(_text(child, "normalNotes") or 1), int(_text(child, "actualNotes") or 1)))
                    elif child.tag == "endTuplet":
                        if len(scales) > 1:
                            scales.pop()
                    elif child.tag == "Harmony":
                        name = _harmony_text(child)
                        if name:
                            found.append({"staff": staff_number, "measure": index + 1, "beat": float(tick * 4), "chord": name})
                    elif child.tag in ("Chord", "Rest") and not any(c.tag.startswith(("grace", "acciaccatura", "appoggiatura")) for c in child):
                        tick += _content_duration(child, scales[-1], staff.lengths[index])
    return found


def list_chords(path: str, staff: int | None = None, timeline: bool = True) -> dict:
    """Chord symbols of a score: how often each occurs and (timeline) the chords of every measure."""
    from .lyrics import _read_score
    source, score = _read_score(path)
    symbols = read_chord_symbols(score)
    if staff is not None:
        symbols = [s for s in symbols if s["staff"] == staff]
    if not symbols:
        raise MuseScoreError("invalid_arguments", "The score has no chord symbols" + (f" on staff {staff}." if staff else "."))
    counts: dict[str, int] = {}
    for s in symbols:
        counts[s["chord"]] = counts.get(s["chord"], 0) + 1
    result: dict = {"source": str(source), "total": len(symbols), "distinct": len(counts),
                    "chords": [{"chord": name, "count": count} for name, count in sorted(counts.items(), key=lambda i: (-i[1], i[0]))]}
    if timeline:
        by_measure: dict[int, list[str]] = {}
        for s in symbols:
            by_measure.setdefault(s["measure"], []).append(s["chord"] if s["beat"] == 0 else f"{s['chord']}@{s['beat']:g}")
        result["measures"] = [{"measure": m, "chords": " ".join(c)} for m, c in sorted(by_measure.items())]
    return result
