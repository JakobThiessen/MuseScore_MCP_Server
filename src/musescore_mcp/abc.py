"""ABC notation -> MusicXML -> MuseScore file (own converter, no extra dependency).

Supported (ABC 2.1 subset): header fields X T C M L Q K P V w, inline fields ``[K:..]`` ``[M:..]`` ``[L:..]`` ``[Q:..]`` ``[V:..]``,
notes with accidentals and octave marks, lengths (``2``, ``/``, ``3/2``), broken rhythm (``>`` ``<``), rests ``z``/``x``,
multi-measure rests ``Z4``, chords ``[CEG]``, ties ``-``, slurs ``( )``, tuplets ``(3`` and ``(p:q:r``, grace notes ``{g}``,
chord symbols ``"Am7"``, text annotations ``"^text"``, decorations (``.`` ``~`` ``H`` ``L`` ``M`` ``P`` ``T`` ``u`` ``v`` and
``!name!`` for articulations, ornaments, fermata, dynamics, hairpins, segno/coda/D.C./Fine), barlines, repeats and endings
(``|:`` ``:|`` ``::`` ``|1`` ``[2``), several voices (each becomes a part), lyrics ``w:`` with ``-`` ``_`` ``*`` ``~``,
clefs (``clef=bass`` etc.), key modes. Unknown symbols are skipped and reported as warnings; the source text is never executed.
"""
from __future__ import annotations

import re
import tempfile
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import escape

from . import scores
from .errors import MuseScoreError

DIV = 3360                      # divisions per quarter: 2^5 * 3 * 5 * 7 covers tuplets up to 7 and 64ths
MAX_ABC = 200_000
TYPES = [(Fraction(2), "breve"), (Fraction(1), "whole"), (Fraction(1, 2), "half"), (Fraction(1, 4), "quarter"), (Fraction(1, 8), "eighth"),
         (Fraction(1, 16), "16th"), (Fraction(1, 32), "32nd"), (Fraction(1, 64), "64th")]
WRITABLE = sorted([(b * f, name, dots) for b, name in TYPES for f, dots in ((Fraction(1), 0), (Fraction(3, 2), 1), (Fraction(7, 4), 2))
                   if b * f <= 2], key=lambda x: -x[0])
TONIC_FIFTHS = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7, "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5,
                "Gb": -6, "Cb": -7, "G#": 8, "D#": 9, "A#": 10, "E#": 11, "Fb": -8}
MODES = {"": 0, "maj": 0, "ion": 0, "mix": -1, "dor": -2, "m": -3, "min": -3, "aeo": -3, "phr": -4, "loc": -5, "lyd": 1}
SHARP_ORDER, FLAT_ORDER = "FCGDAEB", "BEADGCF"
CLEFS = {"treble": ("G", 2, 0), "bass": ("F", 4, 0), "alto": ("C", 3, 0), "tenor": ("C", 4, 0), "treble-8": ("G", 2, -1),
         "treble8": ("G", 2, -1), "bass3": ("F", 3, 0), "perc": ("percussion", 0, 0), "none": ("G", 2, 0)}
DYNAMICS = {"pppp", "ppp", "pp", "p", "mp", "mf", "f", "ff", "fff", "ffff", "sfz", "sf", "fp", "rfz", "fz"}
ARTICULATIONS = {"staccato": "staccato", ".": "staccato", "accent": "accent", ">": "accent", "emphasis": "accent", "L": "accent",
                 "tenuto": "tenuto", "marcato": "strong-accent", "staccatissimo": "staccatissimo", "breath": "breath-mark"}
ORNAMENTS = {"trill": "trill-mark", "T": "trill-mark", "mordent": "mordent", "lowermordent": "mordent", "M": "mordent",
             "uppermordent": "inverted-mordent", "pralltriller": "inverted-mordent", "P": "inverted-mordent", "turn": "turn", "~": "turn",
             "roll": "turn"}
TECHNICAL = {"upbow": "up-bow", "u": "up-bow", "downbow": "down-bow", "v": "down-bow", "open": "open-string", "snap": "snap-pizzicato"}
CHORD_KINDS = [("maj9", "major-ninth"), ("maj7", "major-seventh"), ("M7", "major-seventh"), ("m7b5", "half-diminished"), ("ø", "half-diminished"),
               ("dim7", "diminished-seventh"), ("7sus4", "suspended-fourth"), ("m9", "minor-ninth"), ("m7", "minor-seventh"),
               ("min7", "minor-seventh"), ("m6", "minor-sixth"), ("mmaj7", "major-minor"), ("dim", "diminished"), ("°", "diminished"),
               ("aug", "augmented"), ("+", "augmented"), ("sus4", "suspended-fourth"), ("sus2", "suspended-second"), ("sus", "suspended-fourth"),
               ("add9", "major"), ("13", "dominant-13th"), ("11", "dominant-11th"), ("9", "dominant-ninth"), ("7", "dominant"),
               ("6", "major-sixth"), ("5", "power"), ("min", "minor"), ("m", "minor"), ("", "major")]
# suffixes whose MusicXML kind needs extra degrees: (value, alter, type)
CHORD_DEGREES = {"add9": [(9, 0, "add")], "7sus4": [(7, 0, "add")]}   # probed with MuseScore 4.7.8: shown as Cadd9, G7sus4


