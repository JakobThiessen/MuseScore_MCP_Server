"""Live bridge tests with a simulated plugin (no MuseScore needed)."""
import json
import sys
import threading
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import live  # noqa: E402
from musescore_mcp.errors import MuseScoreError  # noqa: E402


def post(port, path, payload):
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(payload).encode(), method="POST")
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.read().decode()


class FakePlugin(threading.Thread):
    """Polls like the QML plugin and answers with a handler function."""

    def __init__(self, port, handler):
        super().__init__(daemon=True)
        self.port, self.handler, self.running, self.seen = port, handler, True, []

    def run(self):
        while self.running:
            raw = post(self.port, "/poll", {"api": 40605, "score": "fake"})
            if raw not in ("", "{}"):
                command = json.loads(raw)
                self.seen.append(command)
                try:
                    reply = {"id": command["id"], "ok": True, "data": self.handler(command)}
                except Exception as error:  # noqa: BLE001
                    reply = {"id": command["id"], "ok": False, "error": str(error)}
                post(self.port, "/result", reply)
            time.sleep(0.05)


class PitchTests(unittest.TestCase):
    def test_pitch_round_trip(self):
        self.assertEqual(live.pitch_to_midi("C4"), 60)
        self.assertEqual(live.pitch_to_midi("A4"), 69)
        self.assertEqual(live.pitch_to_midi("Bb3"), 58)
        self.assertEqual(live.pitch_to_midi("F#5"), 78)
        self.assertEqual(live.midi_to_name(61), "C#4")
        for bad in ("H4", "C", "C10", "", None):
            with self.assertRaises(MuseScoreError):
                live.pitch_to_midi(bad)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.bridge = live.LiveBridge(port=0)
        live.BRIDGE, self._old = self.bridge, live.BRIDGE
        self.bridge.start()

    def tearDown(self):
        live.BRIDGE = self._old
        self.bridge.stop()

    def test_not_connected(self):
        self.assertFalse(self.bridge.status()["connected"])
        with self.assertRaises(MuseScoreError) as ctx:
            self.bridge.call("info")
        self.assertEqual(ctx.exception.code, "plugin_not_connected")

    def test_round_trip_and_errors(self):
        def handler(command):
            if command["op"] == "boom":
                raise RuntimeError("no score open")
            if command["op"] == "slow":
                time.sleep(2)
            return {"echo": command["op"], "args": command["args"]}
        plugin = FakePlugin(self.bridge.port, handler)
        plugin.start()
        try:
            time.sleep(0.3)
            self.assertTrue(self.bridge.status()["connected"])
            self.assertEqual(self.bridge.call("info")["echo"], "info")
            with self.assertRaises(MuseScoreError) as ctx:
                self.bridge.call("boom")
            self.assertEqual((ctx.exception.code, "no score open" in str(ctx.exception)), ("live_command_failed", True))
            with self.assertRaises(MuseScoreError) as ctx:
                self.bridge.call("slow", timeout=0.5)
            self.assertEqual(ctx.exception.code, "timeout")
        finally:
            plugin.running = False
        time.sleep(0.2)

    def test_read_and_write_conversion(self):
        def handler(command):
            if command["op"] == "read":
                return {"events": [{"measure": 1, "beat": 0, "type": "chord", "pitches": [60, 64], "ticks": 480,
                                    "lyrics": [{"verse": 1, "text": "La"}], "chord_symbols": ["Am"]},
                                   {"measure": 1, "beat": 1, "type": "rest", "ticks": 960}]}
            return command["args"]
        plugin = FakePlugin(self.bridge.port, handler)
        plugin.start()
        try:
            time.sleep(0.3)
            data = live.read_measures(1, None, 1, 1)
            self.assertEqual(data["events"][0]["names"], ["C4", "E4"])
            self.assertEqual((data["events"][0]["lyrics"][0]["text"], data["events"][0]["chord_symbols"]), ("La", ["Am"]))
            self.assertEqual((data["events"][0]["quarters"], data["events"][1]["quarters"]), (1.0, 2.0))
            sent = live.write_measure(2, [{"duration": "quarter", "pitches": ["C4", "G4"]}, {"duration": "half", "dots": 1, "rest": True}], 1, 1)
            self.assertEqual(sent["events"][0]["pitches"], [60, 67])
            self.assertEqual((sent["measure"], sent["events"][1]["rest"]), (2, True))
            for bad in ([{"duration": "quarter"}], [{"duration": "quarter", "rest": True, "pitches": ["C4"]}], []):
                with self.assertRaises(MuseScoreError):
                    live.write_measure(1, bad, 1, 1)
            self.assertEqual(len(plugin.seen), 2, "invalid input must not reach the plugin")
        finally:
            plugin.running = False
        time.sleep(0.2)

    def test_bind_loopback_only(self):
        self.assertEqual(self.bridge._server.server_address[0], "127.0.0.1")


