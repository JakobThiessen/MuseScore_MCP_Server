"""File backend: measure-repeat signs ("simile": one, two or four bars repeated) written into the score XML.

The plugin API cannot create them. A group of N bars (N = 1, 2 or 4) repeats the N bars in front of it: the group's bars get
a position counter (``measureRepeatCount`` 1..N), the sign sits in the first bar (the second one for N = 4) and the other
bars of the group hold a full-bar rest (playback needs it). Voices 2-4 of the group are emptied, all bars but the last lose
their end barline on the staff and get a "no break" layout break so the group stays on one line.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET

from .errors import MuseScoreError
from .scoreedit import _finish, _prepare
from .spanners import _Staff, _text

SIGN_POSITION = {1: 0, 2: 0, 4: 1}
BODY_START = {"Chord", "Rest", "MeasureRepeat", "Tuplet", "Beam", "location"}
BODY_END = {"Chord", "Rest", "MeasureRepeat", "Tuplet", "endTuplet", "location"}
CHORD_SPANNERS = {"Tie", "Slur", "Glissando", "GuitarBend", "HammerOnPullOff", "PartialTie", "LaissezVib"}
HEAD_TAGS = {"eid", "startRepeat", "endRepeat", "irregular", "breakMultiMeasureRest", "stretch", "noOffset", "measureNumberMode"}
MAX_GROUPS = 64


def _body(voice: ET.Element) -> tuple[list, list, list]:
    children = list(voice)
    starts = [i for i, c in enumerate(children) if c.tag in BODY_START]
    if not starts:
        return children, [], []
    last = max(i for i, c in enumerate(children) if c.tag in BODY_END)
    return children[:starts[0]], children[starts[0]:last + 1], children[last + 1:]


def _signature(measure: ET.Element) -> list:
    """What a bar plays (notes, rests, durations, voices), without ids, so two bars can be compared."""
    out = []
    for voice in measure.findall("voice"):
        items = []
        for element in voice:
            if element.tag in ("Chord", "Rest"):
                pitches = tuple(sorted(_text(n, "pitch") or "" for n in element.findall("Note")))
                items.append((element.tag, _text(element, "durationType"), _text(element, "dots"), pitches))
            elif element.tag in ("Tuplet", "endTuplet"):
                items.append((element.tag,))
        out.append(tuple(items))
    return out


def _check_spanners(measure: ET.Element, number: int) -> None:
    for spanner in measure.iter("Spanner"):
        for link in ("next", "prev"):
            moved = _text(spanner, f"{link}/location/measures")
            if moved and moved not in ("0", ""):
                raise MuseScoreError("unsupported_content", f"Measure {number} holds a {spanner.get('type', 'spanner').lower()} that crosses the barline; a measure-repeat sign cannot replace it.")


def _dropped(measure: ET.Element) -> list[str]:
    dropped = set()
    for index, voice in enumerate(measure.findall("voice")):
        leading, body, trailing = _body(voice) if index == 0 else ([], list(voice), [])
        for element in body:
            if element.tag not in ("Chord", "Rest", "MeasureRepeat", "Tuplet", "endTuplet", "Beam", "location", "Spanner"):
                dropped.add(element.tag)
            if element.tag == "Chord" and element.find("Lyrics") is not None:
                dropped.add("Lyrics")
        if index > 0 and any(e.tag in ("Chord", "Rest") for e in body):
            dropped.add(f"voice {index + 1}")
    return sorted(dropped)


def _rewrite(measure: ET.Element, count: int, size: int, holds_sign: bool, length: str, keep_barline: bool) -> None:
    voices = measure.findall("voice")
    if not voices:
        voices = [ET.SubElement(measure, "voice")]
    for extra in voices[1:]:
        measure.remove(extra)
    voice = voices[0]
    leading, _, trailing = _body(voice)
    leading = [e for e in leading if not (e.tag == "Spanner" and e.get("type") in CHORD_SPANNERS)]
    trailing = [e for e in trailing if not (e.tag == "Spanner" and e.get("type") in CHORD_SPANNERS) and (keep_barline or e.tag != "BarLine")]
    for child in list(voice):
        voice.remove(child)
    content = ET.Element("MeasureRepeat" if holds_sign else "Rest")
    if holds_sign:
        ET.SubElement(content, "subtype").text = str(size)
    ET.SubElement(content, "durationType").text = "measure"
    ET.SubElement(content, "duration").text = length
    for child in leading + [content] + trailing:
        voice.append(child)
    for old in measure.findall("measureRepeatCount"):
        measure.remove(old)
    position = 0
    for i, child in enumerate(measure):
        if child.tag in HEAD_TAGS:
            position = i + 1
        else:
            break
    tag = ET.Element("measureRepeatCount")
    tag.text = str(count)
    measure.insert(position, tag)


def _has_notes(measure: ET.Element) -> bool:
    return any(c.tag == "Chord" for c in measure.iter("Chord"))


def find_groups(all_staves: list[ET.Element], chosen: list[int], sizes: list[int]) -> list[dict]:
    """Groups of bars that repeat the bars right before them on every chosen staff (largest size first, no bars without notes)."""
    per_staff = [all_staves[i].findall("Measure") for i in chosen]
    count = len(per_staff[0])
    signatures = [[_signature(m) for m in measures] for measures in per_staff]
    groups: list[dict] = []
    number = 2
    while number <= count:
        for size in sorted(sizes, reverse=True):
            if number - size < 1 or number + size - 1 > count:
                continue
            equal = all(signatures[s][number - 1 + k] == signatures[s][number - size - 1 + k] for s in range(len(chosen)) for k in range(size))
            has_notes = any(_has_notes(per_staff[s][number - 1 + k]) for s in range(len(chosen)) for k in range(size))
            if equal and has_notes:
                groups.append({"first_measure": number, "size": size})
                number += size
                break
        else:
            number += 1
    return groups


def add_measure_repeats(path: str, output: str, groups: list[dict] | None = None, staves: list[int] | None = None, force: bool = False,
                        overwrite: bool = False, auto: bool = False, sizes: list[int] | None = None) -> dict:
    """Replace groups of bars by measure-repeat signs. Each group ``{"first_measure", "size"}`` (size 1, 2 or 4) turns the ``size``
    bars from ``first_measure`` on into a repeat of the ``size`` bars right before them (checked for equality unless ``force``).
    With ``auto=true`` the groups are found by comparing the bars on all chosen staves."""
    if bool(groups) == bool(auto):
        raise MuseScoreError("invalid_arguments", "Give either groups or auto=true.")
    if groups is not None and not 1 <= len(groups) <= MAX_GROUPS:
        raise MuseScoreError("invalid_arguments", f"groups must contain 1..{MAX_GROUPS} entries.")
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    all_staves = score.findall("Staff")
    chosen = list(range(len(all_staves))) if not staves else [s - 1 for s in staves]
    if any(not 0 <= s < len(all_staves) for s in chosen):
        raise MuseScoreError("invalid_arguments", f"staves must be 1..{len(all_staves)}.")
    first_staff = _Staff(all_staves[0])
    count = len(first_staff.measures)
    if auto:
        wanted = sizes or [1, 2, 4]
        if any(s not in SIGN_POSITION for s in wanted):
            raise MuseScoreError("invalid_arguments", "sizes may contain 1, 2 and 4.")
        groups = find_groups(all_staves, chosen, wanted)
        if not groups:
            raise MuseScoreError("invalid_arguments", "No bars repeat the bars before them on the chosen staves; nothing to replace.")
        groups = groups[:MAX_GROUPS * 4]
    taken: set[int] = set()
    for group in groups:
        size, first = group.get("size"), group.get("first_measure")
        if size not in SIGN_POSITION:
            raise MuseScoreError("invalid_arguments", "size must be 1, 2 or 4.")
        if not isinstance(first, int) or first - size < 1 or first + size - 1 > count:
            raise MuseScoreError("invalid_arguments", f"first_measure {first}: the {size} bars in front and the {size} bars of the group must lie inside 1..{count}.")
        span = set(range(first, first + size))
        if span & taken:
            raise MuseScoreError("invalid_arguments", f"Groups must not overlap (measure {first}).")
        taken |= span
    dropped: set[str] = set()
    applied = []
    ordered = sorted(groups, key=lambda g: g["first_measure"])
    for group in ordered:          # check everything before the first bar is rewritten
        size, first = group["size"], group["first_measure"]
        for index in chosen:
            measures = all_staves[index].findall("Measure")
            if not force:
                before = [_signature(measures[first - size - 1 + k]) for k in range(size)]
                now = [_signature(measures[first - 1 + k]) for k in range(size)]
                if before != now:
                    raise MuseScoreError("invalid_arguments", f"Measures {first}-{first + size - 1} differ from the {size} bars before them on staff {index + 1}; use force=true to replace them anyway.")
            for k in range(size):
                number = first + k
                _check_spanners(measures[number - 1], number)
                dropped.update(_dropped(measures[number - 1]))
    for group in ordered:
        size, first = group["size"], group["first_measure"]
        for index in chosen:
            measures = all_staves[index].findall("Measure")
            for k in range(size):
                number = first + k
                length = first_staff.lengths[number - 1]
                _rewrite(measures[number - 1], k + 1, size, k == SIGN_POSITION[size], f"{length.numerator}/{length.denominator}", k == size - 1)
        # keep the group on one line: "no break" on every bar but the last, stored on the first staff
        top = all_staves[0].findall("Measure")
        for k in range(size - 1):
            measure = top[first - 1 + k]
            if measure.find("LayoutBreak") is None:
                position = next((i for i, c in enumerate(measure) if c.tag == "voice"), len(measure))
                brk = ET.Element("LayoutBreak")
                ET.SubElement(brk, "subtype").text = "nobreak"
                measure.insert(position, brk)
        applied.append({"first_measure": first, "size": size})
    return _finish(source, target, tree, inner, groups=applied, staves=[s + 1 for s in chosen], dropped_content=sorted(dropped))