def degrees_xml(suffix: str) -> str:
    return "".join(f"<degree><degree-value>{v}</degree-value><degree-alter>{a}</degree-alter><degree-type>{k}</degree-type></degree>"
                   for v, a, k in CHORD_DEGREES.get(suffix, []))


NOTE_RE = re.compile(r"(\^\^|\^|__|_|=)?([A-Ga-g])([',]*)(\d*(?:/+\d*)?)")
REST_RE = re.compile(r"([zx])(\d*(?:/+\d*)?)")
BAR_RE = re.compile(r"(:*\|\]|\[\||\|\||:+\|:+|::+|:+\||\|:+|\|)(\[?\d+(?:[,-]\d+)*)?")


def _fail(message: str) -> MuseScoreError:
    return MuseScoreError("invalid_arguments", message)


def _length(text: str) -> Fraction:
    if not text:
        return Fraction(1)
    if "/" not in text:
        return Fraction(int(text))
    num, _, rest = text.partition("/")
    slashes = 1 + len(rest) - len(rest.lstrip("/"))
    rest = rest.lstrip("/")
    numerator = int(num) if num else 1
    return Fraction(numerator, int(rest)) if rest else Fraction(numerator, 2 ** slashes)


def _meter(text: str) -> tuple[str, str, Fraction, str | None]:
    text = text.strip()
    if text in ("C", ""):
        return "4", "4", Fraction(1), "common"
    if text == "C|":
        return "2", "2", Fraction(1), "cut"
    if text.lower() == "none":
        return "4", "4", Fraction(1), "hidden"          # free meter: 4/4 measures with an invisible time signature
    match = re.match(r"^\(?([\d+]+)\)?/(\d+)$", text)
    if not match:
        raise _fail(f"Unsupported meter 'M:{text}'.")
    beats = sum(int(b) for b in match.group(1).split("+"))
    return match.group(1), match.group(2), Fraction(beats, int(match.group(2))), None


def _key(text: str) -> tuple[int, dict, dict]:
    """K: field -> (fifths, letter->alter, clef options)."""
    words = text.strip().split()
    options = {}
    rest = []
    for word in words:
        if "=" in word:
            key, value = word.split("=", 1)
            options[key.lower()] = value
        elif word.lower() in CLEFS and word.lower() != "none":
            options["clef"] = word.lower()
        else:
            rest.append(word)
    fifths = 0
    explicit = {}
    if rest and rest[0].lower() not in ("none", "hp"):
        match = re.match(r"^([A-G])([#b]?)(.*)$", rest[0])
        if not match:
            raise _fail(f"Unsupported key 'K:{text}'.")
        tonic = match.group(1) + match.group(2)
        mode_text = (match.group(3) or (rest[1] if len(rest) > 1 and rest[1][:1].isalpha() else "")).lower()
        mode = -3 if mode_text == "m" else MODES.get(mode_text[:3], None)
        if mode is None:
            raise _fail(f"Unsupported mode in 'K:{text}'.")
        if tonic not in TONIC_FIFTHS:
            raise _fail(f"Unsupported key tonic '{tonic}'.")
        fifths = TONIC_FIFTHS[tonic] + mode
        if not -7 <= fifths <= 7:
            raise _fail(f"Key 'K:{text}' needs more than 7 accidentals.")
        for word in rest[1:]:
            acc = re.match(r"^(\^\^|\^|__|_|=)([A-Ga-g])$", word)
            if acc:
                explicit[acc.group(2).upper()] = {"^^": 2, "^": 1, "__": -2, "_": -1, "=": 0}[acc.group(1)]
    alters = {letter: 0 for letter in "ABCDEFG"}
    for letter in (SHARP_ORDER[:fifths] if fifths > 0 else FLAT_ORDER[:-fifths]):
        alters[letter] = 1 if fifths > 0 else -1
    alters.update(explicit)
    return fifths, alters, options


class _Voice:
    def __init__(self, vid: str, name: str, clef: str, key: tuple, meter: tuple, unit: Fraction):
        self.id, self.name, self.clef = vid, name, clef
        self.key, self.meter, self.unit = key, meter, unit
        self.measures: list[dict] = []
        self.current = self._new_measure()
        self.lines: list[list[dict]] = []      # note events per music line (for lyrics)
        self.verse_count: dict[int, int] = {}

    def _new_measure(self) -> dict:
        return {"items": [], "left": None, "right": None, "ending": None, "ending_stop": None}

    def close(self, right: str | None) -> None:
        self.current["right"] = right
        self.measures.append(self.current)
        self.current = self._new_measure()

    def has_music(self) -> bool:
        return any(i["kind"] in ("note", "rest", "mrest") for i in self.current["items"])