class DevCoreTest(unittest.TestCase):
    def test_dev_core_is_a_plain_item(self):
        source = live._dev_core_source()
        self.assertIsNotNone(source)
        self.assertIn("\nItem {", source)
        self.assertNotIn("pluginType", source)
        self.assertNotIn("\nMuseScore {", source)
        self.assertIn("function run(op, args)", source)


if __name__ == "__main__":
    unittest.main()


class TextAndSignatureTests(unittest.TestCase):
    def setUp(self):
        self.bridge = live.LiveBridge(port=0)
        live.BRIDGE, self._old = self.bridge, live.BRIDGE
        self.bridge.start()
        self.plugin = FakePlugin(self.bridge.port, lambda command: {"echo": command["op"], "args": command["args"]})
        self.plugin.start()
        time.sleep(0.3)

    def tearDown(self):
        self.plugin.running = False
        time.sleep(0.2)
        live.BRIDGE = self._old
        self.bridge.stop()

    def test_valid_calls_reach_plugin(self):
        self.assertEqual(live.set_lyrics(1, ["La", "", "le-"], 2, 1, 1)["args"]["verse"], 2)
        self.assertEqual(live.set_chord_symbols(2, [{"beat": 0, "text": "Cm7"}, {"beat": 2.5, "text": "Bb/D"}], 1)["echo"], "chords")
        self.assertEqual(live.set_key_signature(3, -3)["args"], {"measure": 3, "fifths": -3})

    def test_editing_calls_reach_plugin(self):
        self.assertEqual(live.append_measures(2)["args"], {"count": 2})
        self.assertEqual(live.add_markings(1, [{"kind": "tempo", "beat": 0, "bpm": 90}, {"kind": "dynamic", "beat": 1, "text": "p"}], 1)["echo"], "markings")
        self.assertEqual(live.set_time_signature(2, 6, 8)["args"]["denominator"], 8)
        self.assertEqual(live.set_pitch(1, 0, [60, 64], 1, 1)["args"]["pitches"], [60, 64])
        self.assertEqual(live.set_repeats(2, None, True, 3)["args"]["count"], 3)
        self.assertEqual(live.add_instrument("violin")["echo"], "instrument")
        self.assertEqual(live.write_tuplet(1, 0, 3, 2, 'eighth', [{'pitches': ['C4']}, {'rest': True}, {'pitches': ['E4']}], 1, 1)['echo'], 'tuplet')
        self.assertEqual(live.add_articulations(1, [{'kind': 'staccato', 'beat': 0}, {'kind': 'fermata', 'beat': 3}], 1, 1)['echo'], 'articulations')
        self.assertEqual(live.set_clef(2, 'bass', 1)['args']['clef'], 'bass')
        self.assertTrue(live.write_measure(1, [{"duration": "quarter", "pitches": ["C4"]}], 1, 1)["args"]["rules"])
        self.assertFalse(live.write_measure(1, [{"duration": "quarter", "pitches": ["C4"]}], 1, 1, notation_rules=False)["args"]["rules"])
        rules = live.apply_notation_rules(2, 4, 1, None, True, False, True)
        self.assertEqual((rules["args"]["measure_from"], rules["args"]["measure_to"], rules["args"]["beams"], rules["args"]["stems"], rules["args"]["reset"]), (2, 4, True, False, True))
        with self.assertRaises(MuseScoreError):
            live.apply_notation_rules(3, 2, 1, None, True, True, False)
        with self.assertRaises(MuseScoreError):
            live.apply_notation_rules(1, None, 1, None, False, False, False)
        self.assertEqual(live.respell_notes(1, [{'beat': 0, 'spellings': ['Db', 'F#']}], 1, 1)['echo'], 'respell')
        self.assertEqual(live.set_style({'staffDistance': 7.5})['echo'], 'style_set')
        self.assertEqual(live.get_style(['pageWidth'])['echo'], 'style_get')
        self.assertEqual(live.format_notes(1, [{'beat': 0, 'color': '#ff0000', 'stem': 'up'}], 1, 1)['echo'], 'format')
        self.assertEqual(live.add_connection('tie', 1, 0, 1, 1, None, None)['echo'], 'connect')
        self.assertEqual(live.add_connection('slur', 1, 0, 1, 1, 2, 1)['echo'], 'connect')
        self.assertEqual(live.insert_frame('vbox', 1)['echo'], 'frame')
        self.assertEqual(live.add_ornaments(1, [{'kind': 'tremolo_16th', 'beat': 0}, {'kind': 'arpeggio_up', 'beat': 1}], 1, 1)['echo'], 'ornaments')
        self.assertEqual(live.set_layout(2, 'page', 1.5)['echo'], 'layout')
        self.assertEqual(live.set_part(1, False, 0, 64)['echo'], 'part')
        self.assertEqual(live.add_fingering(1, [{'beat': 0, 'text': '3'}], 1, 1)['echo'], 'fingering')
        self.assertEqual(live.set_measure(2, 5, True)['args']['number_offset'], 5)
        self.assertEqual(live.set_staff(1, True, '#336699')['echo'], 'staff')
        self.assertEqual(live.read_selection()["echo"], "selection")
        self.assertEqual(live.set_staff(2, None, None, False)['args']['visible'], False)
        self.assertEqual(live.set_layout(2, 'section', None)['args']['line_break'], 'section')
        self.assertEqual(live.mark_sections([{'measure': 1, 'name': 'Intro'}, {'measure': 5, 'name': 'Verse', 'section_break': True}])['sections'][1]['section_break'], True)
        self.assertEqual(live.add_navigation([{'measure': 1, 'kind': 'segno'}, {'measure': 4, 'kind': 'ds_al_coda'}])['echo'], 'navigation')
        self.assertEqual(live.remove_annotations(1, ['chord_symbol', 'marker'], 1, None)['echo'], 'remove_annotations')
        self.assertEqual(live.move_annotation(1, 0, 'dynamic', 2, 1, 1)['args']['to_beat'], 1)
        self.assertEqual(live.add_articulations(1, [{'kind': 'up_bow', 'beat': 0}], 1, 1)['echo'], 'articulations')

    def test_invalid_input_never_reaches_plugin(self):
        before = len(self.plugin.seen)
        bad = [lambda: live.set_lyrics(1, [], 1, 1, 1), lambda: live.set_lyrics(1, ["a\nb"], 1, 1, 1),
               lambda: live.set_chord_symbols(1, [{"beat": -1, "text": "C"}], 1), lambda: live.set_chord_symbols(1, [{"beat": 0, "text": ""}], 1),
               lambda: live.set_key_signature(1, 9),
               lambda: live.append_measures(0), lambda: live.delete_range(3, 2, 1, None),
               lambda: live.add_markings(1, [{"kind": "tempo", "beat": 0}], 1), lambda: live.add_markings(1, [{"kind": "bogus", "beat": 0, "text": "x"}], 1),
               lambda: live.set_metadata({"bad key": "x"}), lambda: live.set_time_signature(1, 4, 3), lambda: live.set_repeats(1, None, None, None), lambda: live.set_repeats(1, None, True, 1), lambda: live.add_instrument('Bad Id!'), lambda: live.set_staff(1, None, None), lambda: live.set_staff(1, None, 'blue'), lambda: live.add_fingering(1, [{'beat': 0, 'text': 'toolongtext'}], 1, 1), lambda: live.add_fingering(1, [{'beat': 0, 'text': '1', 'note': 0}], 1, 1), lambda: live.set_measure(1, None, None), lambda: live.set_layout(1, None, None), lambda: live.set_layout(1, None, 9), lambda: live.set_part(1, None, None, None), lambda: live.set_part(1, None, 200, None), lambda: live.add_ornaments(1, [{'kind': 'trill', 'beat': 0}], 1, 1), lambda: live.format_notes(1, [{'beat': 0}], 1, 1), lambda: live.format_notes(1, [{'beat': 0, 'color': 'red'}], 1, 1), lambda: live.format_notes(1, [{'beat': 0, 'head': 'star'}], 1, 1), lambda: live.get_style([]), lambda: live.get_style(['bad key']), lambda: live.set_style({'pageWidth': [1]}), lambda: live.set_style({'a;b': 1}), lambda: live.respell_notes(1, [{'beat': 0, 'spellings': ['H']}], 1, 1), lambda: live.respell_notes(1, [{'beat': 0, 'spellings': ['Cbbb']}], 1, 1), lambda: live.add_articulations(1, [{'kind': 'nope', 'beat': 0}], 1, 1), lambda: live.set_clef(1, 'violin', 1), lambda: live.write_tuplet(1, 0, 3, 2, 'eighth', [{}, {}], 1, 1), lambda: live.write_tuplet(1, 0, 3, 3, 'eighth', [{}, {}, {}], 1, 1), lambda: live.set_pitch(1, 0, [200], 1, 1), lambda: live.mark_sections([]), lambda: live.mark_sections([{'measure': 1, 'name': 'x', 'section_break': True}]), lambda: live.mark_sections([{'measure': 3, 'name': ''}]), lambda: live.set_layout(1, 'chapter', None), lambda: live.add_connection('trill', 1, 0, 1, 1, None, None), lambda: live.add_connection('slur', 1, 0, 1, 1, None, None), lambda: live.add_connection('slur', 2, 0, 1, 1, 1, 0), lambda: live.insert_frame('box', 1), lambda: live.add_navigation([]), lambda: live.add_navigation([{'measure': 1, 'kind': 'trill'}]), lambda: live.remove_annotations(1, [], 1, None), lambda: live.remove_annotations(1, ['lyrics'], 1, None), lambda: live.remove_annotations(1, ['dynamic'], 1, 99), lambda: live.move_annotation(1, 0, 'marker', 2, 1, 1), lambda: live.move_annotation(1, 0, 'dynamic', 2, -1, 1)]
        for call in bad:
            with self.assertRaises(MuseScoreError):
                call()
        self.assertEqual(len(self.plugin.seen), before)


