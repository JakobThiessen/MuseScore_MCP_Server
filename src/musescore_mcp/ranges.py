"""File backend: check notes against the pitch range of their instrument.

MuseScore keeps two ranges per instrument in ``instruments.xml``: amateur (``aPitchRange``) and professional (``pPitchRange``), both
as sounding (concert) MIDI pitches, the same unit as ``<pitch>`` in the score file. A note outside the professional range is
reported as ``outside_professional`` (error), one only outside the amateur range as ``outside_amateur`` (warning). Ranges stored
in the score itself (``minPitchP`` ... in a changed instrument) take precedence. The source is never modified; with ``output`` a copy
with coloured notes is written.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from . import scores
from .analysis import _instrument_files
from .errors import MuseScoreError
from .spanners import _DURATIONS, _Staff, _read, _text

GRACE_TAGS = {"acciaccatura", "appoggiatura", "grace4", "grace8", "grace16", "grace32", "grace8after", "grace16after", "grace32after"}
COLORS = {"outside_professional": (220, 0, 0), "outside_amateur": (230, 140, 0)}
STEP_SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MAX_LISTED = 300


def pitch_name(pitch: int, tpc: int | None = None) -> str:
    """MIDI pitch -> name like F#4/Bb3, spelled by MuseScore's tonal pitch class when given."""
    if tpc is not None and -1 <= tpc <= 33:
        step = "FCGDAEB"[(tpc + 1) % 7]
        alter = (tpc + 1) // 7 - 2
        octave = (pitch - alter - STEP_SEMITONES[step]) // 12 - 1
        return step + {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}[alter] + str(octave)
    names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    return f"{names[pitch % 12]}{pitch // 12 - 1}"


def _range(text: str | None):
    if not text or "-" not in text:
        return None
    low, high = text.split("-", 1)
    return int(low), int(high)


def instrument_table() -> tuple[dict[str, dict], str]:
    """Instrument id -> {amateur, professional, drumset} from the installed MuseScore, else the bundled list."""
    files = _instrument_files()
    table: dict[str, dict] = {}
    if files:
        root = ET.parse(files[0]).getroot()
        by_id = {i.get("id"): i for i in root.iter("Instrument")}

        def field(inst, name):
            seen = set()
            while inst is not None and inst.get("id") not in seen:
                seen.add(inst.get("id"))
                if inst.findtext(name) is not None:
                    return inst.findtext(name)
                inst = by_id.get(inst.findtext("init") or "")
            return None

        groups = {i.get("id"): g.get("id") for g in root.iter("InstrumentGroup") for i in g.findall("Instrument")}
        for inst_id, inst in by_id.items():
            table[inst_id] = {"group": groups.get(inst_id), "name": inst.findtext("longName") or inst.findtext("trackName") or inst_id,
                              "amateur": _range(field(inst, "aPitchRange")), "professional": _range(field(inst, "pPitchRange")),
                              "drumset": field(inst, "drumset") == "1"}
        return table, str(files[0])
    data = json.loads((Path(__file__).parent / "instruments_4_7.json").read_text(encoding="utf-8"))
    for entry in data["instruments"]:
        table[entry["id"]] = {"group": entry.get("group"), "name": entry["name"], "amateur": tuple(entry["range_amateur"]) if entry.get("range_amateur") else None,
                              "professional": tuple(entry["range_pro"]) if entry.get("range_pro") else None, "drumset": bool(entry.get("drumset"))}
    return table, f"bundled list of MuseScore {data['musescore_version']}"


