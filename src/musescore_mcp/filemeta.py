"""File backend: metadata, tempo marks and instrument selection by editing the score XML.

Counterparts of the live tools for scores that are not open in MuseScore (``strongbeen04``-style file work, but with the same
safety rules as the other file tools: the source is never modified, a new file is written and re-opened by MuseScore as a
check).
"""
from __future__ import annotations

import re
from fractions import Fraction
import xml.etree.ElementTree as ET

from .errors import MuseScoreError
from .scoreedit import _finish, _prepare
from .spanners import _Staff, _content_duration, _text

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


SYSTEM_VOICE_TAGS = {"Tempo", "TempoText", "RehearsalMark", "SystemText", "Jump", "Marker"}
SYSTEM_MEASURE_TAGS = {"Jump", "Marker", "startRepeat", "endRepeat", "play", "LayoutBreak", "irregular", "noOffset", "measureNumberMode", "repeatCount"}
FRAME_TAGS = {"VBox", "HBox", "TBox", "FBox"}


def _is_system_child(child: ET.Element) -> bool:
    return child.tag in SYSTEM_VOICE_TAGS or (child.tag == "Spanner" and child.get("type") == "Volta")


def _child_ticks(voice: ET.Element, length: Fraction) -> list[tuple[ET.Element, Fraction]]:
    """Every child of a voice with the position (fraction of a whole note) at which it is written."""
    tick = Fraction(0)
    scales = [Fraction(1)]
    out = []
    for child in list(voice):
        out.append((child, tick))
        if child.tag == "Tuplet":
            normal, actual = _text(child, "normalNotes"), _text(child, "actualNotes")
            scales.append(scales[-1] * Fraction(int(normal or 1), int(actual or 1)))
        elif child.tag == "endTuplet":
            if len(scales) > 1:
                scales.pop()
        elif child.tag in ("Chord", "Rest"):
            tick += _content_duration(child, scales[-1], length)
    return out


def _move_system_objects(source: ET.Element, target: ET.Element) -> int:
    """Move frames, measure settings (repeats, breaks) and system texts (tempo, rehearsal marks, voltas) from a staff that is
    removed to the staff that stays first, so the whole system keeps them."""
    moved = 0
    kept = list(target)
    insert_at = next((i for i, c in enumerate(kept) if c.tag == "Measure"), len(kept))
    for frame in [c for c in list(source) if c.tag in FRAME_TAGS]:
        source.remove(frame)
        target.insert(insert_at, frame)
        insert_at += 1
        moved += 1
    src_staff, dst_staff = _Staff(source), _Staff(target)
    for index, (src_measure, dst_measure) in enumerate(zip(source.findall("Measure"), target.findall("Measure"))):
        have = {c.tag for c in dst_measure if c.tag != "voice"}
        for child in [c for c in list(src_measure) if c.tag in SYSTEM_MEASURE_TAGS]:
            src_measure.remove(child)
            if child.tag not in have:
                dst_measure.append(child)
                moved += 1
        src_voices = src_measure.findall("voice")
        if not src_voices or not dst_measure.findall("voice"):
            continue
        items = [(c, pos) for c, pos in _child_ticks(src_voices[0], src_staff.lengths[index]) if _is_system_child(c)]
        for child, position in items:
            src_voices[0].remove(child)
            try:
                at = dst_staff.insertion_index(index, 0, position)
            except MuseScoreError:
                at = 0
            dst_staff.voice(index, 0).insert(at, child)
            moved += 1
    return moved


def parts_for_staves(score: ET.Element, staves: list[int]) -> list[int]:
    """1-based part numbers that own the given 1-based staff numbers."""
    owner: dict[int, int] = {}
    next_staff = 1
    for number, part in enumerate(score.findall("Part"), 1):
        for _ in part.findall("Staff"):
            owner[next_staff] = number
            next_staff += 1
    missing = [s for s in staves if s not in owner]
    if missing:
        raise MuseScoreError("invalid_arguments", f"staves must be 1..{len(owner)}; unknown: {missing}.")
    return sorted({owner[s] for s in staves})