class CopyMeasuresTests(unittest.TestCase):
    def setUp(self):
        self.bridge = live.LiveBridge(port=0)
        live.BRIDGE, self._old = self.bridge, live.BRIDGE
        self.bridge.start()
        self.calls = []

        def handler(command):
            self.calls.append(command)
            if command["op"] == "read":
                return {"events": [{"measure": 1, "beat": 0, "type": "chord", "pitches": [60], "ticks": 720},
                                   {"measure": 1, "beat": 1.5, "type": "chord", "pitches": [64], "ticks": 240},
                                   {"measure": 1, "beat": 2, "type": "rest", "ticks": 960}]}
            return {"ok": True}

        self.plugin = FakePlugin(self.bridge.port, handler)
        self.plugin.start()
        time.sleep(0.3)

    def tearDown(self):
        self.plugin.running = False
        time.sleep(0.2)
        live.BRIDGE = self._old
        self.bridge.stop()

    def test_copy_rewrites_events(self):
        result = live.copy_measures(1, 1, 3, 1, 1)
        self.assertEqual(result["copied_measures"], 1)
        write = [c for c in self.calls if c["op"] == "write"][0]["args"]
        self.assertEqual(write["measure"], 3)
        self.assertEqual([(e["duration"], e["dots"], e.get("rest", False)) for e in write["events"]], [("quarter", 1, False), ("eighth", 0, False), ("half", 0, True)])

    def test_copy_text_annotations(self):
        self.plugin.handler = lambda command: ({"events": [
            {"measure": 1, "beat": 0, "type": "chord", "pitches": [60], "ticks": 480, "chord_symbols": ["C"], "lyrics": [{"verse": 1, "text": "La"}, {"verse": 2, "text": "Du"}],
             "markings": [{"kind": "Dynamic", "text": "mf"}, {"kind": "Tempo", "text": "Allegro"}]},
            {"measure": 1, "beat": 1, "type": "chord", "pitches": [62], "ticks": 480, "chord_symbols": ["G7"], "lyrics": [{"verse": 1, "text": "le"}]},
            {"measure": 1, "beat": 2, "type": "rest", "ticks": 960}]} if command["op"] == "read" else self.calls.append(command) or {"ok": True})
        result = live.copy_measures(1, 1, 3, 1, 1)
        ops = {c["op"]: c["args"] for c in self.calls}
        self.assertEqual(self.calls[1]["op"], "remove_annotations")   # target is cleared before the marks are added
        self.assertEqual([s["text"] for s in ops["chords"]["symbols"]], ["C", "G7"])
        self.assertEqual([c["args"]["syllables"] for c in self.calls if c["op"] == "lyrics"], [["La", "le"], ["Du", ""]])
        self.assertEqual(ops["markings"]["items"], [{"kind": "dynamic", "beat": 0, "text": "mf"}])
        self.assertEqual(result["copied"], {"tuplets": 0, "articulations": 0, "chord_symbols": 2, "lyrics": 3, "markings": 1})
        self.assertEqual(result["not_copied"], ["Tempo (bpm not readable)"])
        self.calls.clear()
        live.copy_measures(1, 1, 3, 1, 1, with_text=False)
        self.assertEqual([c["op"] for c in self.calls], ["write"])

    def test_copy_tuplets_articulations_tempo(self):
        triplet = {"actual": 3, "normal": 2, "start_beat": 1}  # tuplet notes carry their written length (eighth = 240 ticks)
        self.plugin.handler = lambda command: ({"events": [
            {"measure": 1, "beat": 0, "type": "chord", "pitches": [60], "ticks": 480, "articulation_kinds": ["staccato", "accent"],
             "markings": [{"kind": "Tempo", "text": "Andante", "bpm": 72}, {"kind": "Fermata", "text": ""}]},
            {"measure": 1, "beat": 1, "type": "chord", "pitches": [62], "ticks": 240, "tuplet": triplet},
            {"measure": 1, "beat": 1.3333, "type": "rest", "ticks": 240, "tuplet": triplet},
            {"measure": 1, "beat": 1.6667, "type": "chord", "pitches": [64, 67], "ticks": 240, "tuplet": triplet, "articulation_kinds": ["tenuto"]},
            {"measure": 1, "beat": 2, "type": "rest", "ticks": 960}]} if command["op"] == "read" else self.calls.append(command) or {"ok": True})
        result = live.copy_measures(1, 1, 5, 1, 1)
        self.assertEqual(result["copied"], {"tuplets": 1, "articulations": 4, "chord_symbols": 0, "lyrics": 0, "markings": 1})
        write = next(c["args"] for c in self.calls if c["op"] == "write")
        self.assertEqual([(e["duration"], e["rest"]) for e in write["events"]], [("quarter", False), ("quarter", True), ("half", True)])
        tuplet = next(c["args"] for c in self.calls if c["op"] == "tuplet")
        self.assertEqual((tuplet["measure"], tuplet["beat"], tuplet["actual"], tuplet["normal"], tuplet["base"]), (5, 1, 3, 2, "eighth"))
        self.assertEqual([e["rest"] for e in tuplet["events"]], [False, True, False])
        self.assertEqual(tuplet["events"][2]["pitches"], [64, 67])
        arts = next(c["args"] for c in self.calls if c["op"] == "articulations")
        self.assertEqual(arts["items"], [{"kind": "staccato", "beat": 0}, {"kind": "accent", "beat": 0}, {"kind": "tenuto", "beat": 1.6667}, {"kind": "fermata", "beat": 0}])
        marks = next(c["args"] for c in self.calls if c["op"] == "markings")
        self.assertEqual(marks["items"], [{"kind": "tempo", "beat": 0, "bpm": 72, "text": "Andante"}])
        self.assertNotIn("not_copied", result)

    def test_overlap_and_tuplets_rejected(self):
        with self.assertRaises(MuseScoreError):
            live.copy_measures(1, 2, 2, 1, 1)
        self.calls.clear()
        self.plugin.handler = lambda command: {"events": [{"measure": 1, "beat": 0, "type": "chord", "pitches": [60], "ticks": 160}]}
        with self.assertRaises(MuseScoreError):
            live.copy_measures(1, 1, 3, 1, 1)