def iter_events(score: ET.Element):
    """Every chord and rest: (staff 1-based, measure 1-based, voice 1-based, start in whole notes from the measure start, duration
    in whole notes (0 for grace notes), element). Tuplets, dots, full-measure rests and ``location`` jumps are applied."""
    for staff_index, staff_element in enumerate(score.findall("Staff"), 1):
        staff = _Staff(staff_element)
        for measure_index, measure in enumerate(staff.measures):
            length = staff.lengths[measure_index]
            for voice_index, voice in enumerate(measure.findall("voice"), 1):
                tick = Fraction(0)
                scales = [Fraction(1)]
                for child in voice:
                    if child.tag == "location":
                        moved = _text(child, "fractions")
                        if moved:
                            tick += Fraction(moved)
                    elif child.tag == "Tuplet":
                        normal, actual = _text(child, "normalNotes"), _text(child, "actualNotes")
                        scales.append(scales[-1] * Fraction(int(normal or 1), int(actual or 1)))
                    elif child.tag == "endTuplet":
                        if len(scales) > 1:
                            scales.pop()
                    elif child.tag in ("Chord", "Rest"):
                        duration = Fraction(0)
                        if not any(c.tag in GRACE_TAGS for c in child):
                            kind = _text(child, "durationType")
                            if kind == "measure":
                                duration = Fraction(_text(child, "duration")) if _text(child, "duration") else length
                            elif kind in _DURATIONS:
                                dots = int(_text(child, "dots", "0") or 0)
                                duration = _DURATIONS[kind] * (2 - Fraction(1, 2 ** dots)) * scales[-1]
                        yield staff_index, measure_index + 1, voice_index, tick, duration, child
                        tick += duration


def iter_notes(score: ET.Element):
    """Every note of the score: (staff 1-based, measure 1-based, voice 1-based, beat in quarters from the measure start, chord, note)."""
    for staff, measure, voice, tick, _duration, element in iter_events(score):
        if element.tag == "Chord":
            for note in element.findall("Note"):
                yield staff, measure, voice, float(tick * 4), element, note


def _parts(score: ET.Element) -> list[dict]:
    """Parts with their staff numbers (1-based, score order) and instrument."""
    result, next_staff = [], 1
    for index, part in enumerate(score.findall("Part"), 1):
        staves = list(range(next_staff, next_staff + len(part.findall("Staff"))))
        next_staff += len(staves)
        instrument = part.find("Instrument")
        own = {}
        if instrument is not None:
            values = {tag: _text(instrument, tag) for tag in ("minPitchA", "maxPitchA", "minPitchP", "maxPitchP")}
            if values["minPitchA"] and values["maxPitchA"]:
                own["amateur"] = (int(values["minPitchA"]), int(values["maxPitchA"]))
            if values["minPitchP"] and values["maxPitchP"]:
                own["professional"] = (int(values["minPitchP"]), int(values["maxPitchP"]))
        result.append({"number": index, "name": (part.findtext("trackName") or "").strip() or f"Part {index}",
                       "instrument_id": instrument.get("id") if instrument is not None else None,
                       "drumset": instrument is not None and _text(instrument, "useDrumset") == "1", "staves": staves, "own": own,
                       "transpose": int(_text(instrument, "transposeChromatic") or 0) if instrument is not None else 0})
    return result


