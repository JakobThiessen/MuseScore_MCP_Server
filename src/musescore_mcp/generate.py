"""Create a new score from a structured specification (MusicXML is generated, MuseScore converts it)."""
from __future__ import annotations

import re
import tempfile
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import escape

from . import scores
from .errors import MuseScoreError

DIVISIONS = 8  # per quarter note: allows 32nd notes and dotted 16ths
DURATIONS = {"whole": Fraction(4), "half": Fraction(2), "quarter": Fraction(1), "eighth": Fraction(1, 2),
             "16th": Fraction(1, 4), "32nd": Fraction(1, 8)}
CLEFS = {"treble": ("G", 2), "bass": ("F", 4), "alto": ("C", 3), "tenor": ("C", 4)}
KINDS = {"": "major", "m": "minor", "7": "dominant", "maj7": "major-seventh", "m7": "minor-seventh", "dim": "diminished",
         "aug": "augmented", "sus4": "suspended-fourth", "sus2": "suspended-second"}
PITCH = re.compile(r"^([A-G])(##|bb|#|b)?(-?[0-9])$")
CHORD = re.compile(r"^([A-G])(##|bb|#|b)?(maj7|m7|dim|aug|sus4|sus2|m|7)?$")
ALTER = {"": 0, "#": 1, "##": 2, "b": -1, "bb": -2, None: 0}
MAX_PARTS, MAX_MEASURES, MAX_EVENTS = 16, 500, 64


def _fail(message: str, **details) -> MuseScoreError:
    return MuseScoreError("invalid_arguments", message, **details)


def _length(event: dict, where: str) -> Fraction:
    duration = event.get("duration")
    if duration not in DURATIONS:
        raise _fail(f"{where}: duration must be one of {list(DURATIONS)}.")
    dots = event.get("dots", 0)
    if dots not in (0, 1, 2):
        raise _fail(f"{where}: dots must be 0, 1 or 2.")
    base = DURATIONS[duration]
    total = base
    for index in range(1, dots + 1):
        total += base / (2 ** index)
    if (total * DIVISIONS).denominator != 1:
        raise _fail(f"{where}: duration is too short for this dot count.")
    return total


def _pitch_xml(text: str, where: str) -> str:
    match = PITCH.match(text or "")
    if not match:
        raise _fail(f"{where}: invalid pitch '{text}' (examples: C4, F#5, Bb3).")
    step, accidental, octave = match.groups()
    alter = ALTER[accidental or ""]
    return (f"<pitch><step>{step}</step>" + (f"<alter>{alter}</alter>" if alter else "") + f"<octave>{octave}</octave></pitch>")


def _harmony_xml(text: str, where: str) -> str:
    match = CHORD.match(text or "")
    if not match:
        raise _fail(f"{where}: unsupported chord symbol '{text}' (supported suffixes: m, 7, maj7, m7, dim, aug, sus4, sus2).")
    step, accidental, kind = match.groups()
    alter = ALTER[accidental or ""]
    return (f"<harmony><root><root-step>{step}</root-step>" + (f"<root-alter>{alter}</root-alter>" if alter else "") +
            f"</root><kind>{KINDS[kind or '']}</kind></harmony>")


