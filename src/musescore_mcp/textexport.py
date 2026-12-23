"""File backend: export a score as ABC notation or LilyPond source text.

The score is read through a MusicXML export (the source is never modified) into one list of events per staff and voice, from
which both writers produce text. Written pitches are kept (transposing instruments stay as written in the score).

Carried over: notes, chords, rests, ties, tuplets, key/time changes, tempo, chord symbols, lyrics (all verses), dynamics, staccato
and accent, repeat barlines. Not carried over (counted in ``warnings``): grace notes, slurs, voltas (ABC gets the ending numbers),
ornaments, fermatas, text marks, clef changes inside a staff, formatting. ABC output is checked by importing it again
(``create_score_from_abc``); the LilyPond output is **not compiled** in the tests (LilyPond is not part of this project).
"""
from __future__ import annotations

import tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from . import scores
from .errors import MuseScoreError

FLAT_ORDER, SHARP_ORDER = "BEADGCF", "FCGDAEB"
KIND_TEXT = {"major": "", "minor": "m", "dominant": "7", "major-seventh": "maj7", "minor-seventh": "m7", "diminished": "dim",
             "diminished-seventh": "dim7", "half-diminished": "m7b5", "augmented": "aug", "suspended-fourth": "sus4",
             "suspended-second": "sus2", "major-sixth": "6", "minor-sixth": "m6", "power": "5", "dominant-ninth": "9",
             "major-minor": "m(maj7)", "minor-ninth": "m9", "major-ninth": "maj9", "dominant-11th": "11", "dominant-13th": "13"}
TYPES = {"whole": 1, "half": 2, "quarter": 4, "eighth": 8, "16th": 16, "32nd": 32, "64th": 64, "128th": 128}
DYNAMICS = {"pppp", "ppp", "pp", "p", "mp", "mf", "f", "ff", "fff", "ffff", "fp", "sf", "sfz", "rfz"}
LY_KEYS_MAJOR = {0: "c", 1: "g", 2: "d", 3: "a", 4: "e", 5: "b", 6: "fis", 7: "cis", -1: "f", -2: "bes", -3: "es", -4: "as", -5: "des", -6: "ges", -7: "ces"}
LY_KEYS_MINOR = {0: "a", 1: "e", 2: "b", 3: "fis", 4: "cis", 5: "gis", 6: "dis", 7: "ais", -1: "d", -2: "g", -3: "c", -4: "f", -5: "bes", -6: "es", -7: "as"}
MAJOR_NAMES = {0: "C", 1: "G", 2: "D", 3: "A", 4: "E", 5: "B", 6: "F#", 7: "C#", -1: "F", -2: "Bb", -3: "Eb", -4: "Ab", -5: "Db", -6: "Gb", -7: "Cb"}


def _key_alters(fifths: int) -> dict[str, int]:
    alters = {step: 0 for step in "ABCDEFG"}
    for step in (SHARP_ORDER[:fifths] if fifths > 0 else ""):
        alters[step] = 1
    for step in (FLAT_ORDER[:-fifths] if fifths < 0 else ""):
        alters[step] = -1
    return alters


def _chord_text(harmony: ET.Element) -> str:
    def name(step: str, alter: str | None) -> str:
        return step + {"1": "#", "-1": "b", "2": "##", "-2": "bb"}.get(str(int(float(alter))) if alter else "", "")

    root = name(harmony.findtext("root/root-step") or "C", harmony.findtext("root/root-alter"))
    kind = harmony.find("kind")
    text = kind.get("text") if kind is not None and kind.get("text") is not None else KIND_TEXT.get((kind.text or "").strip() if kind is not None else "", "")
    bass = harmony.find("bass")
    tail = "/" + name(bass.findtext("bass-step"), bass.findtext("bass-alter")) if bass is not None else ""
    return root + text + tail


class Voice:
    def __init__(self, part: int, staff: int, voice: str, label: str, clef: str):
        self.part, self.staff, self.voice, self.label, self.clef = part, staff, voice, label, clef
        self.measures: dict[int, list[dict]] = {}