def keep_parts(path: str, output: str, parts: list[int] | None = None, overwrite: bool = False, staves: list[int] | None = None) -> dict:
    """Write a score that contains only the given parts (1-based) or the parts that own the given staves. Frames, repeats, breaks,
    tempo marks, rehearsal marks and voltas of the whole system move to the first staff that stays."""
    if bool(parts) == bool(staves):
        raise MuseScoreError("invalid_arguments", "Give either parts or staves.")
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    if staves:
        parts = parts_for_staves(score, staves)
    if len(set(parts)) != len(parts):
        raise MuseScoreError("invalid_arguments", "parts must list each part to keep once.")
    part_elements = score.findall("Part")
    if any(not 1 <= p <= len(part_elements) for p in parts):
        raise MuseScoreError("invalid_arguments", f"parts must be 1..{len(part_elements)}.")
    staff_ids: list[list[int]] = []
    next_id = 1
    for part in part_elements:
        count = len(part.findall("Staff"))
        staff_ids.append(list(range(next_id, next_id + count)))
        next_id += count
    top_staves = {int(s.get("id", "0")): s for s in score.findall("Staff")}
    drop = [i for i in range(len(part_elements)) if i + 1 not in parts]
    keep = [i for i in range(len(part_elements)) if i + 1 in parts]
    first_kept = top_staves[staff_ids[min(keep)][0]]
    moved = 0
    if 0 in drop:
        # the first staff leaves: its system objects go to the new first staff
        moved = _move_system_objects(top_staves[1], first_kept)
    for index in drop:
        score.remove(part_elements[index])
        for sid in staff_ids[index]:
            if sid in top_staves:
                score.remove(top_staves[sid])
    for excerpt in score.findall("Excerpt"):
        score.remove(excerpt)
    new_id = 1
    for i in keep:
        for sid in staff_ids[i]:
            if sid in top_staves:
                top_staves[sid].set("id", str(new_id))
            new_id += 1
    for number, i in enumerate(keep, 1):
        if part_elements[i].get("id"):
            part_elements[i].set("id", str(number))
    return _finish(source, target, tree, inner, kept_parts=len(keep), system_objects_moved=moved)


def export_instruments(path: str, output: str, parts: list[int] | None = None, staves: list[int] | None = None, overwrite: bool = False) -> dict:
    """Write the chosen instruments as their own sheet: a pdf, png, svg, musicxml, mid or mscz file (by the extension of
    ``output``). The source is never modified."""
    import tempfile
    from pathlib import Path
    from . import scores
    out = Path(output)
    if not out.is_absolute():
        raise MuseScoreError("invalid_arguments", "output must be an absolute path.")
    with tempfile.TemporaryDirectory(prefix="ms-instrument-") as tmp:
        temp_score = str(Path(tmp) / "selection.mscz")
        kept = keep_parts(path, temp_score, parts, True, staves)
        result = scores.export_score(temp_score, str(out), overwrite=overwrite)
    result["source"] = str(scores.resolve_score(path))
    result["kept_parts"] = kept["kept_parts"]
    return result


def _rehearsal_sections(score: ET.Element) -> list[tuple[int, str]]:
    """(1-based measure, text) of the rehearsal marks on the first staff."""
    first = score.findall("Staff")[0]
    found = []
    for number, measure in enumerate(first.findall("Measure"), 1):
        for mark in measure.iter("RehearsalMark"):
            text = "".join(mark.find("text").itertext()).strip() if mark.find("text") is not None else ""
            if text:
                found.append((number, text))
    return found


