"""File backend: compare two scores and list what changed (read-only).

Parts and staves are matched by position, measures by number. Per staff and measure the content is reduced to text lines per
category and the two sides are compared as multisets:

- ``notes``: chords and rests as ``v<voice>@<beat> <pitches> <duration>`` (pitch names spelled with the score's own accidentals);
- ``lyrics``: syllables per verse; ``chords``: chord symbols; ``dynamics``; ``tempo``; ``articulations``;
- ``text``: staff text, system text, rehearsal marks; ``signatures``: key and time signatures.

Differences in the structure (part names, number of parts/staves/measures) and in the metadata (title, composer, ...) are reported separately.
Measures are 1-based, beats in quarter notes from the start of the measure. Spanners (slurs, hairpins), layout and playback settings are not compared.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import Counter
from fractions import Fraction

from . import ranges
from .errors import MuseScoreError
from .lyrics import _read_score
from .spanners import _Staff, _content_duration, _text

CATEGORIES = ("notes", "lyrics", "chords", "dynamics", "tempo", "articulations", "text", "signatures")
GRACE = ("acciaccatura", "appoggiatura", "grace")
META = ("workTitle", "workNumber", "movementTitle", "movementNumber", "composer", "arranger", "lyricist", "poet", "translator", "subtitle", "copyright")


def _beat(tick: Fraction) -> str:
    return f"{float(tick * 4):g}"


def _chord_text(chord: ET.Element) -> str:
    pitches = []
    for note in chord.findall("Note"):
        pitch = int(_text(note, "pitch") or 0)
        pitches.append((pitch, ranges.pitch_name(pitch, int(_text(note, "tpc")) if _text(note, "tpc") is not None else None)))
    return ",".join(name for _, name in sorted(pitches))


def _staff_content(staff: _Staff) -> dict[int, dict[str, list[str]]]:
    from .chords import _harmony_text
    result: dict[int, dict[str, list[str]]] = {}
    for index, measure in enumerate(staff.measures):
        content = {c: [] for c in CATEGORIES}
        for voice_number, voice in enumerate(measure.findall("voice"), 1):
            tick, scales = Fraction(0), [Fraction(1)]
            for child in voice:
                where = f"v{voice_number}@{_beat(tick)}"
                tag = child.tag
                if tag == "location":
                    if _text(child, "fractions"):
                        tick += Fraction(_text(child, "fractions"))
                elif tag == "Tuplet":
                    scales.append(scales[-1] * Fraction(int(_text(child, "normalNotes") or 1), int(_text(child, "actualNotes") or 1)))
                elif tag == "endTuplet":
                    if len(scales) > 1:
                        scales.pop()
                elif tag in ("Chord", "Rest"):
                    grace = any(c.tag.startswith(GRACE) for c in child)
                    duration = Fraction(0) if grace else _content_duration(child, scales[-1], staff.lengths[index])
                    kind = _text(child, "durationType") or "?"
                    dots = _text(child, "dots", "0")
                    length = f"{kind}{'.' * int(dots or 0)}" + (f" x{scales[-1]}" if scales[-1] != 1 else "")
                    body = _chord_text(child) if tag == "Chord" else "rest"
                    content["notes"].append(f"{where} {'grace ' if grace else ''}{body} {length}")
                    for lyric in child.findall("Lyrics"):
                        if _text(lyric, "text") is not None:
                            content["lyrics"].append(f"{where} verse {int(_text(lyric, 'no') or 0) + 1}: {_text(lyric, 'text')}")
                    for art in child.findall("Articulation"):
                        content["articulations"].append(f"{where} {_text(art, 'subtype') or '?'}")
                    tick += duration
                elif tag == "Harmony":
                    name = _harmony_text(child)
                    if name:
                        content["chords"].append(f"{where} {name}")
                elif tag == "Dynamic":
                    content["dynamics"].append(f"{where} {_text(child, 'subtype') or _text(child, 'text') or '?'}")
                elif tag == "Tempo":
                    bpm = _text(child, "tempo")
                    content["tempo"].append(f"{where} {round(float(bpm) * 60) if bpm else '?'} bpm" + (f" ({_text(child, 'text')})" if _text(child, "text") else ""))
                elif tag in ("StaffText", "SystemText", "RehearsalMark", "PlayTechAnnotation", "Fermata"):
                    content["text"].append(f"{where} {tag}: {_text(child, 'text') or _text(child, 'subtype') or ''}".rstrip())
                elif tag == "KeySig":
                    content["signatures"].append(f"{where} key {_text(child, 'concertKey') or _text(child, 'accidental') or '?'}")
                elif tag == "TimeSig":
                    content["signatures"].append(f"{where} time {_text(child, 'sigN')}/{_text(child, 'sigD')}")
        result[index + 1] = content
    return result


def compare_scores(path_a: str, path_b: str, ignore: list[str] | None = None, max_differences: int = 200) -> dict:
    unknown = set(ignore or []) - set(CATEGORIES)
    if unknown:
        raise MuseScoreError("invalid_arguments", f"Unknown categories {sorted(unknown)}; known: {', '.join(CATEGORIES)}.")
    skip = set(ignore or [])
    source_a, score_a = _read_score(path_a)
    source_b, score_b = _read_score(path_b)
    structure: list[str] = []
    parts_a, parts_b = ranges._parts(score_a), ranges._parts(score_b)
    if len(parts_a) != len(parts_b):
        structure.append(f"Number of parts: {len(parts_a)} -> {len(parts_b)}")
    for a, b in zip(parts_a, parts_b):
        if a["name"] != b["name"]:
            structure.append(f"Part {a['number']} name: {a['name']!r} -> {b['name']!r}")
        if a["instrument_id"] != b["instrument_id"]:
            structure.append(f"Part {a['number']} instrument: {a['instrument_id']} -> {b['instrument_id']}")
        if len(a["staves"]) != len(b["staves"]):
            structure.append(f"Part {a['number']} staves: {len(a['staves'])} -> {len(b['staves'])}")
    staves_a, staves_b = score_a.findall("Staff"), score_b.findall("Staff")
    if len(staves_a) != len(staves_b):
        structure.append(f"Number of staves: {len(staves_a)} -> {len(staves_b)}")
    metadata = []
    tags_a = {m.get("name"): (m.text or "").strip() for m in score_a.findall("metaTag")}
    tags_b = {m.get("name"): (m.text or "").strip() for m in score_b.findall("metaTag")}
    for name in META:
        if tags_a.get(name, "") != tags_b.get(name, ""):
            metadata.append({"field": name, "from": tags_a.get(name, ""), "to": tags_b.get(name, "")})
    by_staff_a = {s: p["number"] for p in parts_a for s in p["staves"]}
    differences: list[dict] = []
    counts = Counter()
    changed_measures: dict[int, set[int]] = {}
    for number, (sa, sb) in enumerate(zip(staves_a, staves_b), 1):
        a, b = _Staff(sa), _Staff(sb)
        if len(a.measures) != len(b.measures):
            structure.append(f"Staff {number} measures: {len(a.measures)} -> {len(b.measures)}")
        content_a, content_b = _staff_content(a), _staff_content(b)
        for measure in sorted(set(content_a) | set(content_b)):
            empty = {c: [] for c in CATEGORIES}
            left, right = content_a.get(measure, empty), content_b.get(measure, empty)
            for category in CATEGORIES:
                if category in skip:
                    continue
                removed = Counter(left[category]) - Counter(right[category])
                added = Counter(right[category]) - Counter(left[category])
                if removed or added:
                    counts[category] += sum(removed.values()) + sum(added.values())
                    changed_measures.setdefault(number, set()).add(measure)
                    differences.append({"part": by_staff_a.get(number), "staff": number, "measure": measure, "category": category,
                                        "removed": sorted(removed.elements()), "added": sorted(added.elements())})
    identical = not (differences or structure or metadata)
    return {"a": str(source_a), "b": str(source_b), "identical": identical,
            "summary": {"changed_measures": sum(len(v) for v in changed_measures.values()), "by_category": dict(counts),
                        "structure_changes": len(structure), "metadata_changes": len(metadata)},
            "structure": structure, "metadata": metadata, "differences": differences[:max_differences], "truncated": len(differences) > max_differences,
            "changed_measures": {str(k): sorted(v) for k, v in sorted(changed_measures.items())},
            "note": "Compared: notes, rests, lyrics, chord symbols, dynamics, tempo, articulations, text, key/time signatures. Not compared: slurs, hairpins, layout, playback settings."}
