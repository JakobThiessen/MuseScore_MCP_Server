"""File backend: proofreading report for a score (read-only).

Checks (each can be chosen with ``checks``):

- ``metadata``: no title, no tempo mark at the start.
- ``measure_length``: voice 1 shorter or longer than its measure, other voices longer; irregular measure lengths inside the piece.
- ``range``: notes outside the amateur (warning) or professional (error) range of the instrument (see :mod:`ranges`).
- ``dynamics``: a pitched part starts without a dynamic marking.
- ``articulation``: parts with the same rhythm in a measure but different articulations on the same notes.
- ``voice_leading``: parallel fifths and octaves (similar motion) between vocal lines; ``voice_leading_parts="all"`` checks every monophonic line.
- ``leaps``: leaps larger than an octave in vocal lines.
- ``spelling``: double sharps and double flats.
- ``empty_parts``: parts without any note.
- ``melisma_slurs``: several notes on one syllable (lyric on the first note, none on the following non-tied notes) without a slur over all of them.
- ``syncopation``: in 4/4 and 2/2 a note that starts after the measure start and sounds across the middle of the measure (should be split with a tie).

Measures are 1-based in score order (a pickup is measure 1), beats in quarter notes from the start of the measure.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from fractions import Fraction

from . import ranges, scores
from .errors import MuseScoreError
from .spanners import _Staff, _read, _text

CHECKS = ("metadata", "measure_length", "range", "dynamics", "articulation", "voice_leading", "leaps", "spelling", "empty_parts", "melisma_slurs", "syncopation")
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
VOCAL_GROUPS = {"vocals", "voices"}
MAX_FINDINGS = 1000
INTERVAL_NAMES = {0: "octaves/unisons", 7: "fifths"}


def _articulations(chord: ET.Element) -> frozenset[str]:
    names = set()
    for art in chord.findall("Articulation"):
        subtype = _text(art, "subtype") or ""
        for suffix in ("Above", "Below"):
            if subtype.endswith(suffix):
                subtype = subtype[: -len(suffix)]
        if subtype.startswith("artic"):
            subtype = subtype[5:]
        names.add(subtype[:1].lower() + subtype[1:])
    return frozenset(names)


class _Proofreader:
    def __init__(self, score: ET.Element, checks: set[str], vocal_only: bool):
        self.score = score
        self.checks = checks
        self.vocal_only = vocal_only
        self.findings: list[dict] = []
        self.parts = ranges._parts(score)
        self.table, _ = ranges.instrument_table()
        self.by_staff = {s: p for p in self.parts for s in p["staves"]}
        staves = score.findall("Staff")
        self.staff_objects = [_Staff(s) for s in staves]
        first = self.staff_objects[0]
        self.starts = [Fraction(0)]
        for length in first.lengths:
            self.starts.append(self.starts[-1] + length)
        self.events = list(ranges.iter_events(score))

    def add(self, check: str, severity: str, message: str, part: dict | None = None, measure: int | None = None, beat: Fraction | None = None, **extra):
        item = {"check": check, "severity": severity, "message": message}
        if part is not None:
            item["part"], item["part_name"] = part["number"], part["name"]
        if measure is not None:
            item["measure"] = measure
        if beat is not None:
            item["beat"] = float(beat * 4)
        item.update(extra)
        self.findings.append(item)

    def is_vocal(self, part: dict) -> bool:
        group = (self.table.get(part["instrument_id"] or "") or {}).get("group")
        return group in VOCAL_GROUPS

    def pitched(self, part: dict) -> bool:
        known = self.table.get(part["instrument_id"] or "") or {}
        return not (part["drumset"] or known.get("drumset"))

    # ---- checks
    def metadata(self):
        title = next((m.text for m in self.score.findall("metaTag") if m.get("name") == "workTitle"), None)
        if not (title or "").strip():
            self.add("metadata", "info", "The score has no title (set_metadata or live_set_metadata).")
        first = self.score.findall("Staff")[0].find("Measure")
        if first is None or first.find(".//Tempo") is None:
            self.add("metadata", "info", "No tempo mark at the start (set_tempo); playback uses 120 BPM.", measure=1)

    def measure_length(self):
        sums: dict[tuple[int, int, int], Fraction] = {}
        for staff, measure, voice, start, duration, _element in self.events:
            key = (staff, measure, voice)
            sums[key] = max(sums.get(key, Fraction(0)), start + duration)
        for (staff, measure, voice), total in sorted(sums.items()):
            length = self.staff_objects[staff - 1].lengths[measure - 1]
            part = self.by_staff.get(staff)
            if total > length:
                self.add("measure_length", "error", f"Voice {voice} lasts {float(total * 4):g} quarters, the measure only {float(length * 4):g}.",
                         part, measure, staff=staff, voice=voice)
            elif voice == 1 and total < length:
                self.add("measure_length", "warning", f"Voice 1 fills {float(total * 4):g} of {float(length * 4):g} quarters (missing rests).",
                         part, measure, staff=staff, voice=voice)
        first = self.staff_objects[0]
        nominal = None
        for index, measure in enumerate(first.measures):
            if _text(measure, "len") is None:
                nominal = first.lengths[index]
                continue
            if 0 < index < len(first.measures) - 1:
                self.add("measure_length", "info", f"Measure has an irregular length of {float(first.lengths[index] * 4):g} quarters"
                         + (f" (time signature: {float(nominal * 4):g})." if nominal else "."), None, index + 1)

    def range(self):
        result = ranges.analyse_ranges(self.score)
        for f in result["findings"]:
            severity = "error" if f["level"] == "outside_professional" else "warning"
            text = "professional" if f["level"] == "outside_professional" else "amateur"
            written = f" (written {f['written_pitch']})" if f.get("written_pitch") else ""
            part = next(p for p in self.parts if p["number"] == f["part"])
            self.add("range", severity, f"{f['pitch']}{written} is {f['direction'].replace('_', ' ')} for the {text} range.", part, f["measure"],
                     Fraction(f["beat"]) / 4, staff=f["staff"], voice=f["voice"])

    def dynamics(self):
        for part in self.parts:
            if not self.pitched(part):
                continue
            found_note = found_dynamic = False
            first_measure = None
            for staff_number in part["staves"]:
                staff = self.score.findall("Staff")[staff_number - 1]
                for index, measure in enumerate(staff.findall("Measure"), 1):
                    for voice in measure.findall("voice"):
                        for child in voice:
                            if child.tag == "Dynamic" and not found_note:
                                found_dynamic = True
                            if child.tag == "Chord":
                                if first_measure is None or index < first_measure:
                                    first_measure = index
                                found_note = True
                                break
                    if found_note:
                        break
                found_note = False
            if first_measure is not None and not found_dynamic:
                self.add("dynamics", "info", "The part starts without a dynamic marking.", part, first_measure)

    def articulation(self):
        rhythm: dict[tuple[int, int], list] = {}
        for staff, measure, voice, start, duration, element in self.events:
            if voice != 1 or duration == 0:
                continue
            rhythm.setdefault((staff, measure), []).append((start, duration, element))
        staves = sorted({s for s, _ in rhythm})
        reported = set()
        for measure in sorted({m for _, m in rhythm}):
            for a_index, a in enumerate(staves):
                for b in staves[a_index + 1:]:
                    first, second = rhythm.get((a, measure)), rhythm.get((b, measure))
                    if not first or not second or len(first) != len(second):
                        continue
                    if any((x[0], x[1], x[2].tag) != (y[0], y[1], y[2].tag) for x, y in zip(first, second)):
                        continue
                    if not any(x[2].tag == "Chord" for x in first):
                        continue
                    for x, y in zip(first, second):
                        if x[2].tag != "Chord":
                            continue
                        left, right = _articulations(x[2]), _articulations(y[2])
                        if left != right and (left or right) and (a, b, measure) not in reported:
                            reported.add((a, b, measure))
                            pa, pb = self.by_staff.get(a), self.by_staff.get(b)
                            self.add("articulation", "info", f"Same rhythm as staff {b} ({pb['name'] if pb else '?'}) but different articulations "
                                     f"({', '.join(sorted(left)) or 'none'} / {', '.join(sorted(right)) or 'none'}).", pa, measure, x[0], staff=a, other_staff=b)

    def _lines(self) -> dict[tuple[int, int], list[tuple[Fraction, Fraction, int]]]:
        """Monophonic lines (staff, voice) -> [(absolute start, end, pitch)] for vocal parts (or all pitched parts)."""
        lines: dict[tuple[int, int], list] = {}
        for staff, measure, voice, start, duration, element in self.events:
            part = self.by_staff.get(staff)
            if part is None or not self.pitched(part) or duration == 0 or element.tag != "Chord":
                continue
            if self.vocal_only and not self.is_vocal(part):
                continue
            notes = element.findall("Note")
            if len(notes) != 1:
                continue
            begin = self.starts[measure - 1] + start
            pitch = int(_text(notes[0], "pitch") or 0)
            line = lines.setdefault((staff, voice), [])
            tied_back = notes[0].find("Spanner[@type='Tie']/prev") is not None
            if tied_back and line and line[-1][2] == pitch:
                line[-1] = (line[-1][0], begin + duration, pitch)
            else:
                line.append((begin, begin + duration, pitch))
        return lines

    def _where(self, tick: Fraction) -> tuple[int, Fraction]:
        for index in range(len(self.starts) - 1):
            if self.starts[index] <= tick < self.starts[index + 1]:
                return index + 1, tick - self.starts[index]
        return len(self.starts) - 1, Fraction(0)

    def voice_leading(self):
        lines = self._lines()
        keys = sorted(lines)

        def sounding(line, tick):
            for start, end, pitch in line:
                if start <= tick < end:
                    return pitch
            return None

        for a_index, a in enumerate(keys):
            for b in keys[a_index + 1:]:
                grid = sorted({n[0] for n in lines[a]} | {n[0] for n in lines[b]})
                previous = None
                for tick in grid:
                    pa, pb = sounding(lines[a], tick), sounding(lines[b], tick)
                    if pa is None or pb is None:
                        previous = None
                        continue
                    if previous is not None:
                        qa, qb, before = previous
                        moved_a, moved_b = pa - qa, pb - qb
                        old, new = abs(qa - qb) % 12, abs(pa - pb) % 12
                        if moved_a and moved_b and (moved_a > 0) == (moved_b > 0) and old == new and new in INTERVAL_NAMES:
                            measure, beat = self._where(tick)
                            part_a, part_b = self.by_staff.get(a[0]), self.by_staff.get(b[0])
                            self.add("voice_leading", "warning", f"Parallel {INTERVAL_NAMES[new]} between {part_a['name']} and {part_b['name']} "
                                     f"({ranges.pitch_name(qa)}-{ranges.pitch_name(qb)} -> {ranges.pitch_name(pa)}-{ranges.pitch_name(pb)}).",
                                     part_a, measure, beat, staff=a[0], voice=a[1], other_staff=b[0], other_voice=b[1])
                    previous = (pa, pb, tick)

    def leaps(self):
        for (staff, voice), line in sorted(self._lines().items()):
            part = self.by_staff.get(staff)
            if not self.is_vocal(part):
                continue
            for (s1, e1, p1), (s2, _e2, p2) in zip(line, line[1:]):
                if e1 == s2 and abs(p2 - p1) > 12:
                    measure, beat = self._where(s2)
                    self.add("leaps", "info", f"Leap of {abs(p2 - p1)} semitones ({ranges.pitch_name(p1)} -> {ranges.pitch_name(p2)}).", part, measure, beat,
                             staff=staff, voice=voice)

    def spelling(self):
        for staff, measure, voice, start, _duration, element in self.events:
            if element.tag != "Chord":
                continue
            for note in element.findall("Note"):
                tpc = _text(note, "tpc")
                if tpc is not None and (int(tpc) < 6 or int(tpc) > 26):
                    self.add("spelling", "info", f"Double accidental: {ranges.pitch_name(int(_text(note, 'pitch') or 0), int(tpc))}.",
                             self.by_staff.get(staff), measure, start, staff=staff, voice=voice)

    def empty_parts(self):
        used = {staff for staff, _m, _v, _s, _d, element in self.events if element.tag == "Chord"}
        for part in self.parts:
            if not used & set(part["staves"]):
                self.add("empty_parts", "info", "The part has no notes.", part)

    def melisma_slurs(self):
        per_voice: dict[tuple[int, int], list] = {}
        for staff, measure, voice, start, _duration, element in self.events:
            per_voice.setdefault((staff, voice), []).append((measure, start, element))
        for (staff, voice), items in sorted(per_voice.items()):
            if not any(e.tag == "Chord" and e.find("Lyrics") is not None for _m, _s, e in items):
                continue
            part = self.by_staff.get(staff)
            slurs = 0
            chain: list = []   # chords of the open syllable: (measure, start, under_slur)

            def close():
                if len(chain) > 1 and not all(under for _m, _s, under in chain):
                    measure, start, _ = chain[0]
                    self.add("melisma_slurs", "warning", f"{len(chain)} notes on one syllable without a slur over all of them.", part, measure, start,
                             staff=staff, voice=voice)
                chain.clear()

            for measure, start, element in items:
                if element.tag == "Rest":
                    close()
                    continue
                if any(c.tag in ranges.GRACE_TAGS for c in element):
                    continue
                starts = sum(1 for sp in element.findall("Spanner") if sp.get("type") == "Slur" and sp.find("next") is not None)
                ends = sum(1 for sp in element.findall("Spanner") if sp.get("type") == "Slur" and sp.find("prev") is not None)
                under = slurs > 0 or starts > 0
                slurs += starts - ends
                tie_end = any(sp.get("type") == "Tie" and sp.find("prev") is not None for note in element.findall("Note") for sp in note.findall("Spanner"))
                if element.find("Lyrics") is not None:
                    close()
                    chain.append((measure, start, under))
                elif chain and not tie_end:
                    chain.append((measure, start, under))
            close()

    def syncopation(self):
        for staff, measure, voice, start, duration, element in self.events:
            length = self.staff_objects[staff - 1].lengths[measure - 1]
            if element.tag != "Chord" or length != 1 or duration == 0 or start == 0:
                continue
            if start < length / 2 < start + duration:
                self.add("syncopation", "info", "The note sounds across the middle of the measure; split it with a tie at the middle (choral notation).",
                         self.by_staff.get(staff), measure, start, staff=staff, voice=voice)

    def run(self):
        for name in CHECKS:
            if name in self.checks:
                getattr(self, name)()
        self.findings.sort(key=lambda f: (f.get("measure", 0), f.get("beat", 0), SEVERITY_ORDER[f["severity"]], f.get("part", 0)))


def _text_report(source: str, summary: dict, findings: list[dict]) -> str:
    lines = [f"Proofreading report: {source}", f"{summary['errors']} errors, {summary['warnings']} warnings, {summary['infos']} notes."]
    for f in findings:
        where = []
        if "measure" in f:
            where.append(f"m. {f['measure']}" + (f", beat {f['beat'] + 1:g}" if "beat" in f else ""))
        if "part_name" in f:
            where.append(f["part_name"])
        lines.append(f"- [{f['severity']}] {f['check']}: " + (f"{' / '.join(where)}: " if where else "") + f["message"])
    return "\n".join(lines)


def proofread_score(path: str, checks: list[str] | None = None, voice_leading_parts: str = "vocal", max_findings: int = 300) -> dict:
    """Check a score file and return the findings (never modifies it)."""
    chosen = set(checks or CHECKS)
    unknown = chosen - set(CHECKS)
    if unknown:
        raise MuseScoreError("invalid_arguments", f"Unknown checks {sorted(unknown)}; known: {list(CHECKS)}.")
    if voice_leading_parts not in ("vocal", "all"):
        raise MuseScoreError("invalid_arguments", "voice_leading_parts must be 'vocal' or 'all'.")
    if not 1 <= max_findings <= MAX_FINDINGS:
        raise MuseScoreError("invalid_arguments", f"max_findings must be 1..{MAX_FINDINGS}.")
    source = scores.resolve_score(path)
    if source.suffix.lower() not in (".mscz", ".mscx"):
        raise MuseScoreError("unsupported_format", "proofread_score reads .mscz/.mscx files; convert other formats first (export_score).")
    tree, _inner = _read(source)
    score = tree.getroot().find("Score")
    if score is None or not score.findall("Staff"):
        raise MuseScoreError("unsupported_format", "No <Score>/<Staff> content found (is this a MuseScore 4 file?).")
    reader = _Proofreader(score, chosen, voice_leading_parts == "vocal")
    reader.run()
    findings = reader.findings
    summary = {"errors": sum(f["severity"] == "error" for f in findings), "warnings": sum(f["severity"] == "warning" for f in findings),
               "infos": sum(f["severity"] == "info" for f in findings),
               "by_check": {name: sum(f["check"] == name for f in findings) for name in CHECKS if name in chosen}}
    shown = findings[:max_findings]
    return {"source": str(source), "checks": [c for c in CHECKS if c in chosen], "summary": summary, "findings": shown,
            "findings_total": len(findings), "truncated": len(findings) > max_findings, "report": _text_report(str(source), summary, shown)}
