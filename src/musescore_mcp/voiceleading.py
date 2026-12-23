"""File backend: voice-leading check (parallel fifths/octaves, crossing, spacing, leaps) and the shared MusicXML line reader.

The score is read through a MusicXML export (the source is never modified). Every staff and voice of every part is one *line*;
where a line has chords, its highest note is used. Pitches are sounding pitches (transposing instruments are corrected).
The checks are the classic textbook rules for orientation, not a verdict: a modern or a keyboard texture breaks them on purpose.
"""
from __future__ import annotations

import bisect
import tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from . import scores
from .analysis import STEPS
from .errors import MuseScoreError
from .ranges import pitch_name

MAX_LINES = 8
CHECKS = ("parallel_fifths", "parallel_octaves", "hidden", "crossing", "spacing", "leaps")
SEVERITY = {"parallel_fifths": "error", "parallel_octaves": "error", "hidden": "info", "crossing": "warning", "spacing": "info", "leaps": "info"}


def _midi(pitch: ET.Element) -> int:
    return (int(pitch.findtext("octave")) + 1) * 12 + STEPS[pitch.findtext("step")] + int(float(pitch.findtext("alter") or 0))


def read_lines(xml_path: Path, parts: list[int] | None = None) -> dict:
    """Lines, all pitched notes and measure layout of a MusicXML file.

    Returns ``{"lines": [...], "notes": [(measure, onset, duration, midi)], "lengths": {measure: quarters}, "starts": [abs start per measure],
    "fifths": key signature of the first measure or None}``; a line is ``{"label", "segments": [[start, end, midi]], "mean"}`` with
    absolute quarter-note positions, tied notes merged.
    """
    root = ET.parse(xml_path).getroot()
    names = {p.get("id"): (p.findtext("part-name") or "").strip() for p in root.findall("part-list/score-part")}
    raw: list[tuple] = []  # (part, staff, voice, measure, onset, duration, midi, tie_stop)
    lengths: dict[int, Fraction] = {}
    fifths = None
    for pno, part in enumerate(root.findall("part"), 1):
        if parts and pno not in parts:
            continue
        divisions, transpose, beats, beat_type = Fraction(1), 0, 4, 4
        for mno, measure in enumerate(part.findall("measure"), 1):
            position = last_onset = longest = Fraction(0)
            for child in measure:
                if child.tag == "attributes":
                    if child.findtext("divisions"):
                        divisions = Fraction(child.findtext("divisions"))
                    if child.find("time") is not None:
                        beats, beat_type = int(child.findtext("time/beats") or 4), int(child.findtext("time/beat-type") or 4)
                    if child.find("key") is not None and fifths is None:
                        fifths = int(child.findtext("key/fifths") or 0)
                    if child.find("transpose") is not None:
                        transpose = int(child.findtext("transpose/chromatic") or 0) + 12 * int(child.findtext("transpose/octave-change") or 0)
                elif child.tag == "note":
                    duration = Fraction(child.findtext("duration") or 0) / divisions
                    is_chord = child.find("chord") is not None
                    onset = last_onset if is_chord else position
                    if child.find("grace") is None and child.find("pitch") is not None:
                        stop = any(t.get("type") == "stop" for t in child.findall("tie"))
                        raw.append((pno, int(child.findtext("staff") or 1), child.findtext("voice") or "1", mno, onset, duration,
                                    _midi(child.find("pitch")) + transpose, stop))
                    if not is_chord and child.find("grace") is None:
                        last_onset = position
                        position += duration
                        longest = max(longest, position)
                elif child.tag == "backup":
                    position -= Fraction(child.findtext("duration") or 0) / divisions
                elif child.tag == "forward":
                    position += Fraction(child.findtext("duration") or 0) / divisions
                    longest = max(longest, position)
            lengths[mno] = max(lengths.get(mno, Fraction(0)), longest if longest else Fraction(beats * 4, beat_type))
    if not lengths:
        raise MuseScoreError("unsupported_format", "No measures found in the score.")
    starts, total = [], Fraction(0)
    for number in range(1, max(lengths) + 1):
        starts.append(total)
        total += lengths.get(number, Fraction(0))
    grouped: dict[tuple, dict] = {}
    for pno, staff, voice, mno, onset, duration, midi, stop in raw:
        start = starts[mno - 1] + onset
        slot = grouped.setdefault((pno, staff, voice), {})
        # one note per start (the highest of a chord); a tied continuation extends the previous note of the line
        note = slot.get(start)
        if note is None or midi > note[2]:
            slot[start] = [start, start + duration, midi, stop]
    part_names = {pno: names.get(f"P{pno}") or f"Part {pno}" for pno in {k[0] for k in grouped}}
    for pno, part in enumerate(root.findall("part"), 1):
        if pno in part_names:
            part_names[pno] = names.get(part.get("id")) or part_names[pno]
    staves_per_part: dict[int, set] = {}
    voices_per_staff: dict[tuple, set] = {}
    for pno, staff, voice in grouped:
        staves_per_part.setdefault(pno, set()).add(staff)
        voices_per_staff.setdefault((pno, staff), set()).add(voice)
    lines = []
    for key in sorted(grouped):
        pno, staff, voice = key
        segments: list[list] = []
        for start in sorted(grouped[key]):
            seg = grouped[key][start]
            if seg[3] and segments and segments[-1][1] == seg[0] and segments[-1][2] == seg[2]:
                segments[-1][1] = seg[1]
            else:
                segments.append([seg[0], seg[1], seg[2]])
        label = part_names[pno]
        if len(staves_per_part[pno]) > 1:
            label += f" staff {staff}"
        if len(voices_per_staff[(pno, staff)]) > 1:
            label += f" voice {voice}"
        lines.append({"label": label, "segments": segments, "mean": sum(s[2] for s in segments) / len(segments), "order": len(lines)})
    notes = [(mno, onset, duration, midi) for _p, _s, _v, mno, onset, duration, midi, _st in raw]
    return {"lines": lines, "notes": notes, "lengths": lengths, "starts": starts, "fifths": fifths}