def read_model(xml_path: Path, parts: list[int] | None = None) -> dict:
    """MusicXML -> {meta, measures: [{number, length, key, time, tempo, start_repeat, end_repeat, ending}], voices: [Voice], warnings}."""
    root = ET.parse(xml_path).getroot()
    meta = {"title": (root.findtext("work/work-title") or root.findtext("movement-title") or "").strip(),
            "composer": next(((c.text or "").strip() for c in root.findall("identification/creator") if c.get("type") == "composer"), "")}
    if not meta["title"]:
        for credit in root.findall("credit"):
            if (credit.findtext("credit-type") or "") == "title":
                meta["title"] = (credit.findtext("credit-words") or "").strip()
                break
    names = {p.get("id"): (p.findtext("part-name") or "").strip() for p in root.findall("part-list/score-part")}
    warnings: dict[str, int] = {}

    def warn(kind: str) -> None:
        warnings[kind] = warnings.get(kind, 0) + 1

    voices: dict[tuple, Voice] = {}
    measures: dict[int, dict] = {}
    for pno, part in enumerate(root.findall("part"), 1):
        if parts and pno not in parts:
            continue
        divisions = Fraction(1)
        clefs: dict[int, str] = {}
        staff_count = 1
        pending_dynamic: dict[tuple, str] = {}
        pending_harmony: list[str] = []
        last_key = last_time = None
        for mno, measure in enumerate(part.findall("measure"), 1):
            info = measures.setdefault(mno, {"number": mno, "length": Fraction(0), "key": None, "time": None, "tempo": None,
                                            "start_repeat": False, "end_repeat": False, "ending": None, "ending_stop": False})
            position = last_onset = longest = Fraction(0)
            tuplet_state: dict[tuple, tuple] = {}
            for child in measure:
                if child.tag == "attributes":
                    if child.findtext("divisions"):
                        divisions = Fraction(child.findtext("divisions"))
                    if child.findtext("staves"):
                        staff_count = int(child.findtext("staves"))
                    if child.find("key") is not None and pno == 1 or (child.find("key") is not None and info["key"] is None):
                        fifths = int(child.findtext("key/fifths") or 0)
                        if fifths != last_key:
                            info["key"] = (fifths, child.findtext("key/mode") or "major")
                            last_key = fifths
                    if child.find("time") is not None:
                        time = (int(child.findtext("time/beats") or 4), int(child.findtext("time/beat-type") or 4))
                        if time != last_time:
                            info["time"] = time
                            last_time = time
                    for clef in child.findall("clef"):
                        number = int(clef.get("number") or 1)
                        sign = clef.findtext("sign") or "G"
                        value = {"G": "treble", "F": "bass", "C": "alto", "percussion": "perc"}.get(sign, "treble")
                        if number in clefs and clefs[number] != value:
                            warn("clef_changes")
                        clefs.setdefault(number, value)
                elif child.tag == "direction":
                    sound = child.find("sound")
                    if sound is not None and sound.get("tempo") and pno == 1 and info["tempo"] is None:
                        info["tempo"] = (position, float(sound.get("tempo")))
                    for dyn in child.findall("direction-type/dynamics"):
                        for element in dyn:
                            if element.tag in DYNAMICS:
                                pending_dynamic[(int(child.findtext("staff") or 1),)] = element.tag
                elif child.tag == "harmony":
                    pending_harmony.append(_chord_text(child))
                    info.setdefault("_harmony_at", []).append((position, pending_harmony[-1], pno))
                elif child.tag == "barline":
                    repeat = child.find("repeat")
                    if repeat is not None and pno == 1:
                        if repeat.get("direction") == "forward":
                            info["start_repeat"] = True
                        elif repeat.get("direction") == "backward":
                            info["end_repeat"] = True
                    ending = child.find("ending")
                    if ending is not None and pno == 1:
                        if ending.get("type") == "start":
                            info["ending"] = ending.get("number")
                        else:
                            info["ending_stop"] = True
                elif child.tag == "note":
                    duration = Fraction(child.findtext("duration") or 0) / divisions
                    is_chord = child.find("chord") is not None
                    onset = last_onset if is_chord else position
                    staff = int(child.findtext("staff") or 1)
                    voice_id = child.findtext("voice") or "1"
                    if child.find("grace") is not None:
                        warn("grace_notes")
                        continue
                    key = (pno, staff, voice_id)
                    if key not in voices:
                        label = names.get(part.get("id")) or f"Part {pno}"
                        if staff_count > 1:
                            label += f" staff {staff}"
                        voices[key] = Voice(pno, staff, voice_id, label, clefs.get(staff, "treble"))
                    events = voices[key].measures.setdefault(mno, [])
                    is_rest = child.find("rest") is not None
                    if is_chord and events and not is_rest:
                        event = events[-1]
                    else:
                        modification = child.find("time-modification")
                        event = {"onset": onset, "dur": duration, "rest": is_rest, "pitches": [], "lyrics": [], "type": child.findtext("type"),
                                 "dots": len(child.findall("dot")), "measure_rest": is_rest and child.find("rest").get("measure") == "yes",
                                 "tuplet": (int(modification.findtext("actual-notes")), int(modification.findtext("normal-notes"))) if modification is not None else None,
                                 "dynamic": pending_dynamic.pop((staff,), None), "articulations": [], "tied_from": False}
                        if pending_harmony and staff == min(s for (p, s, v) in voices if p == pno):
                            event["chords"] = list(pending_harmony)
                        pending_harmony = []
                        events.append(event)
                    pitch = child.find("pitch")
                    if pitch is not None:
                        ties = {t.get("type") for t in child.findall("tie")}
                        event["pitches"].append((pitch.findtext("step"), int(float(pitch.findtext("alter") or 0)), int(pitch.findtext("octave")), "start" in ties))
                        if "stop" in ties:
                            event["tied_from"] = True
                    for lyric in child.findall("lyric"):
                        event["lyrics"].append((lyric.get("number") or "1", (lyric.findtext("text") or "").strip(), lyric.findtext("syllabic") or "single"))
                    for art in child.findall("notations/articulations/*"):
                        if art.tag in ("staccato", "accent"):
                            event["articulations"].append(art.tag)
                        elif art.tag not in ("strong-accent", "tenuto", "staccatissimo", "detached-legato"):
                            warn("articulations")
                    if child.find("notations/fermata") is not None:
                        warn("fermatas")
                    if child.find("notations/ornaments") is not None:
                        warn("ornaments")
                    if child.find("notations/slur") is not None:
                        warn("slurs")
                    if not is_chord:
                        last_onset = position
                        position += duration
                        longest = max(longest, position)
                elif child.tag == "backup":
                    position -= Fraction(child.findtext("duration") or 0) / divisions
                elif child.tag == "forward":
                    position += Fraction(child.findtext("duration") or 0) / divisions
                    longest = max(longest, position)
            info["length"] = max(info["length"], longest)
    if not measures:
        raise MuseScoreError("unsupported_format", "No measures found in the score.")
    ordered = [measures[n] for n in sorted(measures)]
    for info in ordered:
        if info["ending"] is not None:
            warn("voltas")
    result_voices = [voices[key] for key in sorted(voices)]
    # fill gaps with rests so that every voice has complete measures
    for voice in result_voices:
        for info in ordered:
            events = sorted(voice.measures.get(info["number"], []), key=lambda e: e["onset"])
            filled, cursor = [], Fraction(0)
            for event in events:
                if event["onset"] > cursor:
                    filled.append({"onset": cursor, "dur": event["onset"] - cursor, "rest": True, "pitches": [], "lyrics": [], "type": None, "dots": 0,
                                   "measure_rest": False, "tuplet": None, "dynamic": None, "articulations": [], "tied_from": False})
                filled.append(event)
                cursor = max(cursor, event["onset"] + event["dur"])
            if cursor < info["length"]:
                filled.append({"onset": cursor, "dur": info["length"] - cursor, "rest": True, "pitches": [], "lyrics": [], "type": None, "dots": 0,
                               "measure_rest": False, "tuplet": None, "dynamic": None, "articulations": [], "tied_from": False})
            voice.measures[info["number"]] = filled
    if not any(e["pitches"] for v in result_voices for m in v.measures.values() for e in m):
        raise MuseScoreError("invalid_arguments", "The score has no pitched notes to export.")
    return {"meta": meta, "measures": ordered, "voices": result_voices, "warnings": warnings}