class _Parser:
    def __init__(self, text: str, tune: int | None):
        self.warnings: list[str] = []
        self.title: list[str] = []
        self.composer: str | None = None
        self.tempo: float | None = None
        self.voices: dict[str, _Voice] = {}
        self.order: list[str] = []
        self.voice_defs: dict[str, dict] = {}
        self.lines = self._select(text, tune)

    def warn(self, message: str) -> None:
        if len(self.warnings) < 30:
            self.warnings.append(message)

    @staticmethod
    def _select(text: str, tune: int | None) -> list[str]:
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        tunes: list[tuple[int | None, list[str]]] = []
        for line in lines:
            match = re.match(r"^X:\s*(\d+)", line)
            if match:
                tunes.append((int(match.group(1)), [line]))
            elif tunes:
                tunes[-1][1].append(line)
        if not tunes:
            return lines
        if tune is None:
            return tunes[0][1]
        for number, body in tunes:
            if number == tune:
                return body
        raise _fail(f"Tune X:{tune} not found; available: {[n for n, _ in tunes]}.")

    # ---- header and fields
    def parse(self) -> None:
        meter = _meter("4/4")
        meter_set = False
        unit = None
        key = None
        index = 0
        while index < len(self.lines):
            line = self.lines[index].split("%", 1)[0].rstrip() if not self.lines[index].startswith("%%") else ""
            index += 1
            match = re.match(r"^([A-Za-z]):(.*)$", line)
            if not match:
                if line.strip():
                    self.warn(f"Text before K: ignored: {line.strip()[:40]}")
                continue
            field, value = match.group(1), match.group(2).strip()
            if field == "T":
                self.title.append(value)
            elif field == "C":
                self.composer = value if self.composer is None else self.composer + ", " + value
            elif field == "M":
                meter, meter_set = _meter(value), True
            elif field == "L":
                unit = _length(value)
            elif field == "Q":
                self.tempo = self._tempo(value)
            elif field == "V":
                self._define_voice(value)
            elif field == "K":
                key = _key(value)
                break
        if key is None:
            raise _fail("No K: (key) field found; it ends the ABC header and is required.")
        if unit is None:
            unit = Fraction(1, 16) if meter_set and meter[2] < Fraction(3, 4) else Fraction(1, 8)
        self.default = {"meter": meter, "unit": unit, "key": key}
        self.voice = self._voice("1" if not self.voice_defs else next(iter(self.voice_defs)))
        self._body(self.lines[index:])

    def _tempo(self, value: str) -> float | None:
        match = re.search(r"(\d+)/(\d+)\s*=\s*(\d+(?:\.\d+)?)", value)
        if match:
            return float(Fraction(int(match.group(1)), int(match.group(2))) * 4 * Fraction(match.group(3)))
        match = re.search(r"(?:^|\s)(\d+(?:\.\d+)?)\s*$", value)
        return float(match.group(1)) if match else None

    def _define_voice(self, value: str) -> dict:
        parts = value.split()
        if not parts:
            raise _fail("V: needs a voice id.")
        vid = parts[0]
        props = self.voice_defs.setdefault(vid, {})
        for match in re.finditer(r'(\w+)=("([^"]*)"|\S+)', value):
            props[match.group(1).lower()] = match.group(3) if match.group(3) is not None else match.group(2)
        for word in parts[1:]:
            if word.lower() in CLEFS:
                props["clef"] = word.lower()
        return {"id": vid, **props}

    def _voice(self, vid: str) -> _Voice:
        if vid not in self.voices:
            props = self.voice_defs.get(vid, {})
            key = self.default["key"]
            clef = props.get("clef") or key[2].get("clef") or "treble"
            name = props.get("name") or props.get("nm") or (f"Voice {vid}" if self.voice_defs or vid != "1" else "")
            self.voices[vid] = _Voice(vid, name, clef, key, self.default["meter"], self.default["unit"])
            self.order.append(vid)
        return self.voices[vid]

    # ---- body
    def _body(self, lines: list[str]) -> None:
        for raw in lines:
            if raw.startswith("%%") or not raw.strip():
                continue
            line = re.sub(r"(?<!\\)%.*$", "", raw).rstrip()
            match = re.match(r"^([A-Za-z+]):(.*)$", line)
            if match:
                field, value = match.group(1), match.group(2).strip()
                if field == "w":
                    self._lyrics(value)
                elif field == "V":
                    self.voice = self._voice(self._define_voice(value)["id"])
                elif field in ("K", "M", "L", "Q", "P", "T"):
                    self._field(field, value)
                elif field == "X":
                    break
                continue
            self.voice.lines.append([])
            self._music(line.rstrip("\\").rstrip())

    def _field(self, field: str, value: str) -> None:
        voice = self.voice
        if field == "K":
            voice.key = _key(value)
            if voice.key[2].get("clef"):
                voice.clef = voice.key[2]["clef"]
                voice.current["items"].append({"kind": "attr", "clef": voice.clef})
            voice.current["items"].append({"kind": "attr", "key": voice.key[0]})
        elif field == "M":
            voice.meter = _meter(value)
            voice.current["items"].append({"kind": "attr", "time": voice.meter})
        elif field == "L":
            voice.unit = _length(value)
        elif field == "Q":
            tempo = self._tempo(value)
            if tempo:
                voice.current["items"].append({"kind": "tempo", "bpm": tempo})
        elif field == "P":
            voice.current["items"].append({"kind": "rehearsal", "text": value})
        elif field == "T":
            voice.current["items"].append({"kind": "words", "text": value, "above": True})

    def _music(self, line: str) -> None:
        voice = self.voice
        pos = 0
        pending = {"decos": [], "texts": [], "slur": 0, "grace": None}
        state = getattr(voice, "state", None)
        if state is None:
            state = voice.state = {"tuplet": None, "broken": None, "accidentals": {}}
        last = None
        while pos < len(line):
            char = line[pos]
            if char in " \t`$\\y":
                pos += 1
                continue
            if char == "[" and re.match(r"\[[A-Za-z]:", line[pos:]):
                end = line.find("]", pos)
                if end < 0:
                    self.warn("Unclosed inline field.")
                    break
                field, value = line[pos + 1], line[pos + 3:end].strip()
                if field == "V":
                    self.voice = self._voice(self._define_voice(value)["id"])
                    self.voice.lines.append([])
                    self._music(line[end + 1:])
                    return
                self._field(field, value)
                pos = end + 1
                continue
            bar = BAR_RE.match(line, pos)
            if bar and (char in "|:" or line.startswith("[|", pos)):
                self._bar(bar.group(1), bar.group(2))
                state["accidentals"] = {}
                pos = bar.end()
                last = None
                continue
            if char == "[" and re.match(r"\[\d", line[pos:]):
                match = re.match(r"\[(\d+(?:[,-]\d+)*)", line[pos:])
                voice.current["ending"] = match.group(1)
                pos += match.end()
                continue
            if char == '"':
                end = line.find('"', pos + 1)
                if end < 0:
                    self.warn("Unclosed quoted text.")
                    break
                self._quoted(line[pos + 1:end], pending)
                pos = end + 1
                continue
            if char == "!" or char == "+":
                end = line.find(char, pos + 1)
                if end < 0:
                    self.warn(f"Unclosed decoration {char}.")
                    break
                self._decoration(line[pos + 1:end], pending)
                pos = end + 1
                continue
            if char in ".~HLMPTuvSO":
                if char in "SO":
                    pending["texts"].append({"kind": "segno" if char == "S" else "coda"})
                elif char == "H":
                    pending["decos"].append("fermata")
                else:
                    pending["decos"].append(char)
                pos += 1
                continue
            if char == "(":
                tuplet = re.match(r"\((\d)(?::(\d*))?(?::(\d*))?", line[pos:])
                if tuplet:
                    p = int(tuplet.group(1))
                    q = int(tuplet.group(2)) if tuplet.group(2) else {2: 3, 3: 2, 4: 3, 6: 2, 8: 3}.get(p, 3 if voice.meter[2] in (Fraction(6, 8), Fraction(9, 8), Fraction(12, 8)) else 2)
                    r = int(tuplet.group(3)) if tuplet.group(3) else p
                    state["tuplet"] = {"p": p, "q": q, "left": r, "first": True}
                    pos += tuplet.end()
                else:
                    pending["slur"] += 1
                    pos += 1
                continue
            if char == ")":
                if last is not None:
                    last.setdefault("slur_stop", 0)
                    last["slur_stop"] += 1
                else:
                    self.warn("Slur end without a note.")
                pos += 1
                continue
            if char == "-":
                if last is not None and last["kind"] == "note":
                    last["tie"] = True
                pos += 1
                continue
            if char in "<>":
                count = len(re.match(r"[<>]+", line[pos:]).group(0))
                if last is None:
                    self.warn("Broken rhythm without a preceding note.")
                else:
                    shorter = Fraction(1, 2 ** count)
                    factor_prev = (2 - shorter) if char == ">" else shorter
                    last["length"] *= factor_prev
                    state["broken"] = shorter if char == ">" else (2 - shorter)
                pos += count
                continue
            if char == "{":
                end = line.find("}", pos)
                if end < 0:
                    self.warn("Unclosed grace notes.")
                    break
                graces = []
                for match in NOTE_RE.finditer(line[pos + 1:end].lstrip("/")):
                    graces.append(self._pitch(match, state))
                pending["grace"] = {"pitches": graces, "slash": line[pos + 1:pos + 2] == "/"}
                pos = end + 1
                continue
            if char == "Z" or char == "X":
                match = re.match(r"[ZX](\d*)", line[pos:])
                count = int(match.group(1) or 1)
                for _ in range(count):
                    if voice.has_music():
                        voice.close("regular")
                    voice.current["items"].append({"kind": "mrest"})
                pos += match.end()
                continue
            rest = REST_RE.match(line, pos)
            if rest:
                event = {"kind": "rest", "length": voice.unit * _length(rest.group(2)), "hidden": rest.group(1) == "x"}
                last = self._add(event, pending, state)
                pos = rest.end()
                continue
            if char == "[":
                end = line.find("]", pos)
                if end < 0:
                    self.warn("Unclosed chord.")
                    break
                inner = line[pos + 1:end]
                notes = list(NOTE_RE.finditer(inner))
                if not notes:
                    self.warn(f"Empty chord [{inner}] skipped.")
                    pos = end + 1
                    continue
                after = re.match(r"\d*(?:/+\d*)?", line[end + 1:]).group(0)
                pitches = [self._pitch(m, state) for m in notes]
                length = voice.unit * _length(notes[0].group(4)) * _length(after)
                event = {"kind": "note", "pitches": pitches, "length": length}
                if any(inner[m.end():m.end() + 1] == "-" for m in notes):
                    event["tie"] = True
                last = self._add(event, pending, state)
                pos = end + 1 + len(after)
                continue
            note = NOTE_RE.match(line, pos)
            if note:
                event = {"kind": "note", "pitches": [self._pitch(note, state)], "length": voice.unit * _length(note.group(4))}
                last = self._add(event, pending, state)
                pos = note.end()
                continue
            self.warn(f"Unknown symbol '{char}' skipped.")
            pos += 1

    def _pitch(self, match, state) -> tuple[str, int, int]:
        acc, letter, marks, _ = match.groups()
        octave = 4 if letter.isupper() else 5
        octave += marks.count("'") - marks.count(",")
        step = letter.upper()
        if acc:
            alter = {"^^": 2, "^": 1, "__": -2, "_": -1, "=": 0}[acc]
            state["accidentals"][(step, octave)] = alter
        else:
            alter = state["accidentals"].get((step, octave), self.voice.key[1][step])
        return step, octave, alter

    def _add(self, event: dict, pending: dict, state: dict) -> dict:
        voice = self.voice
        if state["broken"] is not None:
            event["length"] *= state["broken"]
            state["broken"] = None
        tuplet = state["tuplet"]
        if tuplet:
            event["tuplet"] = (tuplet["p"], tuplet["q"])
            if tuplet["first"]:
                event["tuplet_start"] = True
                tuplet["first"] = False
            tuplet["left"] -= 1
            if tuplet["left"] <= 0:
                event["tuplet_stop"] = True
                state["tuplet"] = None
        event["decos"] = pending["decos"]
        event["texts"] = pending["texts"]
        if pending["slur"]:
            event["slur_start"] = pending["slur"]
        if pending["grace"] and event["kind"] == "note":
            event["grace"] = pending["grace"]
        pending.update({"decos": [], "texts": [], "slur": 0, "grace": None})
        previous = getattr(voice, "last_event", None)
        if event["kind"] == "note" and previous is not None and previous.get("tie"):
            event["tied_from"] = True
        voice.last_event = event
        voice.current["items"].append(event)
        if event["kind"] == "note":
            voice.lines[-1].append(event) if voice.lines else None
        return event

    def _quoted(self, text: str, pending: dict) -> None:
        if text[:1] in "^_<>@":
            pending["texts"].append({"kind": "words", "text": text[1:], "above": text[0] != "_"})
            return
        match = re.match(r"^([A-G])([#b]?)(.*?)(?:/([A-G])([#b]?))?(?:\(.*\))?$", text.replace("♯", "#").replace("♭", "b"))
        if not match:
            pending["texts"].append({"kind": "words", "text": text, "above": True})
            return
        step, accidental, suffix, bass, bass_acc = match.groups()
        kind = next((k for s, k in CHORD_KINDS if suffix == s), None)
        if kind is None and not re.fullmatch(r"(maj|min|dim|aug|sus|add|alt|m|M|ø|°|\+|-|[0-9#b()])*", suffix):
            pending["texts"].append({"kind": "words", "text": text, "above": True})
            return
        pending["texts"].append({"kind": "harmony", "step": step, "alter": {"#": 1, "b": -1}.get(accidental, 0),
                                 "kind_value": kind or "major", "text": suffix, "bass": (bass, {"#": 1, "b": -1}.get(bass_acc, 0)) if bass else None})

    def _decoration(self, name: str, pending: dict) -> None:
        lowered = name.strip()
        if lowered in DYNAMICS:
            pending["texts"].append({"kind": "dynamic", "value": lowered})
        elif lowered in ("crescendo(", "<(", "cresc("):
            pending["texts"].append({"kind": "wedge", "type": "crescendo"})
        elif lowered in ("diminuendo(", ">(", "dim(", "decrescendo("):
            pending["texts"].append({"kind": "wedge", "type": "diminuendo"})
        elif lowered in ("crescendo)", "<)", "diminuendo)", ">)", "cresc)", "dim)", "decrescendo)"):
            pending["texts"].append({"kind": "wedge", "type": "stop"})
        elif lowered in ("segno", "coda"):
            pending["texts"].append({"kind": lowered})
        elif lowered in ("D.C.", "D.S.", "fine", "D.C.alfine", "D.S.alcoda", "dacapo", "dacoda", "D.S.alfine", "D.C.alcoda"):
            pending["texts"].append({"kind": "words", "text": {"fine": "Fine", "dacapo": "D.C.", "dacoda": "To Coda"}.get(lowered, lowered), "above": True})
        elif lowered in ("fermata", "invertedfermata") or lowered in ARTICULATIONS or lowered in ORNAMENTS or lowered in TECHNICAL:
            pending["decos"].append(lowered)
        else:
            self.warn(f"Decoration !{name}! not supported, skipped.")

    def _bar(self, symbol: str, ending: str | None) -> None:
        voice = self.voice
        ending = ending.lstrip("[") if ending else None
        starts = symbol.endswith(":") or symbol.startswith("::")
        ends = symbol.startswith(":")
        style = {"||": "light-light", "|]": "light-heavy", "[|": "heavy-light"}.get(symbol.lstrip(":"), "regular")
        if not voice.has_music():
            if starts:
                voice.current["left"] = "repeat"
            if ending:
                voice.current["ending"] = ending
            if ends and voice.measures:
                voice.measures[-1]["right"] = "repeat"
            elif style != "regular" and voice.measures:
                voice.measures[-1]["right"] = style
            return
        voice.close("repeat" if ends else style)
        if starts:
            voice.current["left"] = "repeat"
        if ending:
            voice.current["ending"] = ending

    def _lyrics(self, text: str) -> None:
        voice = self.voice
        if not voice.lines:
            self.warn("w: line without music before it.")
            return
        notes = [n for n in voice.lines[-1] if not n.get("tied_from")]
        line_id = id(voice.lines[-1])
        verse = voice.verse_count.get(line_id, 0) + 1
        voice.verse_count[line_id] = verse
        syllables: list[tuple[str, str] | None] = []
        for word in text.replace("\\-", "\x00").split():
            if word == "|":
                continue
            pieces = word.split("-")
            real = [p for p in pieces if p not in ("", "_", "*")]
            count = 0
            for index, piece in enumerate(pieces):
                if piece == "" and index > 0:
                    syllables.append(None)          # "--": the next note gets no syllable
                    continue
                if piece in ("_", "*"):
                    syllables.append(None)
                    continue
                if piece.endswith("_"):
                    holds = len(piece) - len(piece.rstrip("_"))
                    piece = piece.rstrip("_")
                else:
                    holds = 0
                count += 1
                syllabic = "single" if len(real) == 1 else ("begin" if count == 1 else ("end" if count == len(real) else "middle"))
                syllables.append((piece.replace("~", " ").replace("\x00", "-"), syllabic))
                syllables.extend([None] * holds)
        for note, syllable in zip(notes, syllables):
            if syllable:
                note.setdefault("lyrics", []).append((verse, *syllable))
        if len(syllables) > len(notes):
            self.warn(f"w: line has more syllables ({len(syllables)}) than notes ({len(notes)}).")