def _where(starts: list[Fraction], time: Fraction) -> tuple[int, float]:
    index = max(bisect.bisect_right(starts, time) - 1, 0)
    return index + 1, float(time - starts[index])


def _sounding(line: dict, index: list[Fraction], time: Fraction):
    i = bisect.bisect_right(index, time) - 1
    if i >= 0 and line["segments"][i][0] <= time < line["segments"][i][1]:
        return line["segments"][i][2]
    return None


def check_voice_leading(path: str, parts: list[int] | None = None, measure_from: int = 1, measure_to: int | None = None,
                        checks: list[str] | None = None, max_issues: int = 200) -> dict:
    """Textbook voice-leading checks between all pairs of lines; see the module docstring."""
    wanted = list(checks) if checks else list(CHECKS)
    bad = [c for c in wanted if c not in CHECKS]
    if bad:
        raise MuseScoreError("invalid_arguments", f"Unknown check(s) {bad}; use {list(CHECKS)}.")
    source = scores.resolve_score(path)
    with tempfile.TemporaryDirectory(prefix="ms-voice-") as tmp:
        xml_path = Path(tmp) / "voices.musicxml"
        scores.export_score(str(source), str(xml_path))
        data = read_lines(xml_path, parts)
    last = max(data["lengths"])
    measure_to = min(measure_to or last, last)
    if measure_from < 1 or measure_from > measure_to:
        raise MuseScoreError("invalid_arguments", f"measure_from must be 1..{measure_to}.")
    lines = sorted(data["lines"], key=lambda line: -line["mean"])
    if len(lines) < 2:
        raise MuseScoreError("invalid_arguments", "At least two pitched lines are needed (found %d)." % len(lines))
    if len(lines) > MAX_LINES:
        raise MuseScoreError("invalid_arguments", f"{len(lines)} lines found; select at most {MAX_LINES} with `parts`.")
    starts = data["starts"]
    low, high = starts[measure_from - 1], starts[measure_to - 1] + data["lengths"][measure_to]
    indexes = [[s[0] for s in line["segments"]] for line in lines]
    issues: list[dict] = []

    def add(kind: str, time: Fraction, who: str, detail: str) -> None:
        measure, beat = _where(starts, time)
        issues.append({"measure": measure, "beat": round(beat, 3), "kind": kind, "severity": SEVERITY[kind], "lines": who, "detail": detail})

    def name(p: int) -> str:
        return pitch_name(p)

    outer = (0, len(lines) - 1)
    for i in range(len(lines)):
        for j in range(i + 1, len(lines)):
            upper, lower = lines[i], lines[j]
            times = sorted({s[0] for s in upper["segments"]} | {s[0] for s in lower["segments"]})
            who = f"{upper['label']} / {lower['label']}"
            previous = None
            crossing_open = spacing_open = False
            for t in times:
                if t < low or t >= high:
                    previous = None
                    continue
                pa, pb = _sounding(upper, indexes[i], t), _sounding(lower, indexes[j], t)
                if pa is None or pb is None:
                    previous = None
                    crossing_open = spacing_open = False
                    continue
                if "crossing" in wanted:
                    # score order counts: the line written first (higher in the score) must not sound below a later one
                    first, second = (upper, lower) if upper["order"] < lower["order"] else (lower, upper)
                    pf, ps = (pa, pb) if first is upper else (pb, pa)
                    if pf < ps and not crossing_open:
                        add("crossing", t, who, f"{first['label']} {name(pf)} lies below {second['label']} {name(ps)}")
                    crossing_open = pf < ps
                if "spacing" in wanted and len(lines) >= 3 and j == i + 1 and j < len(lines) - 1:
                    if pa - pb > 12 and not spacing_open:
                        add("spacing", t, who, f"{pa - pb} semitones between {name(pa)} and {name(pb)} (more than an octave)")
                    spacing_open = pa - pb > 12
                if previous is not None:
                    a0, b0 = previous
                    da, db = pa - a0, pb - b0
                    if da and db and (da > 0) == (db > 0):
                        i0, i1 = (a0 - b0) % 12, (pa - pb) % 12
                        text = f"{name(a0)}/{name(b0)} -> {name(pa)}/{name(pb)}"
                        if i0 == i1 == 7 and "parallel_fifths" in wanted:
                            add("parallel_fifths", t, who, text)
                        elif i0 == i1 == 0 and "parallel_octaves" in wanted:
                            add("parallel_octaves", t, who, text)
                        elif (i, j) == outer and "hidden" in wanted and i1 in (0, 7) and i0 != i1 and abs(da) > 2:
                            add("hidden", t, who, f"{text}: {'octave' if i1 == 0 else 'fifth'} reached in similar motion with a leap in the upper line")
                previous = (pa, pb)
    if "leaps" in wanted:
        for line in lines:
            for before, after in zip(line["segments"], line["segments"][1:]):
                if after[0] == before[1] and abs(after[2] - before[2]) > 12 and low <= after[0] < high:
                    add("leaps", after[0], line["label"], f"leap of {abs(after[2] - before[2])} semitones {name(before[2])} -> {name(after[2])}")
    issues.sort(key=lambda e: (e["measure"], e["beat"], e["kind"]))
    counts: dict[str, int] = {}
    for issue in issues:
        counts[issue["kind"]] = counts.get(issue["kind"], 0) + 1
    return {"source": str(source), "measure_from": measure_from, "measure_to": measure_to,
            "lines": [{"label": line["label"], "mean_pitch": name(round(line["mean"]))} for line in lines],
            "checks": wanted, "counts": counts, "total": len(issues), "issues": issues[:max_issues], "truncated": len(issues) > max_issues,
            "note": "Textbook rules for orientation. Lines are ranked by mean pitch; with chords in a line the highest note is used; pitches are sounding pitches. "
                    "Parallels count only where both lines move in the same direction between two attacks."}