def _groups(events: list[dict]):
    """Yield (tuplet or None, [events]); a tuplet group has at most ``actual`` events of the same ratio."""
    index = 0
    while index < len(events):
        tuplet = events[index]["tuplet"]
        if not tuplet:
            yield None, [events[index]]
            index += 1
            continue
        group = [events[index]]
        while index + len(group) < len(events) and events[index + len(group)]["tuplet"] == tuplet and len(group) < tuplet[0]:
            group.append(events[index + len(group)])
        yield tuplet, group
        index += len(group)


# --- ABC -------------------------------------------------------------------------------------------------------------------------

def _abc_pitch(step: str, alter: int, octave: int, key: dict[str, int], bar: dict) -> str:
    current = bar.get((step, octave), key[step])
    accidental = ""
    if alter != current:
        accidental = {2: "^^", 1: "^", 0: "=", -1: "_", -2: "__"}[alter]
        bar[(step, octave)] = alter
    letter = step if octave <= 4 else step.lower()
    marks = "," * (4 - octave) if octave < 4 else "'" * (octave - 5) if octave > 5 else ""
    return accidental + letter + marks


def _abc_length(duration: Fraction, unit: Fraction) -> str:
    ratio = duration / unit
    if ratio == 1:
        return ""
    if ratio.denominator == 1:
        return str(ratio.numerator)
    if ratio.numerator == 1:
        return "/" + (str(ratio.denominator) if ratio.denominator != 2 else "")
    return f"{ratio.numerator}/{ratio.denominator}"