def _ties(voice: _Voice) -> None:
    events = [i for m in voice.measures for i in m["items"] if i["kind"] in ("note", "rest")]
    for current, following in zip(events, events[1:]):
        if current.get("tie") and following["kind"] == "note":
            shared = {(s, o, a) for s, o, a in current["pitches"]} & {(s, o, a) for s, o, a in following["pitches"]}
            # an accidental in the measure before the barline carries over to the tied note
            if not shared:
                for index, (s, o, a) in enumerate(following["pitches"]):
                    match = next((c for c in current["pitches"] if (c[0], c[1]) == (s, o)), None)
                    if match:
                        following["pitches"][index] = match
                shared = {(s, o, a) for s, o, a in current["pitches"]} & {(s, o, a) for s, o, a in following["pitches"]}
            current["tie_pitches"] = shared
            following["tie_stop_pitches"] = shared


def _pieces(length: Fraction, tuplet) -> list[tuple[Fraction, str, int]]:
    pieces = []
    remaining = length          # notes inside a tuplet are written with their nominal value
    while remaining > 0:
        piece = next((w for w in WRITABLE if w[0] <= remaining), None)
        if piece is None:
            break
        pieces.append(piece)
        remaining -= piece[0]
    return pieces


def _note_xml(event: dict, pitch, written, actual: Fraction, chord: bool, first_piece: bool, last_piece: bool, piece_tie: tuple) -> str:
    out = ["<note>"]
    if chord:
        out.append("<chord/>")
    if pitch is None:
        out.append("<rest/>")
    else:
        step, octave, alter = pitch
        out.append(f"<pitch><step>{step}</step>" + (f"<alter>{alter}</alter>" if alter else "") + f"<octave>{octave}</octave></pitch>")
    out.append(f"<duration>{int(actual * 4 * DIV)}</duration>")
    tie_stop = pitch is not None and ((first_piece and pitch in event.get("tie_stop_pitches", set())) or piece_tie[0])
    tie_start = pitch is not None and ((last_piece and pitch in event.get("tie_pitches", set())) or piece_tie[1])
    if tie_stop:
        out.append('<tie type="stop"/>')
    if tie_start:
        out.append('<tie type="start"/>')
    out.append("<voice>1</voice>")
    out.append(f"<type>{written[1]}</type>" + "<dot/>" * written[2])
    if event.get("tuplet"):
        out.append(f"<time-modification><actual-notes>{event['tuplet'][0]}</actual-notes><normal-notes>{event['tuplet'][1]}</normal-notes></time-modification>")
    notations = []
    if tie_stop:
        notations.append('<tied type="stop"/>')
    if tie_start:
        notations.append('<tied type="start"/>')
    if not chord:
        if event.get("tuplet_start") and first_piece:
            notations.append('<tuplet type="start" bracket="yes"/>')
        if event.get("tuplet_stop") and last_piece:
            notations.append('<tuplet type="stop"/>')
        if first_piece:
            notations += ['<slur type="start" number="%d"/>' % (n + 1) for n in range(event.get("slur_start", 0))]
        if last_piece:
            notations += ['<slur type="stop" number="%d"/>' % (n + 1) for n in range(event.get("slur_stop", 0))]
        if first_piece and pitch is not None:
            decos = event.get("decos", [])
            arts = [ARTICULATIONS[d] for d in decos if d in ARTICULATIONS]
            orns = [ORNAMENTS[d] for d in decos if d in ORNAMENTS]
            tech = [TECHNICAL[d] for d in decos if d in TECHNICAL]
            if arts:
                notations.append("<articulations>" + "".join(f"<{a}/>" for a in arts) + "</articulations>")
            if orns:
                notations.append("<ornaments>" + "".join(f"<{o}/>" for o in orns) + "</ornaments>")
            if tech:
                notations.append("<technical>" + "".join(f"<{t}/>" for t in tech) + "</technical>")
            if "fermata" in decos or "invertedfermata" in decos:
                notations.append('<fermata type="%s"/>' % ("inverted" if "invertedfermata" in decos else "upright"))
    if notations:
        out.append("<notations>" + "".join(notations) + "</notations>")
    if not chord and first_piece:
        for verse, text, syllabic in event.get("lyrics", []):
            out.append(f'<lyric number="{verse}"><syllabic>{syllabic}</syllabic><text>{escape(text)}</text></lyric>')
    out.append("</note>")
    return "".join(out)


