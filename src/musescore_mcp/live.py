"""Live backend: a local HTTP bridge to the 'MuseScore MCP Live' plugin running inside MuseScore.

The plugin polls ``POST /poll`` (every 0.5 s) and receives at most one command as JSON ``{id, op, args}``;
it posts ``{id, ok, data|error}`` to ``/result``. The bridge binds 127.0.0.1 only. Commands are serialized
(one at a time); a command that gets no answer within the timeout fails with ``timeout``.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .errors import MuseScoreError

DEFAULT_PORT = 8765
CONNECTED_WITHIN_SECONDS = 3.0
MAX_BODY = 1_000_000


class LiveBridge:
    def __init__(self, port: int | None = None, host: str = "127.0.0.1"):
        self.port = int(os.environ.get("MUSESCORE_MCP_LIVE_PORT", DEFAULT_PORT)) if port is None else port
        self.host = host
        self._lock = threading.Lock()          # one command at a time
        self._state = threading.Condition()
        self._pending: dict | None = None
        self._results: dict[str, dict] = {}
        self._last_poll = 0.0
        self._plugin_info: dict = {}
        self._server: ThreadingHTTPServer | None = None

    # -- HTTP side -----------------------------------------------------------------------------------------------
    def start(self) -> int:
        """Start listening (idempotent); returns the bound port."""
        if self._server is not None:
            return self.port
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _body(self) -> dict:
                length = min(int(self.headers.get("Content-Length") or 0), MAX_BODY)
                raw = self.rfile.read(length) if length else b""
                try:
                    return json.loads(raw) if raw else {}
                except ValueError:
                    return {}

            def _reply(self, payload: str):
                data = payload.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                if self.path == "/poll":
                    self._reply(bridge._poll(self._body()))
                elif self.path == "/result":
                    bridge._result(self._body())
                    self._reply("{}")
                else:
                    self.send_response(404)
                    self.end_headers()

        try:
            self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        except OSError as error:
            raise MuseScoreError("live_port_unavailable", f"Cannot listen on {self.host}:{self.port}: {error}. "
                                 "Set MUSESCORE_MCP_LIVE_PORT (and the plugin's base URL) to a free port.", port=self.port) from error
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, name="musescore-live-bridge", daemon=True).start()
        return self.port

    def stop(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def _poll(self, info: dict) -> str:
        with self._state:
            self._last_poll = time.monotonic()
            self._plugin_info = info if isinstance(info, dict) else {}
            command, self._pending = self._pending, None
        return json.dumps(command) if command else "{}"

    def _result(self, reply: dict):
        if isinstance(reply, dict) and "id" in reply:
            with self._state:
                self._results[str(reply["id"])] = reply
                self._state.notify_all()

    # -- tool side -----------------------------------------------------------------------------------------------
    def status(self) -> dict:
        age = time.monotonic() - self._last_poll if self._last_poll else None
        connected = age is not None and age <= CONNECTED_WITHIN_SECONDS
        return {"listening": self._server is not None, "port": self.port, "connected": connected,
                "seconds_since_last_poll": None if age is None else round(age, 1),
                "plugin": self._plugin_info if connected else {}}

    def call(self, op: str, args: dict | None = None, timeout: float = 15.0) -> dict:
        self.start()
        with self._lock:
            if not self.status()["connected"]:
                raise MuseScoreError("plugin_not_connected", "The 'MuseScore MCP Live' plugin is not connected. Open a score in MuseScore "
                                     "and start the plugin once (menu Plug-ins > Composing/arranging tools > MuseScore MCP Live).",
                                     port=self.port)
            command = {"id": uuid.uuid4().hex, "op": op, "args": args or {}}
            with self._state:
                self._pending = command
                deadline = time.monotonic() + timeout
                while command["id"] not in self._results:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        self._pending = None
                        raise MuseScoreError("timeout", f"MuseScore did not answer '{op}' within {timeout:.0f} s. The command may still "
                                             "run; check with live_read before repeating it.", op=op)
                    self._state.wait(remaining)
                reply = self._results.pop(command["id"])
        if not reply.get("ok"):
            raise MuseScoreError("live_command_failed", f"MuseScore rejected '{op}': {reply.get('error')}", op=op)
        return reply.get("data") or {}


BRIDGE = LiveBridge()


# -- helpers shared by the tools ------------------------------------------------------------------------------
import re as _re

_PITCH = _re.compile(r"^([A-G])(##|bb|#|b)?(-?[0-9])$")
_STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_ACC = {None: 0, "#": 1, "##": 2, "b": -1, "bb": -2}
_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def pitch_to_midi(text: str) -> int:
    """'C4' -> 60 (scientific notation, C4 = middle C). Raises ``invalid_arguments``."""
    match = _PITCH.match(text or "")
    value = None
    if match:
        step, accidental, octave = match.groups()
        value = 12 * (int(octave) + 1) + _STEP[step] + _ACC[accidental]
    if value is None or not 0 <= value <= 127:
        raise MuseScoreError("invalid_arguments", f"Invalid pitch '{text}' (examples: C4, F#5, Bb3; range C-1..G9).")
    return value


def midi_to_name(value: int) -> str:
    return f"{_NAMES[value % 12]}{value // 12 - 1}"


def read_measures(measure_from: int, measure_to: int | None, staff: int, voice: int) -> dict:
    args = {"measure_from": measure_from, "staff": staff, "voice": voice}
    if measure_to is not None:
        args["measure_to"] = measure_to
    data = BRIDGE.call("read", args)
    for event in data.get("events", []):
        if "pitches" in event:
            event["names"] = [midi_to_name(p) for p in event["pitches"]]
        event["quarters"] = round(event.pop("ticks") / 480, 4)
    return data


def write_measure(measure: int, events: list[dict], staff: int, voice: int) -> dict:
    if not 1 <= len(events) <= 64:
        raise MuseScoreError("invalid_arguments", "events must contain 1..64 entries.")
    payload = []
    for index, event in enumerate(events):
        pitches = event.get("pitches") or []
        if event.get("rest") and pitches:
            raise MuseScoreError("invalid_arguments", f"events[{index}]: a rest cannot have pitches.")
        if not event.get("rest") and not pitches:
            raise MuseScoreError("invalid_arguments", f"events[{index}]: needs pitches or rest=true.")
        payload.append({"duration": event["duration"], "dots": event.get("dots", 0), "rest": bool(event.get("rest")),
                        "pitches": [pitch_to_midi(p) for p in pitches]})
    return BRIDGE.call("write", {"measure": measure, "events": payload, "staff": staff, "voice": voice})


MAX_SCRIPT_CHARS = 20_000
MAX_RESULT_CHARS = 100_000


def run_script(code: str, timeout: float = 15.0) -> dict:
    """Run JavaScript inside the plugin in MuseScore (free-form code: no sandbox). Only callable with the 'script' toolset."""
    from . import toolsets
    toolsets.require("script")
    if not code.strip() or len(code) > MAX_SCRIPT_CHARS:
        raise MuseScoreError("invalid_arguments", f"code must be 1..{MAX_SCRIPT_CHARS} characters.")
    data = BRIDGE.call("script", {"code": code}, timeout=timeout)
    text = json.dumps(data.get("value"), ensure_ascii=False)
    if len(text) > MAX_RESULT_CHARS:
        raise MuseScoreError("result_too_large", f"The script result is {len(text)} characters (limit {MAX_RESULT_CHARS}); return less data.")
    return data


# -- text and signature commands ---------------------------------------------------------------------------------

def set_lyrics(measure: int, syllables: list[str], verse: int, staff: int, voice: int) -> dict:
    if not 1 <= len(syllables) <= 64 or any((not isinstance(s, str)) or len(s) > 64 or "\n" in s for s in syllables):
        raise MuseScoreError("invalid_arguments", "syllables must be 1..64 strings (max. 64 characters, no line breaks); '' skips a note.")
    return BRIDGE.call("lyrics", {"measure": measure, "syllables": syllables, "verse": verse, "staff": staff, "voice": voice})


def set_chord_symbols(measure: int, symbols: list[dict], staff: int) -> dict:
    if not 1 <= len(symbols) <= 32:
        raise MuseScoreError("invalid_arguments", "symbols must contain 1..32 entries.")
    for index, symbol in enumerate(symbols):
        text, beat = symbol.get("text"), symbol.get("beat")
        if not isinstance(text, str) or not 1 <= len(text) <= 24 or any(ord(c) < 32 for c in text):
            raise MuseScoreError("invalid_arguments", f"symbols[{index}].text must be 1..24 printable characters (e.g. C, F#m7, Bb/D).")
        if not isinstance(beat, (int, float)) or not 0 <= beat < 64:
            raise MuseScoreError("invalid_arguments", f"symbols[{index}].beat must be 0..64 (quarter notes from the measure start).")
    return BRIDGE.call("chords", {"measure": measure, "symbols": symbols, "staff": staff})


def set_key_signature(measure: int, fifths: int) -> dict:
    if not -7 <= fifths <= 7:
        raise MuseScoreError("invalid_arguments", "fifths must be -7 (flats) .. 7 (sharps).")
    return BRIDGE.call("key", {"measure": measure, "fifths": fifths})


# -- structure, markings, editing ---------------------------------------------------------------------------------

MARKING_KINDS = ("tempo", "dynamic", "staff_text", "rehearsal_mark", "system_text")


def append_measures(count: int) -> dict:
    if not 1 <= count <= 256:
        raise MuseScoreError("invalid_arguments", "count must be 1..256.")
    return BRIDGE.call("append", {"count": count})


def delete_range(measure_from: int, measure_to: int, staff_from: int, staff_to: int) -> dict:
    if measure_to < measure_from:
        raise MuseScoreError("invalid_arguments", "measure_to must not be smaller than measure_from.")
    return BRIDGE.call("delete", {"measure_from": measure_from, "measure_to": measure_to, "staff_from": staff_from, "staff_to": staff_to})


def add_markings(measure: int, items: list[dict], staff: int) -> dict:
    if not 1 <= len(items) <= 32:
        raise MuseScoreError("invalid_arguments", "items must contain 1..32 entries.")
    for index, item in enumerate(items):
        kind = item.get("kind")
        if kind not in MARKING_KINDS:
            raise MuseScoreError("invalid_arguments", f"items[{index}].kind must be one of {', '.join(MARKING_KINDS)}.")
        if kind == "tempo":
            if not isinstance(item.get("bpm"), (int, float)) or not 20 <= item["bpm"] <= 400:
                raise MuseScoreError("invalid_arguments", f"items[{index}].bpm must be 20..400 (quarter notes per minute).")
        elif not isinstance(item.get("text"), str) or not 1 <= len(item["text"]) <= 80:
            raise MuseScoreError("invalid_arguments", f"items[{index}].text must be 1..80 characters.")
    return BRIDGE.call("markings", {"measure": measure, "items": items, "staff": staff})


def set_metadata(tags: dict[str, str]) -> dict:
    if not 1 <= len(tags) <= 16 or any(not k.isidentifier() or not isinstance(v, str) or len(v) > 200 for k, v in tags.items()):
        raise MuseScoreError("invalid_arguments", "tags: 1..16 entries, keys like title/composer/lyricist/copyright, values up to 200 characters.")
    return BRIDGE.call("meta", {"tags": tags})


def set_time_signature(measure: int, numerator: int, denominator: int) -> dict:
    if denominator not in (1, 2, 4, 8, 16, 32) or not 1 <= numerator <= 32:
        raise MuseScoreError("invalid_arguments", "numerator 1..32, denominator one of 1, 2, 4, 8, 16, 32.")
    return BRIDGE.call("timesig", {"measure": measure, "numerator": numerator, "denominator": denominator})


def set_pitch(measure: int, beat: float, pitches: list[int], staff: int, voice: int) -> dict:
    if not 1 <= len(pitches) <= 16 or any(not isinstance(p, int) or not 0 <= p <= 127 for p in pitches):
        raise MuseScoreError("invalid_arguments", "pitches: 1..16 MIDI numbers 0..127, one per note of the chord in order.")
    return BRIDGE.call("set_pitch", {"measure": measure, "beat": beat, "pitches": pitches, "staff": staff, "voice": voice})


def read_selection() -> dict:
    return BRIDGE.call("selection")


def insert_measures(measure: int, count: int) -> dict:
    if not 1 <= count <= 64:
        raise MuseScoreError("invalid_arguments", "count must be 1..64.")
    return BRIDGE.call("insert", {"measure": measure, "count": count})


def set_repeats(measure: int, repeat_start: bool | None, repeat_end: bool | None, count: int | None) -> dict:
    if repeat_start is None and repeat_end is None and count is None:
        raise MuseScoreError("invalid_arguments", "Give at least one of repeat_start, repeat_end, count.")
    if count is not None and not 2 <= count <= 99:
        raise MuseScoreError("invalid_arguments", "count must be 2..99 (number of plays).")
    return BRIDGE.call("repeats", {"measure": measure, "repeat_start": repeat_start, "repeat_end": repeat_end, "count": count})


def add_instrument(instrument_id: str) -> dict:
    import re
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", instrument_id):
        raise MuseScoreError("invalid_arguments", "instrument_id must be a MuseScore instrument id such as piano, violin, flute, voice, bass-guitar.")
    return BRIDGE.call("instrument", {"instrument_id": instrument_id})


def write_tuplet(measure: int, beat: float, actual: int, normal: int, base: str, events: list[dict], staff: int, voice: int) -> dict:
    if base not in ("half", "quarter", "eighth", "16th", "32nd"):
        raise MuseScoreError("invalid_arguments", "base must be half, quarter, eighth, 16th or 32nd.")
    if not 2 <= actual <= 16 or not 1 <= normal <= 16 or actual == normal:
        raise MuseScoreError("invalid_arguments", "actual 2..16 and normal 1..16 (e.g. 3 in the time of 2 for a triplet), not equal.")
    if len(events) != actual:
        raise MuseScoreError("invalid_arguments", f"events must contain exactly {actual} entries (notes or rests), got {len(events)}.")
    payload = []
    for index, event in enumerate(events):
        pitches = event.get("pitches") or []
        if event.get("rest") == bool(pitches):
            raise MuseScoreError("invalid_arguments", f"events[{index}]: give pitches or rest=true (not both, not neither).")
        payload.append({"rest": bool(event.get("rest")), "pitches": [pitch_to_midi(p) for p in pitches]})
    return BRIDGE.call("tuplet", {"measure": measure, "beat": beat, "actual": actual, "normal": normal, "base": base, "events": payload, "staff": staff, "voice": voice})


ARTICULATIONS = ("staccato", "accent", "tenuto", "marcato", "staccatissimo", "fermata", "up_bow", "down_bow", "harmonic")
CLEFS = ("treble", "bass", "alto", "tenor", "soprano", "mezzo_soprano")


def add_articulations(measure: int, items: list[dict], staff: int, voice: int) -> dict:
    if not 1 <= len(items) <= 32:
        raise MuseScoreError("invalid_arguments", "items must contain 1..32 entries.")
    for index, item in enumerate(items):
        if item.get("kind") not in ARTICULATIONS:
            raise MuseScoreError("invalid_arguments", f"items[{index}].kind must be one of {', '.join(ARTICULATIONS)}.")
        if not isinstance(item.get("beat"), (int, float)) or not 0 <= item["beat"] < 64:
            raise MuseScoreError("invalid_arguments", f"items[{index}].beat must be 0..64.")
    return BRIDGE.call("articulations", {"measure": measure, "items": items, "staff": staff, "voice": voice})


def set_clef(measure: int, clef: str, staff: int) -> dict:
    if clef not in CLEFS:
        raise MuseScoreError("invalid_arguments", f"clef must be one of {', '.join(CLEFS)}.")
    return BRIDGE.call("clef", {"measure": measure, "clef": clef, "staff": staff})


def respell_notes(measure: int, items: list[dict], staff: int, voice: int) -> dict:
    import re
    if not 1 <= len(items) <= 32:
        raise MuseScoreError("invalid_arguments", "items must contain 1..32 entries.")
    for index, item in enumerate(items):
        spellings = item.get("spellings")
        if not isinstance(item.get("beat"), (int, float)) or not 0 <= item["beat"] < 64:
            raise MuseScoreError("invalid_arguments", f"items[{index}].beat must be 0..64.")
        if not isinstance(spellings, list) or not 1 <= len(spellings) <= 16 or any(not isinstance(s, str) or not re.fullmatch(r"[A-G](#{1,2}|b{1,2}|x)?", s) for s in spellings):
            raise MuseScoreError("invalid_arguments", f"items[{index}].spellings must be note names without octave such as Db, C#, F##, Bbb, Fx (one per chord note, in order).")
    return BRIDGE.call("respell", {"measure": measure, "items": items, "staff": staff, "voice": voice})


def _style_keys(keys) -> None:
    import re
    if not keys or len(keys) > 64 or any(not isinstance(k, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,63}", k) for k in keys):
        raise MuseScoreError("invalid_arguments", "Give 1..64 style keys in MuseScore's camelCase form, e.g. pageWidth, staffDistance, lyricsPlacement.")


def get_style(keys: list[str]) -> dict:
    _style_keys(keys)
    return BRIDGE.call("style_get", {"keys": keys})


def set_style(values: dict) -> dict:
    _style_keys(list(values))
    if any(isinstance(v, (dict, list)) or v is None for v in values.values()):
        raise MuseScoreError("invalid_arguments", "Style values must be numbers, strings or booleans.")
    return BRIDGE.call("style_set", {"values": values})


HEADS = ("normal", "cross", "plus", "xcircle", "withx", "triangle_up", "triangle_down", "diamond")


def format_notes(measure: int, items: list[dict], staff: int, voice: int) -> dict:
    import re
    if not 1 <= len(items) <= 32:
        raise MuseScoreError("invalid_arguments", "items must contain 1..32 entries.")
    for index, item in enumerate(items):
        if not isinstance(item.get("beat"), (int, float)) or not 0 <= item["beat"] < 64:
            raise MuseScoreError("invalid_arguments", f"items[{index}].beat must be 0..64.")
        if not any(k in item for k in ("color", "visible", "head", "stem", "beam")):
            raise MuseScoreError("invalid_arguments", f"items[{index}] needs at least one of color, visible, head, stem, beam.")
        if "color" in item and not re.fullmatch(r"#[0-9a-fA-F]{6}", item["color"]):
            raise MuseScoreError("invalid_arguments", f"items[{index}].color must look like #ff0000.")
        if "head" in item and item["head"] not in HEADS:
            raise MuseScoreError("invalid_arguments", f"items[{index}].head must be one of {', '.join(HEADS)}.")
    return BRIDGE.call("format", {"measure": measure, "items": items, "staff": staff, "voice": voice})


ORNAMENTS = ("tremolo_eighth", "tremolo_16th", "tremolo_32nd", "tremolo_64th", "tremolo_buzz", "arpeggio", "arpeggio_up", "arpeggio_down")


def add_ornaments(measure: int, items: list[dict], staff: int, voice: int) -> dict:
    if not 1 <= len(items) <= 32:
        raise MuseScoreError("invalid_arguments", "items must contain 1..32 entries.")
    for index, item in enumerate(items):
        if item.get("kind") not in ORNAMENTS:
            raise MuseScoreError("invalid_arguments", f"items[{index}].kind must be one of {', '.join(ORNAMENTS)}.")
        if not isinstance(item.get("beat"), (int, float)) or not 0 <= item["beat"] < 64:
            raise MuseScoreError("invalid_arguments", f"items[{index}].beat must be 0..64.")
    return BRIDGE.call("ornaments", {"measure": measure, "items": items, "staff": staff, "voice": voice})


_QUARTERS_TO_DURATION = {4.0: ("whole", 0), 3.0: ("half", 1), 2.0: ("half", 0), 1.5: ("quarter", 1), 1.0: ("quarter", 0), 0.75: ("eighth", 1),
                         0.5: ("eighth", 0), 0.375: ("16th", 1), 0.25: ("16th", 0), 0.125: ("32nd", 0)}


def copy_measures(source_from: int, source_to: int, target_start: int, staff: int, voice: int) -> dict:
    """Copy the notes, chords and rests of measures to another place by reading and rewriting them.

    Not the MuseScore clipboard (its paste command crashes MuseScore 4.6.5 from plugins): lyrics, chord symbols, markings,
    articulations and formatting are NOT copied, and tuplets are rejected.
    """
    if source_to < source_from:
        raise MuseScoreError("invalid_arguments", "source_to must not be smaller than source_from.")
    count = source_to - source_from + 1
    if count > 64:
        raise MuseScoreError("invalid_arguments", "Copy at most 64 measures at once.")
    if source_from <= target_start <= source_to or (target_start <= source_from <= target_start + count - 1):
        raise MuseScoreError("invalid_arguments", "Source and target ranges must not overlap.")
    data = read_measures(source_from, source_to, staff, voice)
    per_measure: dict[int, list[dict]] = {}
    for event in data["events"]:
        quarters = round(float(event["quarters"]), 4)
        if quarters not in _QUARTERS_TO_DURATION:
            raise MuseScoreError("unsupported_content", f"Measure {event['measure']} beat {event['beat']}: a note of {quarters} quarters (tuplet or unusual length) cannot be copied this way.")
        duration, dots = _QUARTERS_TO_DURATION[quarters]
        entry = {"duration": duration, "dots": dots}
        if event["type"] == "rest":
            entry["rest"] = True
        else:
            entry["pitches"] = list(event["names"])
        per_measure.setdefault(event["measure"], []).append(entry)
    written = 0
    for offset in range(count):
        events = per_measure.get(source_from + offset)
        if events:
            write_measure(target_start + offset, events, staff, voice)
            written += 1
    return {"copied_measures": written, "source": [source_from, source_to], "target_start": target_start, "note": "notes, chords and rests only"}


def set_layout(measure: int, line_break: str | None, stretch: float | None) -> dict:
    if line_break is None and stretch is None:
        raise MuseScoreError("invalid_arguments", "Give line_break and/or stretch.")
    if line_break not in (None, "none", "line", "page"):
        raise MuseScoreError("invalid_arguments", "line_break must be none, line or page.")
    if stretch is not None and not 0.1 <= stretch <= 4:
        raise MuseScoreError("invalid_arguments", "stretch must be 0.1..4 (1 = normal width).")
    return BRIDGE.call("layout", {"measure": measure, "line_break": line_break, "stretch": stretch})


def set_part(part: int, show: bool | None, volume: int | None, pan: int | None) -> dict:
    if show is None and volume is None and pan is None:
        raise MuseScoreError("invalid_arguments", "Give show, volume and/or pan.")
    if volume is not None and not 0 <= volume <= 127 or pan is not None and not 0 <= pan <= 127:
        raise MuseScoreError("invalid_arguments", "volume and pan must be 0..127 (pan 64 = centre).")
    return BRIDGE.call("part", {"part": part, "show": show, "volume": volume, "pan": pan})


def add_fingering(measure: int, items: list[dict], staff: int, voice: int) -> dict:
    if not 1 <= len(items) <= 32:
        raise MuseScoreError("invalid_arguments", "items must contain 1..32 entries.")
    for index, item in enumerate(items):
        text = item.get("text")
        if not isinstance(item.get("beat"), (int, float)) or not 0 <= item["beat"] < 64:
            raise MuseScoreError("invalid_arguments", f"items[{index}].beat must be 0..64.")
        if not isinstance(text, str) or not 1 <= len(text) <= 8 or any(ord(c) < 32 for c in text):
            raise MuseScoreError("invalid_arguments", f"items[{index}].text must be 1..8 printable characters, e.g. 3, 1-2, p, i.")
        if not 1 <= item.get("note", 1) <= 16:
            raise MuseScoreError("invalid_arguments", f"items[{index}].note must be 1..16 (chord note, lowest first).")
    return BRIDGE.call("fingering", {"measure": measure, "items": items, "staff": staff, "voice": voice})


def set_measure(measure: int, number_offset: int | None, exclude_from_count: bool | None) -> dict:
    if number_offset is None and exclude_from_count is None:
        raise MuseScoreError("invalid_arguments", "Give number_offset and/or exclude_from_count.")
    if number_offset is not None and not -1000 <= number_offset <= 1000:
        raise MuseScoreError("invalid_arguments", "number_offset must be -1000..1000.")
    return BRIDGE.call("measure", {"measure": measure, "number_offset": number_offset, "exclude_from_count": exclude_from_count})


def set_staff(staff: int, small: bool | None, color: str | None) -> dict:
    import re
    if small is None and color is None:
        raise MuseScoreError("invalid_arguments", "Give small and/or color.")
    if color is not None and not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise MuseScoreError("invalid_arguments", "color must look like #336699.")
    return BRIDGE.call("staff", {"staff": staff, "small": small, "color": color})


ANNOTATION_KINDS = ("chord_symbol", "dynamic", "tempo", "staff_text", "system_text", "rehearsal_mark")
REMOVABLE_KINDS = ANNOTATION_KINDS + ("marker", "jump")
NAVIGATION_KINDS = ("segno", "varsegno", "coda", "varcoda", "codetta", "fine", "to_coda",
                    "dc", "dc_al_fine", "dc_al_coda", "ds", "ds_al_fine", "ds_al_coda")


def remove_annotations(measure: int, kinds: list[str], staff: int, beat: float | None) -> dict:
    if not 1 <= len(kinds) <= len(REMOVABLE_KINDS):
        raise MuseScoreError("invalid_arguments", "kinds must list 1.." + str(len(REMOVABLE_KINDS)) + " kinds.")
    for kind in kinds:
        if kind not in REMOVABLE_KINDS:
            raise MuseScoreError("invalid_arguments", f"kind must be one of {', '.join(REMOVABLE_KINDS)}.")
    if beat is not None and not 0 <= beat < 64:
        raise MuseScoreError("invalid_arguments", "beat must be 0..64.")
    return BRIDGE.call("remove_annotations", {"measure": measure, "kinds": list(kinds), "staff": staff, "beat": beat})


def move_annotation(measure: int, beat: float, kind: str, to_measure: int, to_beat: float, staff: int) -> dict:
    if kind not in ANNOTATION_KINDS:
        raise MuseScoreError("invalid_arguments", f"kind must be one of {', '.join(ANNOTATION_KINDS)}.")
    for name, value in (("beat", beat), ("to_beat", to_beat)):
        if not 0 <= value < 64:
            raise MuseScoreError("invalid_arguments", f"{name} must be 0..64.")
    return BRIDGE.call("move_annotation", {"measure": measure, "beat": beat, "kind": kind, "to_measure": to_measure, "to_beat": to_beat, "staff": staff})


def add_navigation(items: list[dict]) -> dict:
    if not 1 <= len(items) <= 32:
        raise MuseScoreError("invalid_arguments", "items must contain 1..32 entries.")
    for index, item in enumerate(items):
        if item.get("kind") not in NAVIGATION_KINDS:
            raise MuseScoreError("invalid_arguments", f"items[{index}].kind must be one of {', '.join(NAVIGATION_KINDS)}.")
    return BRIDGE.call("navigation", {"items": items})
