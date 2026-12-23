"""Live backend: a local HTTP bridge to the 'MuseScore MCP Live' plugin running inside MuseScore.

The plugin polls ``POST /poll`` (every 0.5 s) and receives at most one command as JSON ``{id, op, args}``;
it posts ``{id, ok, data|error}`` to ``/result``. The bridge binds 127.0.0.1 only. Commands are serialized
(one at a time); a command that gets no answer within the timeout fails with ``timeout``.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .errors import MuseScoreError

DEFAULT_PORT = 8765
CONNECTED_WITHIN_SECONDS = 3.0
MAX_BODY = 1_000_000


def _dev_core_source() -> str | None:
    """The live plugin as a plain QML ``Item`` for the dev hot-reload loader (plugin/ next to the package, i.e. a source checkout)."""
    path = Path(__file__).resolve().parents[2] / "plugin" / "musescore_mcp_live.qml"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    text = text.replace("\r\n", "\n")
    text = re.sub(r"^\s*(version|title|description|categoryCode|pluginType|dockArea|requiresScore):.*\n", "", text, flags=re.M)
    text = text.replace("\nMuseScore {", "\nItem {", 1)
    return text if "\nItem {" in text else None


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
        self._shim_info: dict = {}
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

            def do_GET(self):
                if self.path in ("/core", "/core/version") and os.environ.get("MUSESCORE_MCP_DEV_RELOAD") == "1":
                    source = _dev_core_source()
                    if source is not None:
                        self._reply(source if self.path == "/core" else hashlib.sha256(source.encode("utf-8")).hexdigest())
                        return
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                if self.path == "/shim":
                    with bridge._state:
                        bridge._shim_info = self._body()
                    self._reply("{}")
                elif self.path == "/poll":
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
                "plugin": self._plugin_info if connected else {}, **({"dev_loader": self._shim_info} if self._shim_info else {})}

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


def write_measure(measure: int, events: list[dict], staff: int, voice: int, notation_rules: bool = True) -> dict:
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
    return BRIDGE.call("write", {"measure": measure, "events": payload, "staff": staff, "voice": voice, "rules": notation_rules})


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


CONNECT_KINDS = ("tie", "acciaccatura", "appoggiatura", "slur")
FRAME_KINDS = ("vbox", "hbox", "textframe")


def add_connection(kind: str, measure: int, beat: float, staff: int, voice: int, end_measure: int | None, end_beat: float | None) -> dict:
    if kind not in CONNECT_KINDS:
        raise MuseScoreError("invalid_arguments", f"kind must be one of {', '.join(CONNECT_KINDS)}.")
    if not 0 <= beat < 64:
        raise MuseScoreError("invalid_arguments", "beat must be 0..64.")
    args = {"kind": kind, "measure": measure, "beat": beat, "staff": staff, "voice": voice}
    if kind == "slur":
        if end_measure is None or end_beat is None:
            raise MuseScoreError("invalid_arguments", "A slur needs end_measure and end_beat.")
        if not 0 <= end_beat < 64 or (end_measure, end_beat) <= (measure, beat):
            raise MuseScoreError("invalid_arguments", "The slur end must be after its start.")
        args.update(end_measure=end_measure, end_beat=end_beat)
    return BRIDGE.call("connect", args)


def insert_frame(kind: str, measure: int) -> dict:
    if kind not in FRAME_KINDS:
        raise MuseScoreError("invalid_arguments", f"kind must be one of {', '.join(FRAME_KINDS)}.")
    return BRIDGE.call("frame", {"kind": kind, "measure": measure})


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


_COPY_MARKINGS = {"Dynamic": "dynamic", "StaffText": "staff_text", "RehearsalMark": "rehearsal_mark", "SystemText": "system_text", "Tempo": "tempo"}


_BASE_BY_QUARTERS = {2.0: "half", 1.0: "quarter", 0.5: "eighth", 0.25: "16th", 0.125: "32nd"}


def _measure_plan(events: list[dict]) -> tuple[list[dict], list[dict]]:
    """Events of one measure -> (entries for write_measure, tuplet groups to write afterwards).

    A tuplet group is written as a placeholder rest of its total length first and then replaced with write_tuplet.
    """
    entries, groups, index = [], [], 0
    while index < len(events):
        event = events[index]
        tuplet = event.get("tuplet")
        if tuplet:
            members = [e for e in events[index:] if e.get("tuplet") == tuplet]
            members = members[:tuplet["actual"]]
            actual, normal = tuplet["actual"], tuplet["normal"]
            base_quarters = round(float(event["quarters"]), 4)  # the plugin reports the written length of tuplet notes (duration.ticks), not the sounding one
            base = _BASE_BY_QUARTERS.get(base_quarters)
            total = round(base_quarters * normal, 4)
            if (len(members) != actual or base is None or total not in _QUARTERS_TO_DURATION
                    or any(round(float(m["quarters"]), 4) != round(float(event["quarters"]), 4) for m in members)):
                raise MuseScoreError("unsupported_content", f"Measure {event['measure']} beat {event['beat']}: only tuplets of {actual} equal notes can be copied.")
            duration, dots = _QUARTERS_TO_DURATION[total]
            entries.append({"duration": duration, "dots": dots, "rest": True})
            groups.append({"beat": event["beat"], "actual": actual, "normal": normal, "base": base,
                           "events": [{"rest": True} if m["type"] == "rest" else {"pitches": list(m["names"])} for m in members]})
            index += len(members)
            continue
        quarters = round(float(event["quarters"]), 4)
        if quarters not in _QUARTERS_TO_DURATION:
            raise MuseScoreError("unsupported_content", f"Measure {event['measure']} beat {event['beat']}: a note of {quarters} quarters (unusual length) cannot be copied this way.")
        duration, dots = _QUARTERS_TO_DURATION[quarters]
        entry = {"duration": duration, "dots": dots}
        if event["type"] == "rest":
            entry["rest"] = True
        else:
            entry["pitches"] = list(event["names"])
        entries.append(entry)
        index += 1
    return entries, groups


def copy_measures(source_from: int, source_to: int, target_start: int, staff: int, voice: int, with_text: bool = True) -> dict:
    """Copy measures to another place by reading and rewriting them.

    Not the MuseScore clipboard (its paste command crashes MuseScore 4.6.5 from plugins). Copied: notes, chords, rests, tuplets of
    equal notes, articulations (staccato, accent, tenuto, marcato, staccatissimo, bowings, harmonic) and fermatas; with ``with_text``
    also lyrics, chord symbols, dynamics, tempo marks, staff/system text and rehearsal marks. Not copied: formatting, slurs, ties
    (the notes are copied, the tie is not), grace notes.
    """
    if source_to < source_from:
        raise MuseScoreError("invalid_arguments", "source_to must not be smaller than source_from.")
    count = source_to - source_from + 1
    if count > 64:
        raise MuseScoreError("invalid_arguments", "Copy at most 64 measures at once.")
    if source_from <= target_start <= source_to or (target_start <= source_from <= target_start + count - 1):
        raise MuseScoreError("invalid_arguments", "Source and target ranges must not overlap.")
    data = read_measures(source_from, source_to, staff, voice)
    by_measure: dict[int, list[dict]] = {}
    for event in data["events"]:
        by_measure.setdefault(event["measure"], []).append(event)
    plans = {m: _measure_plan(events) for m, events in by_measure.items()}      # validate everything before writing
    written, tuplets, articulations = 0, 0, 0
    for offset in range(count):
        source = source_from + offset
        if source not in plans:
            continue
        entries, groups = plans[source]
        write_measure(target_start + offset, entries, staff, voice)
        for group in groups:
            write_tuplet(target_start + offset, group["beat"], group["actual"], group["normal"], group["base"], group["events"], staff, voice)
            tuplets += 1
        items = [{"kind": kind, "beat": e["beat"]} for e in by_measure[source] for kind in e.get("articulation_kinds", [])]
        items += [{"kind": "fermata", "beat": e["beat"]} for e in by_measure[source] for mark in e.get("markings", []) if mark.get("kind") == "Fermata"]
        for chunk in range(0, len(items), 32):
            add_articulations(target_start + offset, items[chunk:chunk + 32], staff, voice)
        articulations += len(items)
        written += 1
    copied = {"tuplets": tuplets, "articulations": articulations}
    skipped: set[str] = set()
    if with_text:
        copied.update({"chord_symbols": 0, "lyrics": 0, "markings": 0})
        for offset in range(count):
            target = target_start + offset
            events = by_measure.get(source_from + offset, [])
            # the target measures are overwritten: drop what is there first so repeated copies do not stack up
            remove_annotations(target, ["chord_symbol", "dynamic", "tempo", "staff_text", "system_text", "rehearsal_mark"], staff, None)
            symbols = [{"beat": e["beat"], "text": s} for e in events for s in e.get("chord_symbols", [])]
            if symbols:
                set_chord_symbols(target, symbols, staff)
                copied["chord_symbols"] += len(symbols)
            chords = [e for e in events if e["type"] == "chord"]
            verses = sorted({l["verse"] for e in chords for l in e.get("lyrics", [])})
            for verse in verses:
                syllables = [next((l["text"] for l in e.get("lyrics", []) if l["verse"] == verse), "") for e in chords]
                set_lyrics(target, syllables, verse, staff, voice)
                copied["lyrics"] += sum(1 for s in syllables if s)
            items = []
            for e in events:
                for mark in e.get("markings", []):
                    kind = _COPY_MARKINGS.get(mark.get("kind"))
                    if kind == "tempo":
                        if mark.get("bpm"):
                            items.append({"kind": "tempo", "beat": e["beat"], "bpm": mark["bpm"], "text": mark.get("text") or ""})
                        else:
                            skipped.add("Tempo (bpm not readable)")
                    elif kind and mark.get("text"):
                        items.append({"kind": kind, "beat": e["beat"], "text": mark["text"]})
                    elif not kind and mark.get("kind") != "Fermata":
                        skipped.add(str(mark.get("kind")))
            if items:
                add_markings(target, items, staff)
                copied["markings"] += len(items)
    note = "notes, chords, rests, tuplets, articulations" + (", chord symbols, lyrics, dynamics, tempo and text marks" if with_text else "")
    result = {"copied_measures": written, "source": [source_from, source_to], "target_start": target_start, "note": note, "copied": copied}
    if skipped:
        result["not_copied"] = sorted(skipped)
    return result


def set_layout(measure: int, line_break: str | None, stretch: float | None) -> dict:
    if line_break is None and stretch is None:
        raise MuseScoreError("invalid_arguments", "Give line_break and/or stretch.")
    if line_break not in (None, "none", "line", "page", "section"):
        raise MuseScoreError("invalid_arguments", "line_break must be none, line, page or section.")
    if stretch is not None and not 0.1 <= stretch <= 4:
        raise MuseScoreError("invalid_arguments", "stretch must be 0.1..4 (1 = normal width).")
    return BRIDGE.call("layout", {"measure": measure, "line_break": line_break, "stretch": stretch})


def set_part(part: int, show: bool | None, volume: int | None, pan: int | None, midi_program: int | None = None) -> dict:
    if show is None and volume is None and pan is None and midi_program is None:
        raise MuseScoreError("invalid_arguments", "Give show, volume, pan and/or midi_program.")
    if volume is not None and not 0 <= volume <= 127 or pan is not None and not 0 <= pan <= 127:
        raise MuseScoreError("invalid_arguments", "volume and pan must be 0..127 (pan 64 = centre).")
    if midi_program is not None and not 0 <= midi_program <= 127:
        raise MuseScoreError("invalid_arguments", "midi_program must be 0..127 (General MIDI program number, 0 = piano).")
    return BRIDGE.call("part", {"part": part, "show": show, "volume": volume, "pan": pan, "midi_program": midi_program})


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


def set_staff(staff: int, small: bool | None, color: str | None, visible: bool | None = None) -> dict:
    import re
    if small is None and color is None and visible is None:
        raise MuseScoreError("invalid_arguments", "Give small, color and/or visible.")
    if color is not None and not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise MuseScoreError("invalid_arguments", "color must look like #336699.")
    return BRIDGE.call("staff", {"staff": staff, "small": small, "color": color, "visible": visible})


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


def mark_sections(items: list[dict]) -> dict:
    """Song form: a rehearsal mark with the section name at the start of each section, optionally a section break before it."""
    if not 1 <= len(items) <= 32:
        raise MuseScoreError("invalid_arguments", "items must contain 1..32 entries.")
    for index, item in enumerate(items):
        if not isinstance(item.get("name"), str) or not 1 <= len(item["name"]) <= 40:
            raise MuseScoreError("invalid_arguments", f"items[{index}].name must be 1..40 characters.")
        if item.get("section_break") and item.get("measure", 0) < 2:
            raise MuseScoreError("invalid_arguments", f"items[{index}]: a section break needs a previous measure (measure >= 2).")
    done = []
    for item in items:
        add_markings(item["measure"], [{"kind": "rehearsal_mark", "beat": 0, "text": item["name"]}], 1)
        if item.get("section_break"):
            set_layout(item["measure"] - 1, "section", None)
        done.append({"measure": item["measure"], "name": item["name"], "section_break": bool(item.get("section_break"))})
    return {"sections": done}


def clear_voice(measure_from: int, measure_to: int, staff: int, voice: int) -> dict:
    if not 2 <= voice <= 4:
        raise MuseScoreError("invalid_arguments", "Only voices 2-4 can be cleared (voice 1 always keeps its rests; use live_delete_range).")
    if measure_to < measure_from:
        raise MuseScoreError("invalid_arguments", "measure_to must not be smaller than measure_from.")
    return BRIDGE.call("clear_voice", {"measure_from": measure_from, "measure_to": measure_to, "staff": staff, "voice": voice})


# ---- transformations done by reading and rewriting (J02-J04) ----

def _piece_events(quarters: float) -> list[tuple[str, int]]:
    """Split a length into writable note values, longest first (e.g. 2.5 -> half + eighth)."""
    pieces, remaining = [], round(quarters, 4)
    while remaining > 0.0001:
        for value in sorted(_QUARTERS_TO_DURATION, reverse=True):
            if value <= remaining + 0.0001:
                pieces.append(_QUARTERS_TO_DURATION[value])
                remaining = round(remaining - value, 4)
                break
        else:
            raise MuseScoreError("unsupported_content", f"A gap of {quarters} quarters cannot be filled with rests.")
    return pieces


def _measure_events(data: dict) -> dict[int, list[dict]]:
    """Group read events by measure; reject lengths that are not plain note values (tuplets)."""
    grouped: dict[int, list[dict]] = {}
    for event in data["events"]:
        quarters = round(float(event["quarters"]), 4)
        if quarters not in _QUARTERS_TO_DURATION:
            raise MuseScoreError("unsupported_content", f"Measure {event['measure']} beat {event['beat']}: a note of {quarters} quarters (tuplet or unusual length) is not supported here.")
        grouped.setdefault(event["measure"], []).append({"beat": float(event["beat"]), "quarters": quarters, "rest": event["type"] == "rest",
                                                         "pitches": list(event.get("pitches", []))})
    return grouped


def _writable(events: list[dict], with_trailing: float = 0.0) -> list[dict]:
    """Events -> write_measure payload (pitches as names); gaps between events (empty stretches of voices 2-4) become rests."""
    out, position = [], 0.0
    def rests(length):
        for duration, dots in _piece_events(length):
            out.append({"duration": duration, "dots": dots, "rest": True})
    for event in events:
        if event["beat"] - position > 0.0001:
            rests(event["beat"] - position)
        duration, dots = _QUARTERS_TO_DURATION[event["quarters"]]
        entry = {"duration": duration, "dots": dots}
        if event["rest"] or not event["pitches"]:
            entry["rest"] = True
        else:
            entry["pitches"] = [midi_to_name(p) for p in event["pitches"]]
        out.append(entry)
        position = event["beat"] + event["quarters"]
    if with_trailing - position > 0.0001:
        rests(with_trailing - position)
    return out


def _write_all(measure: int, events: list[dict], staff: int, voice: int, capacity: float | None = None) -> None:
    write_measure(measure, _writable(events, capacity or 0.0), staff, voice)


def transform_measures(measure_from: int, measure_to: int, operation: str, staff: int, voice: int, axis: str | None, target_start: int | None) -> dict:
    """Retrograde, inversion, augmentation (x2) or diminution (/2) of a range, by reading and rewriting notes, chords and rests."""
    if operation not in ("retrograde", "invert", "augment", "diminish"):
        raise MuseScoreError("invalid_arguments", "operation must be retrograde, invert, augment or diminish.")
    if measure_to < measure_from or measure_to - measure_from + 1 > 64:
        raise MuseScoreError("invalid_arguments", "measure_to must be >= measure_from and the range at most 64 measures.")
    if axis is not None and operation != "invert":
        raise MuseScoreError("invalid_arguments", "axis applies to invert only.")
    axis_value = pitch_to_midi(axis) if axis is not None else None
    target = target_start if target_start is not None else measure_from
    data = read_measures(measure_from, measure_to, staff, voice)
    grouped = _measure_events(data)
    numbers = list(range(measure_from, measure_to + 1))
    lengths = {n: round(sum(e["quarters"] for e in grouped.get(n, [])), 4) for n in numbers}
    full = {n: lengths[n] for n in numbers if lengths[n] > 0}
    if not full:
        raise MuseScoreError("invalid_arguments", "The range contains no notes or rests in this voice.")
    if operation == "retrograde":
        if len(set(full.values())) > 1 or len(full) != len(numbers):
            raise MuseScoreError("unsupported_content", "Retrograde needs complete measures of equal length in the whole range.")
        plan = {}
        for index, n in enumerate(numbers):
            mirrored = grouped[numbers[-1 - index]]
            position, reversed_events = 0.0, []
            for event in reversed(mirrored):
                reversed_events.append({**event, "beat": position})
                position += event["quarters"]
            plan[target + index] = reversed_events
        capacity = list(full.values())[0]
        for n, events in plan.items():
            _write_all(n, events, staff, voice, capacity)
        return {"operation": operation, "measures": [target, target + len(numbers) - 1]}
    if operation == "invert":
        pitched = [p for n in numbers for e in grouped.get(n, []) if not e["rest"] for p in e["pitches"]]
        if not pitched:
            raise MuseScoreError("invalid_arguments", "No notes to invert.")
        center = axis_value if axis_value is not None else pitched[0]
        for n in numbers:
            events = []
            for event in grouped.get(n, []):
                moved = [2 * center - p for p in event["pitches"]]
                if any(not 0 <= p <= 127 for p in moved):
                    raise MuseScoreError("unsupported_content", f"Measure {n}: the inversion leaves the pitch range 0..127.")
                events.append({**event, "pitches": moved})
            _write_all(target + n - measure_from, events, staff, voice, full.get(n))
        return {"operation": operation, "axis": midi_to_name(center), "measures": [target, target + len(numbers) - 1]}
    # augment / diminish: stream of events, re-chunked into measures of the source length
    factor = 2.0 if operation == "augment" else 0.5
    capacity = list(full.values())[0]
    if len(set(full.values())) > 1:
        raise MuseScoreError("unsupported_content", f"{operation} needs measures of equal length in the range.")
    stream = []
    for n in numbers:
        for event in grouped.get(n, []):
            q = round(event["quarters"] * factor, 4)
            if q not in _QUARTERS_TO_DURATION:
                raise MuseScoreError("unsupported_content", f"Measure {n} beat {event['beat']}: the new length {q} quarters is not a plain note value.")
            stream.append({**event, "quarters": q})
    chunks, current, position = [], [], 0.0
    for event in stream:
        if position + event["quarters"] > capacity + 0.0001:
            raise MuseScoreError("unsupported_content", f"A {event['quarters']}-quarter event would cross a barline (ties are not supported); try a different range.")
        current.append({**event, "beat": position})
        position = round(position + event["quarters"], 4)
        if position >= capacity - 0.0001:
            chunks.append(current)
            current, position = [], 0.0
    if current:
        chunks.append(current)
    needed = target + len(chunks) - 1
    have = BRIDGE.call("info")["measures"]
    if needed > have:
        append_measures(needed - have)
    for index, events in enumerate(chunks):
        _write_all(target + index, events, staff, voice, capacity)
    result = {"operation": operation, "measures": [target, needed]}
    if needed < measure_to and target <= measure_from:
        result["note"] = f"measures {needed + 1}-{measure_to} still hold the old content"
    return result


def rearrange_voices(measure_from: int, measure_to: int, staff: int, mode: str, voice: int, other_voice: int) -> dict:
    """merge: notes of ``other_voice`` become chord notes of ``voice`` (same rhythm required); split: the lower notes of ``voice`` chords move to ``other_voice``."""
    if mode not in ("merge", "split"):
        raise MuseScoreError("invalid_arguments", "mode must be merge or split.")
    if voice == other_voice:
        raise MuseScoreError("invalid_arguments", "voice and other_voice must differ.")
    if measure_to < measure_from or measure_to - measure_from + 1 > 64:
        raise MuseScoreError("invalid_arguments", "measure_to must be >= measure_from and the range at most 64 measures.")
    main = _measure_events(read_measures(measure_from, measure_to, staff, voice))
    other = _measure_events(read_measures(measure_from, measure_to, staff, other_voice))
    numbers = range(measure_from, measure_to + 1)
    capacity = {n: round(sum(e["quarters"] for e in main.get(n, [])), 4) for n in numbers}
    if mode == "merge":
        if other_voice == 1:
            raise MuseScoreError("invalid_arguments", "other_voice must be 2-4 for merge (it is emptied afterwards).")
        merged = {}
        for n in numbers:
            events = [dict(e) for e in main.get(n, [])]
            for add in other.get(n, []):
                if add["rest"]:
                    continue
                match = next((e for e in events if abs(e["beat"] - add["beat"]) < 0.0001 and abs(e["quarters"] - add["quarters"]) < 0.0001), None)
                if match is None:
                    raise MuseScoreError("unsupported_content", f"Measure {n} beat {add['beat']}: voice {voice} has no note or rest of the same length at that beat; the rhythms differ.")
                match["pitches"] = sorted(set(match["pitches"] + add["pitches"])) if not match["rest"] else list(add["pitches"])
                match["rest"] = False
            merged[n] = events
        for n, events in merged.items():
            if events:
                _write_all(n, events, staff, voice, capacity[n] or None)
        clear_voice(measure_from, measure_to, staff, other_voice)
        return {"mode": mode, "measures": [measure_from, measure_to]}
    if other_voice == 1:
        raise MuseScoreError("invalid_arguments", "other_voice must be 2-4 for split.")
    lower, upper = {}, {}
    for n in numbers:
        hi, lo = [], []
        for e in main.get(n, []):
            if e["rest"] or len(e["pitches"]) < 2:
                hi.append(e)
                lo.append({**e, "rest": True, "pitches": []})
            else:
                ordered = sorted(e["pitches"])
                hi.append({**e, "pitches": [ordered[-1]]})
                lo.append({**e, "pitches": ordered[:-1]})
        upper[n], lower[n] = hi, lo
    for n in numbers:
        if main.get(n) and any(not e["rest"] and e["pitches"] for e in lower[n]):
            _write_all(n, upper[n], staff, voice, capacity[n])
            _write_all(n, lower[n], staff, other_voice, capacity[n])
    return {"mode": mode, "measures": [measure_from, measure_to]}


BARLINE_STYLES = ("normal", "double", "dashed", "final", "dotted", "reverse_final", "heavy", "double_heavy")


def delete_measures(measure_from: int, measure_to: int) -> dict:
    if measure_to < measure_from:
        raise MuseScoreError("invalid_arguments", "measure_to must not be smaller than measure_from.")
    return BRIDGE.call("delete_measures", {"measure_from": measure_from, "measure_to": measure_to})


def add_spanners(hairpins: list[dict], voltas: list[dict]) -> dict:
    if not hairpins and not voltas:
        raise MuseScoreError("invalid_arguments", "Give at least one hairpin or volta.")
    if len(hairpins) + len(voltas) > 32:
        raise MuseScoreError("invalid_arguments", "At most 32 spanners per call.")
    return BRIDGE.call("spanners", {"hairpins": hairpins, "voltas": voltas})


def set_barlines(items: list[dict]) -> dict:
    if not 1 <= len(items) <= 64:
        raise MuseScoreError("invalid_arguments", "items must contain 1..64 entries.")
    for index, item in enumerate(items):
        if item.get("style") not in BARLINE_STYLES:
            raise MuseScoreError("invalid_arguments", f"items[{index}].style must be one of {', '.join(BARLINE_STYLES)}.")
    return BRIDGE.call("barlines", {"items": items})


def set_ghost_notes(items: list[dict]) -> dict:
    if not 1 <= len(items) <= 64:
        raise MuseScoreError("invalid_arguments", "items must contain 1..64 entries.")
    return BRIDGE.call("ghost_notes", {"items": items})


def edit_part(action: str, part: int, name: str | None = None, abbreviation: str | None = None, to_part: int | None = None, backup: bool = False) -> dict:
    if action not in ("remove", "rename", "move"):
        raise MuseScoreError("invalid_arguments", "action must be remove, rename or move.")
    if action == "rename" and name is None and abbreviation is None:
        raise MuseScoreError("invalid_arguments", "rename needs name and/or abbreviation.")
    if action == "move" and to_part is None:
        raise MuseScoreError("invalid_arguments", "move needs to_part.")
    backup_path = None
    if backup and action == "remove":
        import tempfile
        import time
        folder = Path(tempfile.gettempdir()) / "musescore-mcp-backups"  # same folder as filemeta.backup_folder()
        folder.mkdir(exist_ok=True)
        backup_path = str(folder / f"score-before-remove-{time.strftime('%Y%m%d-%H%M%S')}.mxl")
    result = BRIDGE.call("part_edit", {"action": action, "part": part, "name": name, "abbreviation": abbreviation, "to_part": to_part, "backup_path": backup_path})
    if backup_path and isinstance(result, dict):
        result["backup"] = backup_path
    return result


def color_range(measure_from: int, measure_to: int | None, staff_from: int, staff_to: int | None, color: str | None, what: list[str]) -> dict:
    import re
    if color is not None and not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise MuseScoreError("invalid_arguments", "color must look like #ff0000 (omit it to reset to the default black).")
    bad = [w for w in what if w not in ("notes", "rests", "barlines", "annotations")]
    if bad:
        raise MuseScoreError("invalid_arguments", f"what must contain notes, rests, barlines and/or annotations, not {bad}.")
    if measure_to is not None and measure_to < measure_from:
        raise MuseScoreError("invalid_arguments", "measure_to must not be smaller than measure_from.")
    return BRIDGE.call("color_range", {"measure_from": measure_from, "measure_to": measure_to, "staff_from": staff_from, "staff_to": staff_to, "color": color, "what": what})


def set_measures_per_system(measure_from: int, measure_to: int, per_system: int) -> dict:
    if measure_to < measure_from:
        raise MuseScoreError("invalid_arguments", "measure_to must not be smaller than measure_from.")
    if not 0 <= per_system <= 32:
        raise MuseScoreError("invalid_arguments", "per_system must be 0..32 (0 removes the system locks).")
    return BRIDGE.call("systems", {"measure_from": measure_from, "measure_to": measure_to, "per_system": per_system})


def select_measures(measure_from: int | None, measure_to: int | None, staff_from: int, staff_to: int | None, clear: bool) -> dict:
    if not clear and measure_from is None:
        raise MuseScoreError("invalid_arguments", "Give measure_from, or clear=true.")
    if measure_from is not None and measure_to is not None and measure_to < measure_from:
        raise MuseScoreError("invalid_arguments", "measure_to must not be smaller than measure_from.")
    return BRIDGE.call("select_measures", {"measure_from": measure_from, "measure_to": measure_to, "staff_from": staff_from, "staff_to": staff_to, "clear": clear})


def _passage(measure_from: int, measure_to: int, staff: int) -> list:
    events = read_measures(measure_from, measure_to, staff, 1).get("events", [])
    return [(e.get("measure", 0) - measure_from, e.get("beat"), e.get("type"), tuple(e.get("pitches") or ()), e.get("duration"), e.get("dots")) for e in events]


def collapse_repeat(first_from: int, first_to: int, repeat_from: int, times: int, staffs: int, force: bool) -> dict:
    """Turn a passage played twice in a row into one passage between repeat signs: set start/end repeat around the first
    occurrence and delete the immediately following identical measures."""
    if first_from < 1 or first_to < first_from:
        raise MuseScoreError("invalid_arguments", "first_to must not be smaller than first_from.")
    if repeat_from != first_to + 1:
        raise MuseScoreError("invalid_arguments", "repeat_from must be the measure right after first_to (the repeat must follow immediately).")
    length = first_to - first_from + 1
    repeat_to = repeat_from + length - 1
    if not force:
        for staff in range(1, staffs + 1):
            if _passage(first_from, first_to, staff) != _passage(repeat_from, repeat_to, staff):
                raise MuseScoreError("invalid_arguments", f"Measures {first_from}-{first_to} and {repeat_from}-{repeat_to} differ on staff {staff}; use force=true to collapse anyway.")
    set_repeats(first_from, True, None, None)
    set_repeats(first_to, None, True, times)
    result = delete_measures(repeat_from, repeat_to)
    result.update({"repeat_from": first_from, "repeat_to": first_to, "times": times, "deleted": f"{repeat_from}-{repeat_to}"})
    return result


def beam_over_rests(measure_from: int, measure_to: int | None, staff_from: int, staff_to: int | None, clear: bool) -> dict:
    if measure_to is not None and measure_to < measure_from:
        raise MuseScoreError("invalid_arguments", "measure_to must not be smaller than measure_from.")
    return BRIDGE.call("beam_rests", {"measure_from": measure_from, "measure_to": measure_to, "staff_from": staff_from, "staff_to": staff_to, "clear": clear})


def apply_notation_rules(measure_from: int, measure_to: int | None, staff_from: int, staff_to: int | None, beams: bool, stems: bool, reset: bool) -> dict:
    if measure_to is not None and measure_to < measure_from:
        raise MuseScoreError("invalid_arguments", "measure_to must not be smaller than measure_from.")
    if not (beams or stems):
        raise MuseScoreError("invalid_arguments", "Enable beams and/or stems.")
    return BRIDGE.call("notation_rules", {"measure_from": measure_from, "measure_to": measure_to, "staff_from": staff_from, "staff_to": staff_to,
                                          "beams": beams, "stems": stems, "reset": reset})


def remove_articulations(measure_from: int, measure_to: int | None, staff_from: int, staff_to: int | None, kinds: list[str]) -> dict:
    if measure_to is not None and measure_to < measure_from:
        raise MuseScoreError("invalid_arguments", "measure_to must not be smaller than measure_from.")
    bad = [k for k in kinds if k not in ARTICULATIONS]
    if bad:
        raise MuseScoreError("invalid_arguments", f"kinds must be among {', '.join(ARTICULATIONS)}, not {bad}.")
    return BRIDGE.call("remove_articulations", {"measure_from": measure_from, "measure_to": measure_to, "staff_from": staff_from, "staff_to": staff_to, "kinds": kinds})


def add_label(measure: int, beat: float, text: str, staff: int, background: str | None, border: str | None) -> dict:
    import re as _re
    for name, value in (("background", background), ("border", border)):
        if value is not None and not _re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise MuseScoreError("invalid_arguments", f"{name} must look like #fff2a8.")
    if not text.strip():
        raise MuseScoreError("invalid_arguments", "text must not be empty.")
    return BRIDGE.call("label", {"measure": measure, "beat": beat, "text": text, "staff": staff, "background": background, "border": border})


def apply_harmony(measure_from: int, measure_to: int | None = None, staff: int = 1, step: float = 1.0, source_staves: list[int] | None = None,
                  key_fifths: int | None = None, dry_run: bool = False) -> dict:
    """Recognise chords from the notes of the open score and write them as chord symbols above ``staff``.

    Chords are named from all sounding notes of ``source_staves`` (default: every staff except drum parts) on a grid of ``step``
    quarter notes (template match, see :func:`analysis._chord_name`); repeated chords are written once. A chord symbol needs a
    note or rest that starts on ``staff`` (voice 1) at that beat: other chord changes are reported in ``skipped``, as are beats
    that already carry a chord symbol.
    """
    from fractions import Fraction
    from . import analysis, ranges
    if not 0.5 <= step <= 8:
        raise MuseScoreError("invalid_arguments", "step must be 0.5..8 quarter notes.")
    if key_fifths is not None and not -7 <= key_fifths <= 7:
        raise MuseScoreError("invalid_arguments", "key_fifths must be -7..7.")
    info = BRIDGE.call("info")
    total_staves, total_measures = int(info.get("staves") or 0), int(info.get("measures") or 0)
    measure_to = min(measure_to or total_measures, total_measures)
    if not 1 <= measure_from <= measure_to:
        raise MuseScoreError("invalid_arguments", f"measure_from must be 1..{measure_to}.")
    if not 1 <= staff <= total_staves:
        raise MuseScoreError("invalid_arguments", f"staff must be 1..{total_staves}.")
    if source_staves is None:
        table, _ = ranges.instrument_table()
        parts = sorted(info.get("parts", []), key=lambda p: p.get("first_staff", 0))
        drums = set()
        for index, part in enumerate(parts):
            end = parts[index + 1]["first_staff"] if index + 1 < len(parts) else total_staves + 1
            if (table.get(part.get("instrument") or "") or {}).get("drumset"):
                drums.update(range(part["first_staff"], end))
        source_staves = [s for s in range(1, total_staves + 1) if s not in drums]
    if not source_staves or any(not 1 <= s <= total_staves for s in source_staves):
        raise MuseScoreError("invalid_arguments", f"source_staves must list staves 1..{total_staves}.")
    notes: list[tuple[int, Fraction, Fraction, int]] = []
    lengths: dict[int, Fraction] = {}
    starts: dict[int, dict[Fraction, dict]] = {}
    for source in sorted(set(source_staves) | {staff}):
        for voice in range(1, 5):
            for event in read_measures(measure_from, measure_to, source, voice).get("events", []):
                onset = Fraction(event["beat"]).limit_denominator(64)
                length = Fraction(event["quarters"]).limit_denominator(64)
                lengths[event["measure"]] = max(lengths.get(event["measure"], Fraction(0)), onset + length)
                if source == staff and voice == 1:
                    starts.setdefault(event["measure"], {})[onset] = event
                if source in source_staves:
                    for pitch in event.get("pitches", []):
                        notes.append((event["measure"], onset, length, pitch))
    proposals = analysis.chords_on_grid(notes, lengths, Fraction(step).limit_denominator(16))
    written, skipped = {}, []
    for chord in proposals:
        name = analysis.respell(chord["chord"], key_fifths) if key_fifths is not None else chord["chord"]
        event = starts.get(chord["measure"], {}).get(chord["beat"])
        where = {"measure": chord["measure"], "beat": float(chord["beat"]), "chord": name}
        if event is None:
            skipped.append({**where, "reason": f"no note or rest starts here on staff {staff} (voice 1)"})
        elif event.get("chord_symbols"):
            skipped.append({**where, "reason": f"already has chord symbol {', '.join(event['chord_symbols'])}"})
        else:
            written.setdefault(chord["measure"], []).append({"beat": float(chord["beat"]), "text": name})
    if not dry_run:
        for measure, symbols in sorted(written.items()):
            set_chord_symbols(measure, symbols, staff)
    return {"dry_run": dry_run, "staff": staff, "source_staves": source_staves, "measures": [measure_from, measure_to],
            "chord_symbols": [{"measure": m, **s} for m, items in sorted(written.items()) for s in items], "skipped": skipped,
            "undo_steps": 0 if dry_run else len(written)}