def analyse_ranges(score: ET.Element) -> dict:
    table, source = instrument_table()
    parts = _parts(score)
    by_staff = {s: p for p in parts for s in p["staves"]}
    summary = {p["number"]: {"part": p["number"], "name": p["name"], "instrument_id": p["instrument_id"], "notes": 0, "lowest": None, "highest": None,
                             "outside_professional": 0, "outside_amateur": 0} for p in parts}
    findings = []
    for p in parts:
        known = table.get(p["instrument_id"] or "", {})
        p["amateur"] = p["own"].get("amateur") or known.get("amateur")
        p["professional"] = p["own"].get("professional") or known.get("professional")
        p["skip"] = p["drumset"] or known.get("drumset", False)
        info = summary[p["number"]]
        info["range_amateur"] = [pitch_name(x) for x in p["amateur"]] if p["amateur"] else None
        info["range_professional"] = [pitch_name(x) for x in p["professional"]] if p["professional"] else None
        if p["transpose"]:
            info["transposition_semitones"] = p["transpose"]
        if p["skip"]:
            info["note"] = "drum set: not checked"
        elif not p["amateur"] and not p["professional"]:
            info["note"] = "no range known for this instrument"
    for staff, measure, voice, beat, _chord, note in iter_notes(score):
        part = by_staff.get(staff)
        if part is None or part["skip"]:
            continue
        pitch = int(_text(note, "pitch") or 0)
        tpc = _text(note, "tpc")
        info = summary[part["number"]]
        info["notes"] += 1
        if info["lowest"] is None or pitch < info["lowest"][0]:
            info["lowest"] = (pitch, pitch_name(pitch, int(tpc) if tpc else None))
        if info["highest"] is None or pitch > info["highest"][0]:
            info["highest"] = (pitch, pitch_name(pitch, int(tpc) if tpc else None))
        level = None
        professional, amateur = part["professional"], part["amateur"]
        if professional and not professional[0] <= pitch <= professional[1]:
            level = "outside_professional"
        elif amateur and not amateur[0] <= pitch <= amateur[1]:
            level = "outside_amateur"
        if level:
            info[level] += 1
            limit = professional if level == "outside_professional" else amateur
            finding = {"level": level, "part": part["number"], "part_name": part["name"], "staff": staff, "measure": measure, "voice": voice,
                       "beat": beat, "pitch": pitch_name(pitch, int(tpc) if tpc else None), "midi": pitch,
                       "direction": "too_low" if pitch < limit[0] else "too_high", "note": note}
            if part["transpose"]:
                tpc2 = _text(note, "tpc2")
                finding["written_pitch"] = pitch_name(pitch - part["transpose"], int(tpc2) if tpc2 else None)
            findings.append(finding)
    for info in summary.values():
        for key in ("lowest", "highest"):
            info[key] = info[key][1] if info[key] else None
    return {"source_of_ranges": source, "parts": list(summary.values()), "findings": findings}


def check_instrument_ranges(path: str, output: str | None = None, level: str = "amateur", overwrite: bool = False) -> dict:
    """Report notes outside the amateur/professional range of their instrument; optionally write a copy with coloured notes."""
    if level not in ("amateur", "professional"):
        raise MuseScoreError("invalid_arguments", "level must be 'amateur' or 'professional'.")
    if output is not None:
        from .scoreedit import _prepare, _finish
        source, target, tree, inner, score = _prepare(path, output, overwrite)
    else:
        source = scores.resolve_score(path)
        if source.suffix.lower() not in (".mscz", ".mscx"):
            raise MuseScoreError("unsupported_format", "check_instrument_ranges reads .mscz/.mscx files; convert other formats first (export_score).")
        tree, _inner = _read(source)
        score = tree.getroot().find("Score")
        if score is None:
            raise MuseScoreError("unsupported_format", "No <Score> content found (is this a MuseScore 4 file?).")
    result = analyse_ranges(score)
    wanted = [f for f in result["findings"] if level == "amateur" or f["level"] == "outside_professional"]
    coloured = 0
    if output is not None:
        for finding in wanted:
            note = finding["note"]
            for old in note.findall("color"):
                note.remove(old)
            r, g, b = COLORS[finding["level"]]
            element = ET.Element("color", {"r": str(r), "g": str(g), "b": str(b), "a": "255"})
            note.insert(0, element)
            coloured += 1
    listed = [{k: v for k, v in f.items() if k != "note"} for f in wanted[:MAX_LISTED]]
    report = {"source": str(source), "level": level, "source_of_ranges": result["source_of_ranges"], "parts": result["parts"],
              "findings": listed, "findings_total": len(wanted), "truncated": len(wanted) > MAX_LISTED}
    if output is not None:
        written = _finish(source, target, tree, inner, coloured_notes=coloured)
        report["output"] = written["output"]
        report["coloured_notes"] = coloured
    return report