def _written(event: dict, tuplet: tuple | None) -> Fraction:
    """Written length in quarters (tuplet notes sound shorter than they are written)."""
    return event["dur"] * Fraction(tuplet[0], tuplet[1]) if tuplet else event["dur"]


def _lyric_text(syllable: str, kind: str) -> str:
    text = (syllable or "*").replace(" ", "~").replace("-", "\\-")
    return text + "\x01" if kind in ("begin", "middle") else text  # \x01 = hyphen that glues to the next syllable


def to_abc(model: dict, title: str | None = None) -> str:
    meta, measures = model["meta"], model["measures"]
    first = measures[0]
    fifths, mode = first["key"] or (0, "major")
    time = first["time"] or (4, 4)
    unit = Fraction(1, 2)  # L:1/8, counted in quarters
    lines = ["X:1", f"T:{title or meta['title'] or 'Untitled'}"]
    if meta["composer"]:
        lines.append(f"C:{meta['composer']}")
    lines += [f"M:{time[0]}/{time[1]}", "L:1/8"]
    if first["tempo"]:
        lines.append(f"Q:1/4={round(first['tempo'][1])}")
    key_name = MAJOR_NAMES[fifths]  # the signature is what matters; a minor key prints as its relative major
    multi = len(model["voices"]) > 1
    clef_text = {"bass": " clef=bass", "alto": " clef=alto"}
    if multi:
        lines.append(f"K:{key_name}")
    else:
        lines.append(f"K:{key_name}{clef_text.get(model['voices'][0].clef, '')}")
    chord_voice = next((v for v in model["voices"] if any("chords" in e for m in v.measures.values() for e in m)), None)
    for number, voice in enumerate(model["voices"], 1):
        if multi:
            lines.append(f'V:{number} name="{voice.label}"{clef_text.get(voice.clef, "")}')
        fifths = (first["key"] or (0, "major"))[0]
        key = _key_alters(fifths)
        verses = sorted({l[0] for m in voice.measures.values() for e in m for l in e["lyrics"]})
        row: list[str] = []
        words: dict[str, list[str]] = {v: [] for v in verses}
        count = 0

        def flush(final: bool = False) -> None:
            nonlocal row, words, count
            if not row:
                return
            text = " ".join(row)
            lines.append(text + (" |]" if final and not text.endswith(":|") else ""))
            for verse in verses:
                if any(w != "*" for w in words[verse]):
                    trimmed = list(words[verse])
                    while trimmed and trimmed[-1] == "*":
                        trimmed.pop()
                    lines.append("w: " + " ".join(trimmed).replace("\x01 ", "-").replace("\x01", "-"))
            row, words, count = [], {v: [] for v in verses}, 0

        for index, info in enumerate(measures):
            bar: dict = {}
            if info["key"] and index:
                fifths = info["key"][0]
                key = _key_alters(fifths)
                row.append(f"[K:{MAJOR_NAMES[fifths]}]")
            if info["time"] and index:
                row.append(f"[M:{info['time'][0]}/{info['time'][1]}]")
            if info["tempo"] and index:
                row.append(f"[Q:1/4={round(info['tempo'][1])}]")
            start = "|:" if info["start_repeat"] else ("|" if index else "")
            if info["ending"] is not None:
                start = (start or "|") + "[" + info["ending"]
            if start:
                row.append(start)
            text: list[str] = []
            for tuplet, group in _groups(voice.measures.get(info["number"], [])):
                if tuplet:
                    text.append(f"({tuplet[0]}:{tuplet[1]}:{len(group)}")
                for event in group:
                    prefix = ""
                    if event.get("chords") and voice is chord_voice:
                        prefix += "".join(f'"{c}"' for c in event["chords"])
                    if event["dynamic"]:
                        prefix += f"!{event['dynamic']}!"
                    if "staccato" in event["articulations"]:
                        prefix += "."
                    if "accent" in event["articulations"]:
                        prefix += "!accent!"
                    length = _abc_length(_written(event, tuplet), unit)
                    if event["rest"]:
                        body = "z" + length
                    elif len(event["pitches"]) == 1:
                        step, alter, octave, tie = event["pitches"][0]
                        body = _abc_pitch(step, alter, octave, key, bar) + length + ("-" if tie else "")
                    else:
                        ordered = sorted(event["pitches"], key=lambda p: p[2] * 12 + "CDEFGAB".index(p[0]))
                        body = "[" + "".join(_abc_pitch(s, a, o, key, bar) + ("-" if t else "") for s, a, o, t in ordered) + "]" + length
                    text.append(prefix + body)
                    if not event["rest"] and not event["tied_from"]:
                        found = {l[0]: l for l in event["lyrics"]}
                        for verse in verses:
                            words[verse].append(_lyric_text(found[verse][1], found[verse][2]) if verse in found else "*")
            row.append(" ".join(text))
            if info["end_repeat"]:
                row.append(":|")
            count += 1
            if count >= 4:
                flush()
        if row:
            flush(final=True)
        else:
            lines[-1] += " |]"
    return "\n".join(lines) + "\n"


