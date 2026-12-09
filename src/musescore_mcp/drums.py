"""Drum charts: a step-grid pattern (x = hit, . = rest) becomes a percussion part (MusicXML, converted by MuseScore)."""
from __future__ import annotations

import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from . import scores
from .errors import MuseScoreError

# name -> (General MIDI percussion number, display step, display octave, notehead, voice: 1 hands / 2 feet)
DRUMS = {
    "kick": (36, "F", 4, None, 2), "pedal_hihat": (44, "D", 4, "x", 2),
    "snare": (38, "C", 5, None, 1), "side_stick": (37, "C", 5, "x", 1), "clap": (39, "D", 5, "x", 1),
    "hihat": (42, "G", 5, "x", 1), "hihat_open": (46, "G", 5, "circle-x", 1),
    "crash": (49, "A", 5, "x", 1), "ride": (51, "F", 5, "x", 1), "ride_bell": (53, "F", 5, "diamond", 1),
    "tom_high": (50, "E", 5, None, 1), "tom_mid": (47, "D", 5, None, 1), "tom_low": (45, "A", 4, None, 1), "floor_tom": (41, "G", 4, None, 1),
    "cowbell": (56, "E", 5, "triangle", 1),
}
STEP_NAMES = {1: "16th", 2: "eighth", 4: "quarter", 8: "half", 16: "whole"}
DIVISIONS = 4  # per quarter note: one step = one 16th = 1 division


def _fail(message: str, **details) -> MuseScoreError:
    return MuseScoreError("invalid_arguments", message, **details)


def _fill(length: int, start: int) -> list[int]:
    """Split a gap of ``length`` steps starting at step ``start`` into aligned power-of-two pieces (1, 2, 4, 8, 16)."""
    pieces = []
    while length > 0:
        size = max(s for s in STEP_NAMES if s <= length and start % s == 0 and s <= 16)
        pieces.append(size)
        start += size
        length -= size
    return pieces


def build_musicxml(spec: dict) -> str:
    pattern = spec.get("pattern")
    if not isinstance(pattern, dict) or not pattern:
        raise _fail("pattern must map drum names to step strings, e.g. {\"kick\": \"x...x...x...x...\"}.", drums=sorted(DRUMS))
    beats = spec.get("beats", 4)
    steps = beats * 4
    if not (isinstance(beats, int) and 1 <= beats <= 8):
        raise _fail("beats must be 1..8 (the beat is a quarter note; one step is a 16th).")
    bars = spec.get("bars", 1)
    if not (isinstance(bars, int) and 1 <= bars <= 64):
        raise _fail("bars must be 1..64.")
    tempo = spec.get("tempo_bpm")
    if tempo is not None and not 20 <= tempo <= 400:
        raise _fail("tempo_bpm must be 20..400.")
    cleaned: dict[str, str] = {}
    for name, text in pattern.items():
        if name not in DRUMS:
            raise _fail(f"Unknown drum '{name}'.", drums=sorted(DRUMS))
        text = str(text).replace(" ", "").replace("|", "")
        if len(text) != steps or set(text) - set("x."):
            raise _fail(f"pattern['{name}'] needs exactly {steps} characters of 'x' and '.' (16th grid, {beats}/4); got {len(text)}.")
        cleaned[name] = text
    used = sorted(cleaned, key=lambda n: (DRUMS[n][4], DRUMS[n][1]))
    ids = {name: f"P1-I{index + 1}" for index, name in enumerate(used)}
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">',
           '<score-partwise version="3.1">']
    if spec.get("title"):
        out.append(f"<work><work-title>{escape(str(spec['title']))}</work-title></work>")
    instruments = "".join(f'<score-instrument id="{ids[n]}"><instrument-name>{n.replace("_", " ")}</instrument-name></score-instrument>' for n in used)
    midi = "".join(f'<midi-instrument id="{ids[n]}"><midi-channel>10</midi-channel><midi-unpitched>{DRUMS[n][0] + 1}</midi-unpitched></midi-instrument>' for n in used)
    out.append(f'<part-list><score-part id="P1"><part-name>Drum Set</part-name>{instruments}{midi}</score-part></part-list>')
    out.append('<part id="P1">')
    for bar in range(1, bars + 1):
        out.append(f'<measure number="{bar}">')
        if bar == 1:
            out.append(f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>0</fifths></key><time><beats>{beats}</beats><beat-type>4</beat-type></time>"
                       '<clef><sign>percussion</sign><line>2</line></clef></attributes>')
            if tempo:
                out.append(f'<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>{tempo}</per-minute></metronome></direction-type><sound tempo="{tempo}"/></direction>')
        for voice in (1, 2):
            names = [n for n in used if DRUMS[n][4] == voice]
            if not names:
                continue
            if voice == 2 and any(DRUMS[n][4] == 1 for n in used):
                out.append(f"<backup><duration>{steps * 1}</duration></backup>")
            onsets = sorted({i for n in names for i, c in enumerate(cleaned[n]) if c == "x"})
            position = 0
            events: list[tuple] = []
            for k, onset in enumerate(onsets):
                if onset > position:
                    events += [("rest", s, None) for s in _fill(onset - position, position)]
                nxt = onsets[k + 1] if k + 1 < len(onsets) else steps
                size = _fill(nxt - onset, onset)[0]
                events.append(("note", size, [n for n in names if cleaned[n][onset] == "x"]))
                position = onset + size
                if position < nxt:
                    events += [("rest", s, None) for s in _fill(nxt - position, position)]
                    position = nxt
            if position < steps:
                events += [("rest", s, None) for s in _fill(steps - position, position)]
            for kind, size, drums in events:
                if kind == "rest":
                    out.append(f"<note><rest/><duration>{size}</duration><voice>{voice}</voice><type>{STEP_NAMES[size]}</type></note>")
                    continue
                for index, name in enumerate(drums):
                    _midi, step, octave, head, _v = DRUMS[name]
                    out.append("<note>" + ("<chord/>" if index else "") + f"<unpitched><display-step>{step}</display-step><display-octave>{octave}</display-octave></unpitched>"
                               f'<duration>{size}</duration><instrument id="{ids[name]}"/><voice>{voice}</voice><type>{STEP_NAMES[size]}</type>'
                               f"<stem>{'up' if voice == 1 else 'down'}</stem>" + (f"<notehead>{head}</notehead>" if head else "") + "</note>")
        out.append("</measure>")
    out.append("</part></score-partwise>")
    return "\n".join(out)


def create_drum_chart(spec: dict, output: str, overwrite: bool = False) -> dict:
    xml = build_musicxml(spec)
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-") as directory:
        source = Path(directory) / "drums.musicxml"
        source.write_text(xml, encoding="utf-8")
        exported = scores.export_score(str(source), output, overwrite=overwrite)
    hits = sum(c == "x" for t in spec["pattern"].values() for c in str(t).replace(" ", "").replace("|", "")) * spec.get("bars", 1)
    return {"files": exported["files"], "format": exported["format"], "bars": spec.get("bars", 1), "hits": hits, "drums": sorted(spec["pattern"])}
