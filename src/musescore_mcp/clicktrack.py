"""File backend: a click track (metronome with count-in) as a WAV file, following the tempo and time signatures of a score.

The track is synthesised here (no MuseScore needed): an accented click on the first beat of every full measure, softer clicks on the
other beats and, with ``subdivide``, quiet clicks between the beats. Per measure the time signature (6/8, 9/8, 12/8 click in dotted
quarters) and the tempo marks (``Tempo`` elements: abrupt changes at their position) are used; ``follow_repeats`` plays repeats,
voltas and D.C./D.S. jumps like MuseScore. Gradual changes (rit., accel.) and tempo changes that only exist as text are **not**
followed; tempo marks are read as quarter notes per minute. ``bpm`` replaces all tempo marks with a fixed tempo. The default without any
tempo mark is 120 BPM (MuseScore's default). The score is never modified.
"""
from __future__ import annotations

import math
import struct
import wave
from fractions import Fraction
from pathlib import Path

from .errors import MuseScoreError
from .filemeta import playing_order
from .lyrics import _read_score
from .spanners import _Staff, _content_duration, _text

RATE = 44100
CLICK_SECONDS = 0.045
DEFAULT_BPM = 120.0


def _click(frequency: float, volume: float) -> bytes:
    samples = int(RATE * CLICK_SECONDS)
    return b"".join(struct.pack("<h", int(32767 * volume * math.exp(-i / (samples / 5)) * math.sin(2 * math.pi * frequency * i / RATE))) for i in range(samples))


def _tempo_marks(score) -> dict[int, list[tuple[Fraction, float]]]:
    """Written measure index (0-based) -> [(position in quarters, quarter notes per minute)] from all staves."""
    marks: dict[int, dict[Fraction, float]] = {}
    for staff_element in score.findall("Staff"):
        staff = _Staff(staff_element)
        for index, measure in enumerate(staff.measures):
            for voice in measure.findall("voice"):
                tick, scales = Fraction(0), [Fraction(1)]
                for child in voice:
                    if child.tag == "location" and _text(child, "fractions"):
                        tick += Fraction(_text(child, "fractions"))
                    elif child.tag == "Tuplet":
                        scales.append(scales[-1] * Fraction(int(_text(child, "normalNotes") or 1), int(_text(child, "actualNotes") or 1)))
                    elif child.tag == "endTuplet":
                        if len(scales) > 1:
                            scales.pop()
                    elif child.tag == "Tempo" and _text(child, "tempo"):
                        marks.setdefault(index, {})[tick * 4] = float(_text(child, "tempo")) * 60
                    elif child.tag in ("Chord", "Rest"):
                        if not any(c.tag.startswith(("grace", "acciaccatura", "appoggiatura")) for c in child):
                            tick += _content_duration(child, scales[-1], staff.lengths[index])
    return {index: sorted(items.items()) for index, items in marks.items()}


def _signatures(staff: _Staff) -> list[tuple[int, int]]:
    result, current = [], (4, 4)
    for measure in staff.measures:
        for voice in measure.findall("voice"):
            for sig in voice.findall("TimeSig"):
                if _text(sig, "sigN") and _text(sig, "sigD"):
                    current = (int(_text(sig, "sigN")), int(_text(sig, "sigD")))
        result.append(current)
    return result


def create_click_track(path: str, output: str, count_in: int = 1, bpm: float | None = None, subdivide: bool = False, follow_repeats: bool = True,
                       measure_from: int = 1, measure_to: int | None = None, overwrite: bool = False) -> dict:
    target = Path(output)
    if not target.is_absolute() or target.suffix.lower() != ".wav":
        raise MuseScoreError("invalid_arguments", "output must be an absolute path ending in .wav.")
    if not target.parent.is_dir():
        raise MuseScoreError("invalid_arguments", f"Output directory does not exist: {target.parent}")
    if target.exists() and not overwrite:
        raise MuseScoreError("file_exists", f"Output exists: {target}; pass overwrite=true to replace it.", path=str(target))
    if not 0 <= count_in <= 8:
        raise MuseScoreError("invalid_arguments", "count_in must be 0..8 measures.")
    if bpm is not None and not 20 <= bpm <= 400:
        raise MuseScoreError("invalid_arguments", "bpm must be 20..400 (quarter notes per minute).")
    source, score = _read_score(path)
    first = _Staff(score.findall("Staff")[0])
    count = len(first.measures)
    measure_to = min(measure_to or count, count)
    if not 1 <= measure_from <= measure_to:
        raise MuseScoreError("invalid_arguments", f"measure_from must be 1..{measure_to}.")
    signatures = _signatures(first)
    marks = _tempo_marks(score)
    order = playing_order([m for m in score.findall("Staff")[0].findall("Measure")]) if follow_repeats else list(range(count))
    if not follow_repeats or measure_from > 1 or measure_to < count:
        order = [i for i in order if measure_from - 1 <= i < measure_to]
    if not order:
        raise MuseScoreError("invalid_arguments", "No measures to play in that range.")
    current = bpm or next((v for index in range(0, order[0] + 1) for p, v in marks.get(index, []) if index < order[0] or p <= 0), DEFAULT_BPM)
    if bpm is None:
        earlier = [v for index in range(order[0]) for _p, v in marks.get(index, [])]
        current = earlier[-1] if earlier else DEFAULT_BPM
    sounds = {"accent": _click(1700, 0.9), "beat": _click(1100, 0.65), "sub": _click(800, 0.3)}
    clicks: list[tuple[float, str]] = []
    time = 0.0
    played = [None] * count_in + order                                     # None = count-in measure
    first_tempo = current
    for turn, measure in enumerate(played):
        index = order[0] if measure is None else measure
        numerator, denominator = signatures[index]
        beat = Fraction(6, 4) if denominator == 8 and numerator % 3 == 0 and numerator >= 6 else Fraction(4, denominator)
        length = first.lengths[index] * 4 if measure is not None else Fraction(numerator * 4, denominator)
        full = length == Fraction(numerator * 4, denominator)
        tempo_list = [] if measure is None else marks.get(index, [])
        if measure is None and bpm is None:
            current = first_tempo if turn else current
        position = Fraction(0)
        first_beat = True
        while position < length:
            if bpm is None:
                for p, v in tempo_list:
                    if p <= position:
                        current = v
            speed = bpm or current
            span = min(beat, length - position)
            clicks.append((time, "accent" if first_beat and full else "beat"))
            if subdivide and span >= beat:
                clicks.append((time + float(span) * 60 / speed / 2, "sub"))
            time += float(span) * 60 / speed
            position += span
            first_beat = False
    total = time + 0.6
    buffer = bytearray(int(total * RATE) * 2)
    for at, kind in clicks:
        data = sounds[kind]
        start = int(at * RATE) * 2
        buffer[start:start + len(data)] = data
    with wave.open(str(target), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(bytes(buffer))
    return {"source": str(source), "output": str(target), "measures_played": len(order), "count_in_measures": count_in, "clicks": len(clicks),
            "duration_seconds": round(total, 2), "start_tempo_bpm": round(first_tempo), "fixed_tempo": bpm is not None,
            "tempo_marks_used": sum(len(v) for v in marks.values()) if bpm is None else 0, "follow_repeats": follow_repeats,
            "note": "Gradual tempo changes (rit., accel.) and tempo texts without a tempo mark are not followed; a count-in uses the start tempo."}