# --- LilyPond --------------------------------------------------------------------------------------------------------------------

def _ly_pitch(step: str, alter: int, octave: int) -> str:
    accidental = {2: "isis", 1: "is", 0: "", -1: "es", -2: "eses"}[alter]
    marks = "'" * (octave - 3) if octave > 3 else "," * (3 - octave)
    return step.lower() + accidental + marks


def _ly_duration(event: dict) -> str:
    kind = TYPES.get(event["type"] or "", None)
    if kind is None:
        whole = event["dur"] / 4  # no written type (a filled gap): a multiplied whole note
        return f"1*{whole.numerator}/{whole.denominator}"
    return str(kind) + "." * event["dots"]


def to_lilypond(model: dict, title: str | None = None) -> str:
    meta, measures = model["meta"], model["measures"]
    first = measures[0]
    fifths, mode = first["key"] or (0, "major")
    time = first["time"] or (4, 4)
    quote = lambda s: s.replace('"', "'")
    out = ['\\version "2.24.0"', "\\header {", f'  title = "{quote(title or meta["title"] or "Untitled")}"']
    if meta["composer"]:
        out.append(f'  composer = "{quote(meta["composer"])}"')
    out += ["}", "", "\\score {", "  <<"]
    by_part: dict[int, list[Voice]] = {}
    for voice in model["voices"]:
        by_part.setdefault(voice.part, []).append(voice)
    chord_part = next((p for p in by_part if any(info.get("_harmony_at") and any(h[2] == p for h in info["_harmony_at"]) for info in measures)), None)
    if chord_part is not None:
        out.append(f"    \\new ChordNames \\chordmode {{ {_ly_chords(model, chord_part)} }}")
    for part, voices in by_part.items():
        staves: dict[int, list[Voice]] = {}
        for voice in voices:
            staves.setdefault(voice.staff, []).append(voice)
        blocks = []
        for staff, staff_voices in staves.items():
            streams = []
            for voice in staff_voices:
                body: list[str] = []
                for index, info in enumerate(measures):
                    if info["key"] and index:
                        body.append(_ly_key(*info["key"]))
                    if info["time"] and index:
                        body.append(f"\\time {info['time'][0]}/{info['time'][1]}")
                    if info["tempo"] and index:
                        body.append(f"\\tempo 4 = {round(info['tempo'][1])}")
                    if info["start_repeat"]:
                        body.append('\\bar ".|:"')
                    for tuplet, group in _groups(voice.measures.get(info["number"], [])):
                        if tuplet:
                            body.append(f"\\tuplet {tuplet[0]}/{tuplet[1]} {{")
                        body += [_ly_event(event) for event in group]
                        if tuplet:
                            body.append("}")
                    if info["end_repeat"]:
                        body.append('\\bar ":|."')
                    body.append("|")
                streams.append(" ".join(body))
            clef = {"perc": "percussion"}.get(staff_voices[0].clef, staff_voices[0].clef)
            head = f"\\clef {clef} {_ly_key(fifths, mode)} \\time {time[0]}/{time[1]}"
            if first["tempo"] and part == min(by_part) and staff == min(staves):
                head += f" \\tempo 4 = {round(first['tempo'][1])}"
            music = "<< " + " \\\\ ".join("{ " + s + " }" for s in streams) + " >>" if len(streams) > 1 else streams[0]
            block = f'    \\new Staff \\with {{ instrumentName = "{quote(staff_voices[0].label)}" }} {{ {head} {music} }}'
            verses: dict[str, list[str]] = {}
            all_verses = sorted({l[0] for m in staff_voices[0].measures.values() for e in m for l in e["lyrics"]})
            for info in measures:
                for event in staff_voices[0].measures.get(info["number"], []):
                    if event["rest"] or event["tied_from"]:
                        continue
                    found = {l[0]: l for l in event["lyrics"]}
                    for verse in all_verses:
                        entry = found.get(verse)
                        verses.setdefault(verse, []).append("_" if entry is None else '"' + quote(entry[1] or "_") + '"' + (" --" if entry[2] in ("begin", "middle") else ""))
            for verse in all_verses:
                block += f"\n    \\addlyrics {{ {' '.join(verses.get(verse, []))} }}"
            blocks.append(block)
        if len(blocks) > 1:
            out += ["    \\new PianoStaff <<"] + blocks + ["    >>"]
        else:
            out += blocks
    out += ["  >>", "  \\layout { }", "}"]
    return "\n".join(out) + "\n"