def _direction(item: dict) -> str:
    kind = item["kind"]
    if kind == "harmony":
        text = f'<kind text="{escape(item["text"], {chr(34): "&quot;"})}">{item["kind_value"]}</kind>'
        bass = ""
        if item["bass"]:
            bass = f"<bass><bass-step>{item['bass'][0]}</bass-step>" + (f"<bass-alter>{item['bass'][1]}</bass-alter>" if item["bass"][1] else "") + "</bass>"
        return (f"<harmony><root><root-step>{item['step']}</root-step>" + (f"<root-alter>{item['alter']}</root-alter>" if item["alter"] else "") +
                f"</root>{text}{bass}{degrees_xml(item['text'])}</harmony>")
    if kind == "words":
        return f'<direction placement="{"above" if item.get("above", True) else "below"}"><direction-type><words>{escape(item["text"])}</words></direction-type></direction>'
    if kind == "dynamic":
        return f'<direction placement="below"><direction-type><dynamics><{item["value"]}/></dynamics></direction-type></direction>'
    if kind == "wedge":
        return f'<direction placement="below"><direction-type><wedge type="{item["type"]}"/></direction-type></direction>'
    if kind == "segno":
        return '<direction placement="above"><direction-type><segno/></direction-type><sound segno="segno"/></direction>'
    if kind == "coda":
        return '<direction placement="above"><direction-type><coda/></direction-type><sound coda="coda"/></direction>'
    if kind == "rehearsal":
        return f'<direction placement="above"><direction-type><rehearsal>{escape(item["text"])}</rehearsal></direction-type></direction>'
    if kind == "tempo":
        return (f'<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>{item["bpm"]:g}</per-minute>'
                f'</metronome></direction-type><sound tempo="{item["bpm"]:g}"/></direction>')
    return ""