def add_text_frame(path: str, output: str, text: str | None = None, position: str = "end", before_measure: int | None = None,
                   structure: bool = False, height: float = 10, overwrite: bool = False) -> dict:
    """Insert a text frame (e.g. closing notes, or a page that lists the song structure) at the start or end of the score or
    before a measure. ``structure=True`` writes one line per rehearsal mark ("A: measures 1-8") and adds ``text`` above it."""
    if position not in ("start", "end", "before_measure"):
        raise MuseScoreError("invalid_arguments", "position must be start, end or before_measure.")
    if not structure and not (text or "").strip():
        raise MuseScoreError("invalid_arguments", "Give text, or structure=true.")
    if text is not None and len(text) > 4000:
        raise MuseScoreError("invalid_arguments", "text must be at most 4000 characters.")
    if not 1 <= height <= 100:
        raise MuseScoreError("invalid_arguments", "height must be 1..100 (staff spaces).")
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    first = score.findall("Staff")[0]
    measures = first.findall("Measure")
    lines = []
    if text:
        lines.extend(text.split("\n"))
    sections = []
    if structure:
        sections = _rehearsal_sections(score)
        if not sections:
            raise MuseScoreError("invalid_arguments", "The score has no rehearsal marks; mark sections first (live_mark_sections).")
        for index, (start, name) in enumerate(sections):
            end = sections[index + 1][0] - 1 if index + 1 < len(sections) else len(measures)
            lines.append(f"{name}: measure {start}" + (f"-{end}" if end > start else ""))
    frame = ET.Element("TBox")
    ET.SubElement(frame, "height").text = f"{height:g}"
    body = ET.SubElement(frame, "Text")
    ET.SubElement(body, "style").text = "frame"
    ET.SubElement(body, "text").text = "\n".join(lines)      # line breaks are plain newlines in the text value
    children = list(first)
    if position == "start":
        index = next(i for i, c in enumerate(children) if c.tag == "Measure")
    elif position == "end":
        index = len(children)
    else:
        if before_measure is None or not 1 <= before_measure <= len(measures):
            raise MuseScoreError("invalid_arguments", f"before_measure must be 1..{len(measures)}.")
        index = children.index(measures[before_measure - 1])
    first.insert(index, frame)
    return _finish(source, target, tree, inner, frame={"position": position, "lines": len(lines)}, sections=len(sections))


def _volta_endings(first_staff_measures: list[ET.Element]) -> dict[int, set[int]]:
    """0-based measure -> the pass numbers (1, 2, ...) of the volta bracket that covers it."""
    result: dict[int, set[int]] = {}
    for index, measure in enumerate(first_staff_measures):
        for spanner in measure.iter("Spanner"):
            if spanner.get("type") != "Volta" or spanner.find("Volta") is None:
                continue
            endings = {int(x) for x in re.findall(r"\d+", spanner.findtext("Volta/endings") or spanner.findtext("Volta/beginText") or "")}
            span = int(spanner.findtext("next/location/measures") or 1)
            for covered in range(index, min(index + max(span, 1), len(first_staff_measures))):
                result.setdefault(covered, set()).update(endings)
    return result


def playing_order(first_staff_measures: list[ET.Element]) -> list[int]:
    """The 0-based written measures in the order they are played: repeat signs with counts, voltas (alternative endings) and
    D.C./D.S. jumps with Fine/Coda markers (as MuseScore plays them; repeats are not repeated after a jump)."""
    count = len(first_staff_measures)
    endings = _volta_endings(first_staff_measures)
    last_ending = max((n for e in endings.values() for n in e), default=1)
    labels: dict[str, int] = {}
    jumps: dict[int, tuple[str, str, str, bool]] = {}
    start_repeat = [m.find("startRepeat") is not None for m in first_staff_measures]
    end_repeat = [int(float(m.findtext("endRepeat") or 0)) if m.find("endRepeat") is not None else 0 for m in first_staff_measures]
    for index, measure in enumerate(first_staff_measures):
        for marker in measure.iter("Marker"):
            label = (marker.findtext("label") or marker.findtext("subtype") or "").strip().lower()
            if label:
                labels.setdefault(label, index)
        for jump in measure.iter("Jump"):
            jumps[index] = ((jump.findtext("jumpTo") or "start").strip().lower(), (jump.findtext("playUntil") or "end").strip().lower(),
                            (jump.findtext("continueAt") or "").strip().lower(), (jump.findtext("playRepeats") or "0").strip() == "1")
    order: list[int] = []
    index, section_start, pass_no = 0, 0, 1
    jumped: set[int] = set()
    until = None                      # (label, continue_at) after a jump
    repeats_off = False
    for _ in range(20 * count + 100):
        if index >= count:
            break
        if start_repeat[index] and not (order and order[-1] == index):
            section_start = index
        covered = endings.get(index)
        if covered and (last_ending if repeats_off else pass_no) not in covered:
            index += 1
            continue
        order.append(index)
        if until is not None and labels.get(until[0]) == index:
            if until[0] == "fine":
                break
            if until[1] in labels:                       # "to coda": continue at the coda
                index = labels[until[1]]
                until = None
                continue
        if end_repeat[index] and not repeats_off:
            if pass_no < end_repeat[index]:
                pass_no += 1
                index = section_start
                continue
            pass_no = 1
        if index in jumps and index not in jumped:
            jumped.add(index)
            target, stop, cont, play_repeats = jumps[index]
            index = 0 if target == "start" else labels.get(target, 0)
            until = (stop, cont) if stop != "end" else None
            repeats_off = not play_repeats
            pass_no = 1
            continue
        index += 1
    return order