def _ly_key(fifths: int, mode: str) -> str:
    table = LY_KEYS_MINOR if mode == "minor" else LY_KEYS_MAJOR
    return f"\\key {table[fifths]} \\{'minor' if mode == 'minor' else 'major'}"


def _ly_event(event: dict) -> str:
    duration = _ly_duration(event)
    if event["rest"]:
        if event["measure_rest"]:
            whole = event["dur"] / 4
            return f"R1*{whole.numerator}/{whole.denominator}"
        return "r" + duration
    pitches = sorted(event["pitches"], key=lambda p: p[2] * 12 + "CDEFGAB".index(p[0]))
    if len(pitches) == 1:
        s, a, o, tie = pitches[0]
        text = _ly_pitch(s, a, o) + duration + ("~" if tie else "")
    else:
        text = "<" + " ".join(_ly_pitch(s, a, o) + ("~" if t else "") for s, a, o, t in pitches) + ">" + duration
    if "staccato" in event["articulations"]:
        text += "-."
    if "accent" in event["articulations"]:
        text += "->"
    if event["dynamic"]:
        text += "\\" + event["dynamic"]
    return text


def _ly_chords(model: dict, part: int) -> str:
    """Chord symbols as a chordmode stream with skips of the right length."""
    items = []
    for info in model["measures"]:
        marks = sorted(((o, text) for (o, text, p) in info.get("_harmony_at", []) if p == part), key=lambda m: m[0])
        items.append((info["length"], marks))
    out = []
    for length, marks in items:
        cursor = Fraction(0)
        if not marks:
            out.append(_skip(length))
            continue
        if marks[0][0] > 0:
            out.append(_skip(marks[0][0]))
            cursor = marks[0][0]
        for index, (onset, text) in enumerate(marks):
            end = marks[index + 1][0] if index + 1 < len(marks) else length
            out.append(_ly_chord_name(text, end - onset))
    return " ".join(out)


