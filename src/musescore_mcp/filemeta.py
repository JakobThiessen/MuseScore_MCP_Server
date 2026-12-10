"""File backend: metadata, tempo marks and instrument selection by editing the score XML.

Counterparts of the live tools for scores that are not open in MuseScore (``strongbeen04``-style file work, but with the same
safety rules as the other file tools: the source is never modified, a new file is written and re-opened by MuseScore as a
check).
"""
from __future__ import annotations

from fractions import Fraction
import xml.etree.ElementTree as ET

from .errors import MuseScoreError
from .scoreedit import _finish, _prepare
from .spanners import _Staff

TAG_ALIASES = {"title": "workTitle", "subtitle": "subtitle", "composer": "composer", "lyricist": "lyricist", "arranger": "arranger",
               "copyright": "copyright"}
# metaTag -> style of the frame text that shows it
FRAME_STYLES = {"workTitle": "title", "subtitle": "subtitle", "composer": "composer", "lyricist": "lyricist"}
# tempo unit -> (length in quarter notes, symbol(s) in the tempo text)
TEMPO_UNITS = {"quarter": (Fraction(1), "<sym>metNoteQuarterUp</sym>"), "half": (Fraction(2), "<sym>metNoteHalfUp</sym>"),
               "eighth": (Fraction(1, 2), "<sym>metNote8thUp</sym>"),
               "dotted_quarter": (Fraction(3, 2), "<sym>metNoteQuarterUp</sym><sym>metAugmentationDot</sym>")}


def set_metadata(path: str, output: str, tags: dict[str, str], overwrite: bool = False) -> dict:
    """Set meta tags (title, composer, lyricist, subtitle, arranger, copyright or any other tag) and the matching frame texts."""
    if not 1 <= len(tags) <= 32:
        raise MuseScoreError("invalid_arguments", "tags must contain 1..32 entries.")
    for key, value in tags.items():
        if not key.replace("_", "").isalnum() or len(key) > 64 or not isinstance(value, str) or len(value) > 2000:
            raise MuseScoreError("invalid_arguments", f"Invalid tag {key!r}: names must be alphanumeric, values text up to 2000 characters.")
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    changed = {}
    last_tag = None
    for element in score.findall("metaTag"):
        last_tag = element
    for key, value in tags.items():
        name = TAG_ALIASES.get(key, key)
        found = next((e for e in score.findall("metaTag") if e.get("name") == name), None)
        if found is None:
            found = ET.Element("metaTag", {"name": name})
            children = list(score)
            index = children.index(last_tag) + 1 if last_tag is not None else 0
            score.insert(index, found)
            last_tag = found
        found.text = value
        changed[name] = value
        style = FRAME_STYLES.get(name)
        if style:
            for text in score.iter("Text"):
                if (text.findtext("style") or "") == style:
                    body = text.find("text")
                    if body is not None:
                        body.text = value
                        for child in list(body):
                            body.remove(child)
    return _finish(source, target, tree, inner, tags_set=changed)


def set_tempo(path: str, output: str, measure: int, bpm: float, beat: float = 0, unit: str = "quarter", text: str | None = None, overwrite: bool = False) -> dict:
    """Set (or replace) a tempo mark at a measure and beat (staff 1, voice 1; a note or rest must start there)."""
    if unit not in TEMPO_UNITS:
        raise MuseScoreError("invalid_arguments", f"unit must be one of {', '.join(TEMPO_UNITS)}.")
    if not 10 <= bpm <= 400:
        raise MuseScoreError("invalid_arguments", "bpm must be 10..400.")
    if text is not None and ("<" in text or len(text) > 100):
        raise MuseScoreError("invalid_arguments", "text must be plain text up to 100 characters (no markup).")
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    staff = _Staff(score.findall("Staff")[0])
    if not 1 <= measure <= len(staff.measures):
        raise MuseScoreError("invalid_arguments", f"measure must be 1..{len(staff.measures)}.")
    position = Fraction(beat).limit_denominator(64) / 4
    index = staff.insertion_index(measure - 1, 0, position)
    voice = staff.voice(measure - 1, 0)
    children = list(voice)
    if index >= len(children) or children[index].tag not in ("Chord", "Rest"):
        raise MuseScoreError("invalid_arguments", f"No note or rest starts at measure {measure}, beat {beat:g} in voice 1.")
    quarters, symbol = TEMPO_UNITS[unit]
    value = float(Fraction(str(bpm)) * quarters / 60)
    label = (text + " " if text else "") + f"{symbol} = {bpm:g}"
    # replace an existing tempo mark directly in front of this chord
    existing = None
    scan = index - 1
    while scan >= 0 and children[scan].tag not in ("Chord", "Rest"):
        if children[scan].tag == "Tempo":
            existing = children[scan]
        scan -= 1
    if existing is not None:
        element = existing
        for child in list(element):
            if child.tag in ("tempo", "text", "followText"):
                element.remove(child)
    else:
        element = ET.Element("Tempo")
        voice.insert(index, element)
    ET.SubElement(element, "tempo").text = f"{value:.6f}".rstrip("0").rstrip(".")
    ET.SubElement(element, "followText").text = "1"
    body = ET.SubElement(element, "text")
    body.text = (text + " " if text else "")
    # <sym> children are part of the text value: build them as real child elements
    parts = symbol.replace("</sym>", "").split("<sym>")[1:]
    previous = None
    for part in parts:
        sym = ET.SubElement(body, "sym")
        sym.text = part
        previous = sym
    if previous is not None:
        previous.tail = f" = {bpm:g}"
    return _finish(source, target, tree, inner, tempo={"measure": measure, "beat": beat, "bpm": bpm, "unit": unit}, replaced=existing is not None)


def keep_parts(path: str, output: str, parts: list[int], overwrite: bool = False) -> dict:
    """Write a score that contains only the given parts (1-based). The first part must stay: system-wide objects (frames, tempo,
    rehearsal marks, repeats) are stored on its first staff."""
    if not parts or len(set(parts)) != len(parts):
        raise MuseScoreError("invalid_arguments", "parts must list each part to keep once.")
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    part_elements = score.findall("Part")
    if any(not 1 <= p <= len(part_elements) for p in parts):
        raise MuseScoreError("invalid_arguments", f"parts must be 1..{len(part_elements)}.")
    if 1 not in parts:
        raise MuseScoreError("invalid_arguments", "Part 1 must be kept: system-wide objects live on its first staff.")
    # global staff ids per part (staves are numbered consecutively over the parts)
    staff_ids: list[list[int]] = []
    next_id = 1
    for part in part_elements:
        count = len(part.findall("Staff"))
        staff_ids.append(list(range(next_id, next_id + count)))
        next_id += count
    top_staves = {int(s.get("id", "0")): s for s in score.findall("Staff")}
    drop_parts = [i for i in range(len(part_elements)) if i + 1 not in parts]
    for index in drop_parts:
        score.remove(part_elements[index])
        for sid in staff_ids[index]:
            if sid in top_staves:
                score.remove(top_staves[sid])
    for excerpt in score.findall("Excerpt"):
        score.remove(excerpt)
    # renumber the remaining staves consecutively
    new_id = 1
    for i, part in enumerate(part_elements):
        if i in drop_parts:
            continue
        for sid in staff_ids[i]:
            if sid in top_staves:
                top_staves[sid].set("id", str(new_id))
            new_id += 1
    for part_number, part in enumerate((p for i, p in enumerate(part_elements) if i not in drop_parts), 1):
        if part.get("id"):
            part.set("id", str(part_number))
    return _finish(source, target, tree, inner, kept_parts=len(part_elements) - len(drop_parts))