def to_musicxml(text: str, tune: int | None = None) -> tuple[str, dict]:
    if not isinstance(text, str) or not text.strip():
        raise _fail("abc must be non-empty text.")
    if len(text) > MAX_ABC:
        raise _fail(f"abc text is longer than {MAX_ABC} characters.")
    parser = _Parser(text, tune)
    parser.parse()
    for voice in parser.voices.values():
        if voice.has_music() or any(i["kind"] in ("words", "rehearsal") for i in voice.current["items"]):
            voice.close("light-heavy" if not voice.measures else "regular")
        while voice.measures and not any(i["kind"] in ("note", "rest", "mrest") for i in voice.measures[-1]["items"]):
            voice.measures.pop()
        _ties(voice)
    voices = [parser.voices[v] for v in parser.order if parser.voices[v].measures]
    if not voices:
        raise _fail("The ABC tune contains no notes.")
    count = max(len(v.measures) for v in voices)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">',
           '<score-partwise version="4.0">']
    if parser.title:
        out.append(f"<work><work-title>{escape(parser.title[0])}</work-title></work>")
    if parser.composer:
        out.append(f'<identification><creator type="composer">{escape(parser.composer)}</creator></identification>')
    # credits at the top of an A4 page (tenths): MuseScore turns them into the title frame
    out.append("<defaults><scaling><millimeters>7</millimeters><tenths>40</tenths></scaling><page-layout><page-height>1697</page-height>"
               "<page-width>1200</page-width></page-layout></defaults>")
    credits = []
    lines = [("title", parser.title[0] if parser.title else None, 600, 1600, "center", 22),
             ("subtitle", parser.title[1] if len(parser.title) > 1 else None, 600, 1550, "center", 14),
             ("composer", parser.composer, 1130, 1500, "right", 10)]
    for kind, value, x, y, justify, size in lines:
        if value:
            credits.append(f'<credit page="1"><credit-type>{kind}</credit-type><credit-words default-x="{x}" default-y="{y}" justify="{justify}" '
                           f'valign="top" font-size="{size}">{escape(value)}</credit-words></credit>')
    out += credits
    out.append("<part-list>" + "".join(f'<score-part id="P{i + 1}"><part-name>{escape(v.name)}</part-name></score-part>' for i, v in enumerate(voices)) + "</part-list>")
    report = {"parts": [], "measures": count, "irregular_measures": []}
    for index, voice in enumerate(voices):
        out.append(f'<part id="P{index + 1}">')
        meter = parser.default["meter"]
        key = parser.default["key"]
        open_ending = None
        notes = 0
        for number in range(count):
            measure = voice.measures[number] if number < len(voice.measures) else {"items": [{"kind": "mrest"}], "left": None, "right": "regular", "ending": None}
            body = []
            if number == 0:
                sign, line, octave_change = CLEFS.get(voice.clef, CLEFS["treble"])
                clef = f"<clef><sign>{sign}</sign>" + (f"<line>{line}</line>" if line else "") + (f"<clef-octave-change>{octave_change}</clef-octave-change>" if octave_change else "") + "</clef>"
                symbol = ' print-object="no"' if meter[3] == "hidden" else f' symbol="{meter[3]}"' if meter[3] else ""
                body.append(f"<attributes><divisions>{DIV}</divisions><key><fifths>{key[0]}</fifths></key><time{symbol}><beats>{meter[0]}</beats><beat-type>{meter[1]}</beat-type></time>{clef}</attributes>")
                if parser.tempo and index == 0:
                    body.append(_direction({"kind": "tempo", "bpm": parser.tempo}))
            left = []
            if measure.get("left") == "repeat":
                left.append('<bar-style>heavy-light</bar-style><repeat direction="forward"/>')
            if measure.get("ending"):
                open_ending = measure["ending"].replace("-", ",")
                left.append(f'<ending number="{open_ending}" type="start"/>')
            if left:
                body.insert(0 if number else len(body), f'<barline location="left">{"".join(left)}</barline>')
            total = Fraction(0)
            for item in measure["items"]:
                kind = item["kind"]
                if kind == "attr":
                    bits = ""
                    if "key" in item:
                        bits += f"<key><fifths>{item['key']}</fifths></key>"
                    if "time" in item:
                        meter = item["time"]
                        symbol = ' print-object="no"' if meter[3] == "hidden" else f' symbol="{meter[3]}"' if meter[3] else ""
                        bits += f"<time{symbol}><beats>{meter[0]}</beats><beat-type>{meter[1]}</beat-type></time>"
                    if "clef" in item:
                        sign, line, octave_change = CLEFS.get(item["clef"], CLEFS["treble"])
                        bits += f"<clef><sign>{sign}</sign>" + (f"<line>{line}</line>" if line else "") + "</clef>"
                    body.append(f"<attributes>{bits}</attributes>")
                elif kind in ("tempo", "rehearsal", "words"):
                    body.append(_direction(item))
                elif kind == "mrest":
                    length = meter[2]
                    body.append(f'<note><rest measure="yes"/><duration>{int(length * 4 * DIV)}</duration><voice>1</voice></note>')
                    total += length
                else:
                    for text in item.get("texts", []):
                        body.append(_direction(text))
                    if item.get("grace"):
                        for g_index, pitch in enumerate(item["grace"]["pitches"]):
                            step, octave, alter = pitch
                            slash = ' slash="yes"' if item["grace"]["slash"] else ""
                            body.append(f"<note><grace{slash}/><pitch><step>{step}</step>" + (f"<alter>{alter}</alter>" if alter else "") +
                                        f"<octave>{octave}</octave></pitch><voice>1</voice><type>eighth</type></note>")
                    pieces = _pieces(item["length"], item.get("tuplet"))
                    if not pieces:
                        parser.warn(f"Note length {item['length']} cannot be written; skipped.")
                        continue
                    ratio = Fraction(item["tuplet"][1], item["tuplet"][0]) if item.get("tuplet") else Fraction(1)
                    pitches = item["pitches"] if item["kind"] == "note" else [None]
                    for p_index, piece in enumerate(pieces):
                        first, last = p_index == 0, p_index == len(pieces) - 1
                        for c_index, pitch in enumerate(pitches):
                            piece_tie = (not first and pitch is not None, not last and pitch is not None)
                            xml = _note_xml(item, pitch, piece, piece[0] * ratio, c_index > 0, first, last, piece_tie)
                            if item["kind"] == "rest" and item.get("hidden"):
                                xml = xml.replace("<note>", '<note print-object="no">', 1)
                            body.append(xml)
                        total += piece[0] * ratio
                    notes += item["kind"] == "note"
            right = []
            if measure.get("right") in ("light-light", "light-heavy", "heavy-light"):
                right.append(f"<bar-style>{measure['right']}</bar-style>")
            if measure.get("right") == "repeat":
                right.append('<bar-style>light-heavy</bar-style>')
            next_measure = voice.measures[number + 1] if number + 1 < len(voice.measures) else None
            if open_ending and (measure.get("right") != "regular" or (next_measure and next_measure.get("ending")) or number == count - 1):
                kind = "stop" if measure.get("right") == "repeat" else "discontinue"
                right.append(f'<ending number="{open_ending}" type="{kind}"/>')
                open_ending = None
            if measure.get("right") == "repeat":
                right.append('<repeat direction="backward"/>')
            if right:
                body.append(f'<barline location="right">{"".join(right)}</barline>')
            implicit = ' implicit="yes"' if number == 0 and total < meter[2] and count > 1 else ""
            if total != meter[2] and not implicit:
                if not (number == count - 1 and total < meter[2]):
                    report["irregular_measures"].append({"part": index + 1, "measure": number + 1, "quarters": float(total * 4), "expected": float(meter[2] * 4)})
            out.append(f'<measure number="{number + 1}"{implicit}>' + "".join(body) + "</measure>")
        out.append("</part>")
        report["parts"].append({"name": voice.name, "clef": voice.clef, "notes": notes, "measures": len(voice.measures)})
    out.append("</score-partwise>")
    report["title"] = parser.title[0] if parser.title else None
    report["composer"] = parser.composer
    report["tempo_bpm"] = parser.tempo
    report["warnings"] = parser.warnings
    return "\n".join(out), report


def create_score_from_abc(abc: str, output: str, tune: int | None = None, overwrite: bool = False) -> dict:
    """Convert ABC text to a score file; the format follows the extension of ``output`` (mscz, musicxml, pdf, ...)."""
    xml, report = to_musicxml(abc, tune)
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-") as directory:
        source = Path(directory) / "abc.musicxml"
        source.write_text(xml, encoding="utf-8")
        exported = scores.export_score(str(source), output, overwrite=overwrite)
    return {"files": exported["files"], "format": exported["format"], **report}