def _skip(quarters: Fraction) -> str:
    whole = quarters / 4
    return f"s1*{whole.numerator}/{whole.denominator}"


def _ly_chord_name(text: str, quarters: Fraction) -> str:
    head, _, bass = text.partition("/")
    root = head[0].lower() + ("is" if head[1:2] == "#" else "es" if head[1:2] == "b" else "")
    suffix = head[1 + (1 if head[1:2] in ("#", "b") else 0):]
    modifiers = {"": "", "m": ":m", "7": ":7", "maj7": ":maj7", "m7": ":m7", "dim": ":dim", "dim7": ":dim7", "m7b5": ":m7.5-", "aug": ":aug",
                 "sus4": ":sus4", "sus2": ":sus2", "6": ":6", "m6": ":m6", "5": ":5", "9": ":9"}
    whole = quarters / 4
    name = f"{root}1*{whole.numerator}/{whole.denominator}{modifiers.get(suffix, '')}"
    if bass:
        name += "/" + bass[0].lower() + ("is" if bass[1:2] == "#" else "es" if bass[1:2] == "b" else "")
    return name


def export_notation(path: str, fmt: str, output: str | None = None, parts: list[int] | None = None, title: str | None = None,
                    overwrite: bool = False) -> dict:
    """Export a score as ABC or LilyPond text; returns the text (and writes ``output`` when given)."""
    if fmt not in ("abc", "lilypond"):
        raise MuseScoreError("invalid_arguments", "format must be 'abc' or 'lilypond'.")
    source = scores.resolve_score(path)
    with tempfile.TemporaryDirectory(prefix="ms-textexport-") as tmp:
        xml_path = Path(tmp) / "export.musicxml"
        scores.export_score(str(source), str(xml_path))
        model = read_model(xml_path, parts)
    text = to_abc(model, title) if fmt == "abc" else to_lilypond(model, title)
    result = {"source": str(source), "format": fmt, "voices": len(model["voices"]), "measures": len(model["measures"]),
              "warnings": model["warnings"], "characters": len(text)}
    if output:
        target = Path(output)
        if not target.is_absolute():
            raise MuseScoreError("invalid_arguments", "output must be an absolute path.", output=output)
        if target.suffix.lower() != (".abc" if fmt == "abc" else ".ly"):
            raise MuseScoreError("invalid_arguments", f"output must end in {'.abc' if fmt == 'abc' else '.ly'}.", output=output)
        if target.resolve() == Path(source).resolve():
            raise MuseScoreError("invalid_arguments", "output must differ from the source.", output=output)
        if target.exists() and not overwrite:
            raise MuseScoreError("output_exists", "output exists; pass overwrite=true.", output=output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        result["output"] = str(target)
    else:
        result["text"] = text if len(text) <= 30000 else text[:30000]
        result["truncated"] = len(text) > 30000
    if fmt == "lilypond":
        result["note"] = "The LilyPond text was not compiled by this project (LilyPond is not part of it): check it with lilypond before relying on it."
    return result