def number_bars_as_played(path: str, output: str, overwrite: bool = False) -> dict:
    """Number measures as they are played: the number of a measure is its place in the playing order (first time played), after repeats,
    alternative endings (voltas) and D.C./D.S. jumps. Written as measure number offsets. Pickup bars are not counted."""
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    staves = score.findall("Staff")
    measures = staves[0].findall("Measure")
    order = playing_order(measures)
    irregular = [m.find("irregular") is not None for m in measures]
    first_play: dict[int, int] = {}
    counted = 0
    counted_before: dict[int, int] = {}
    for position, index in enumerate(order):
        if index not in first_play:
            first_play[index] = position
            counted_before[index] = counted
        if not irregular[index]:
            counted += 1
    offsets = []
    previous_no = 0
    for index in range(len(measures)):
        natural = 0 if index == 0 else previous_no + (0 if irregular[index - 1] else 1)
        wanted = counted_before.get(index, natural)
        delta = wanted - natural
        if delta:
            for staff in staves:
                measure = staff.findall("Measure")[index]
                node = measure.find("noOffset")
                if node is None:
                    node = ET.SubElement(measure, "noOffset")
                node.text = str(delta)
            offsets.append({"from_measure": index + 1, "offset": delta})
        previous_no = wanted
    if not offsets:
        raise MuseScoreError("invalid_arguments", "The playing order equals the written order (no repeats, voltas or jumps change the numbering); nothing to do.")
    return _finish(source, target, tree, inner, offsets=offsets, applied=len(offsets), playing_order=[i + 1 for i in order])


def backup_folder():
    import tempfile
    from pathlib import Path
    return Path(tempfile.gettempdir()) / "musescore-mcp-backups"


def list_backups() -> dict:
    """The MusicXML backups that live_remove_instrument(backup=true) wrote to the temp folder, newest first."""
    folder = backup_folder()
    items = []
    if folder.is_dir():
        for file in sorted(folder.glob("*.mxl"), key=lambda f: f.stat().st_mtime, reverse=True):
            items.append({"path": str(file), "bytes": file.stat().st_size, "modified": file.stat().st_mtime})
    return {"folder": str(folder), "count": len(items), "backups": items}


def restore_backup(backup: str, output: str, overwrite: bool = False) -> dict:
    """Write a backup (.mxl/.musicxml) as a new score file (.mscz by default; the format follows the extension of ``output``). The live
    score is not touched: open the result in MuseScore."""
    from pathlib import Path
    from . import scores
    path = Path(backup)
    if not path.is_absolute() or path.suffix.lower() not in (".mxl", ".musicxml", ".xml"):
        raise MuseScoreError("invalid_arguments", "backup must be the absolute path of a .mxl/.musicxml file (see list_backups).")
    if not path.is_file():
        raise MuseScoreError("file_not_found", f"Backup not found: {backup}", path=backup)
    result = scores.export_score(str(path), output, overwrite=overwrite)
    result["backup"] = str(path)
    return result