def build_musicxml(spec: dict) -> str:
    """Validate ``spec`` and return MusicXML. Raises ``invalid_arguments`` with the offending position."""
    parts = spec.get("parts")
    if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_PARTS:
        raise _fail(f"parts must contain 1..{MAX_PARTS} entries.")
    beats, beat_type = spec.get("beats", 4), spec.get("beat_type", 4)
    if not (isinstance(beats, int) and 1 <= beats <= 32 and beat_type in (1, 2, 4, 8, 16)):
        raise _fail("beats must be 1..32 and beat_type one of 1, 2, 4, 8, 16.")
    fifths = spec.get("key_fifths", 0)
    if not (isinstance(fifths, int) and -7 <= fifths <= 7):
        raise _fail("key_fifths must be -7 (flats) .. 7 (sharps).")
    tempo = spec.get("tempo_bpm")
    if tempo is not None and not 20 <= tempo <= 400:
        raise _fail("tempo_bpm must be 20..400.")
    changes: dict[int, dict] = {}
    for change in spec.get("changes") or []:
        at_measure = change.get("measure")
        if not isinstance(at_measure, int) or at_measure < 2 or at_measure in changes:
            raise _fail("changes: each entry needs a unique 'measure' >= 2 (measure 1 uses the score-level settings).")
        if not any(k in change for k in ("tempo_bpm", "beats", "beat_type", "key_fifths")):
            raise _fail(f"changes[measure {at_measure}]: give tempo_bpm, beats/beat_type or key_fifths.")
        if ("beats" in change) != ("beat_type" in change):
            raise _fail(f"changes[measure {at_measure}]: beats and beat_type must be given together.")
        if "tempo_bpm" in change and not 20 <= change["tempo_bpm"] <= 400:
            raise _fail("tempo_bpm must be 20..400.")
        if "key_fifths" in change and not -7 <= change["key_fifths"] <= 7:
            raise _fail("key_fifths must be -7..7.")
        changes[at_measure] = change
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">',
           '<score-partwise version="3.1">']
    if spec.get("title"):
        out.append(f"<work><work-title>{escape(str(spec['title']))}</work-title></work>")
    creators = "".join(f'<creator type="{kind}">{escape(str(spec[key]))}</creator>' for key, kind in (("composer", "composer"), ("lyricist", "lyricist")) if spec.get(key))
    if creators:
        out.append(f"<identification>{creators}</identification>")
    out.append("<part-list>" + "".join(f'<score-part id="P{i + 1}"><part-name>{escape(str(p.get("name") or f"Part {i + 1}"))}</part-name></score-part>' for i, p in enumerate(parts)) + "</part-list>")
    for index, part in enumerate(parts):
        label = f"parts[{index}]"
        measures = part.get("measures")
        if not isinstance(measures, list) or not 1 <= len(measures) <= MAX_MEASURES:
            raise _fail(f"{label}.measures must contain 1..{MAX_MEASURES} measures.")
        clef = part.get("clef", "treble")
        if clef not in CLEFS:
            raise _fail(f"{label}.clef must be one of {list(CLEFS)}.")
        sign, line = CLEFS[clef]
        out.append(f'<part id="P{index + 1}">')
        cur_beats, cur_type = beats, beat_type
        expected = Fraction(cur_beats * 4, cur_type)
        for number, events in enumerate(measures, start=1):
            where = f"{label}.measures[{number - 1}]"
            if not isinstance(events, list) or not 1 <= len(events) <= MAX_EVENTS:
                raise _fail(f"{where} must contain 1..{MAX_EVENTS} events.")
            out.append(f'<measure number="{number}">')
            change = changes.get(number)
            if change:
                bits = ""
                if "key_fifths" in change:
                    bits += f"<key><fifths>{change['key_fifths']}</fifths></key>"
                if "beats" in change:
                    cur_beats, cur_type = change["beats"], change["beat_type"]
                    expected = Fraction(cur_beats * 4, cur_type)
                    bits += f"<time><beats>{cur_beats}</beats><beat-type>{cur_type}</beat-type></time>"
                if bits:
                    out.append(f"<attributes>{bits}</attributes>")
                if "tempo_bpm" in change and index == 0:
                    out.append(f'<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>{change["tempo_bpm"]}</per-minute></metronome></direction-type><sound tempo="{change["tempo_bpm"]}"/></direction>')
            if number == 1:
                out.append(f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>{fifths}</fifths></key>"
                           f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time><clef><sign>{sign}</sign><line>{line}</line></clef></attributes>")
                if tempo and index == 0:
                    out.append(f'<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>{tempo}</per-minute></metronome></direction-type><sound tempo="{tempo}"/></direction>')
            total = Fraction(0)
            for position, event in enumerate(events):
                at = f"{where}[{position}]"
                if not isinstance(event, dict):
                    raise _fail(f"{at} must be an object.")
                length = _length(event, at)
                total += length
                duration = int(length * DIVISIONS)
                if event.get("chord"):
                    out.append(_harmony_xml(event["chord"], at))
                pitches = event.get("pitches") or ([event["pitch"]] if event.get("pitch") else [])
                if event.get("rest") or not pitches:
                    if pitches:
                        raise _fail(f"{at}: a rest cannot have pitches.")
                    if not event.get("rest"):
                        raise _fail(f"{at}: needs 'pitch', 'pitches' or 'rest': true.")
                    out.append(f"<note><rest/><duration>{duration}</duration><type>{event['duration']}</type>" + "<dot/>" * event.get("dots", 0) + "</note>")
                    continue
                if len(pitches) > 8:
                    raise _fail(f"{at}: at most 8 pitches per chord.")
                for chord_index, pitch in enumerate(pitches):
                    lyric = ""
                    if event.get("lyric") and chord_index == 0:
                        lyric = f"<lyric><syllable>single</syllable><text>{escape(str(event['lyric']))}</text></lyric>"
                    out.append("<note>" + ("<chord/>" if chord_index else "") + _pitch_xml(pitch, at) +
                               f"<duration>{duration}</duration><type>{event['duration']}</type>" + "<dot/>" * event.get("dots", 0) + lyric + "</note>")
            if total != expected:
                raise MuseScoreError("measure_length_mismatch", f"{where} lasts {float(total)} quarter notes, expected {float(expected)} "
                                     f"for {cur_beats}/{cur_type}.", part=index, measure=number)
            out.append("</measure>")
        out.append("</part>")
    out.append("</score-partwise>")
    return "\n".join(out)


def create_score(spec: dict, output: str, overwrite: bool = False) -> dict:
    """Create a score file (format from the extension of ``output``) from a structured specification."""
    xml = build_musicxml(spec)
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-") as directory:
        source = Path(directory) / "spec.musicxml"
        source.write_text(xml, encoding="utf-8")
        exported = scores.export_score(str(source), output, overwrite=overwrite)
    return {"files": exported["files"], "format": exported["format"], "parts": len(spec["parts"]),
            "measures": max(len(p["measures"]) for p in spec["parts"])}
