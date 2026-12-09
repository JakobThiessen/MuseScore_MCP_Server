"""Manual end-to-end check: live lyrics / chord symbols / key signature (needs MuseScore + started plugin, waits 150 s).

Verification reads the score back with live_run_script (toolset 'script' is enabled for this check only).
"""
import asyncio
import json
import os
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]

READ_BACK = """
var out = {lyrics: [], chords: [], keysigs: 0};
var m = curScore.firstMeasure, i = 1;
while (m) {
  for (var seg = m.firstSegment; seg && (!m.nextMeasure || seg.tick < m.nextMeasure.firstSegment.tick); seg = seg.next) {
    var e = seg.elementAt(0);
    if (e && e.type === Element.CHORD && e.lyrics) for (var l = 0; l < e.lyrics.length; l++) out.lyrics.push([i, e.lyrics[l].verse + 1, e.lyrics[l].text]);
    if (e && e.type === Element.KEYSIG) out.keysigs++;
    for (var a = 0; a < seg.annotations.length; a++) if (seg.annotations[a].type === Element.HARMONY) out.chords.push([i, seg.annotations[a].text]);
  }
  m = m.nextMeasure; i++;
}
return out;
"""


def payload(result):
    return {"error": result.content[0].text} if result.is_error else json.loads(result.content[0].text)


async def main():
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), MUSESCORE_MCP_TOOLSETS="script")
    params = StdioServerParameters(command=sys.executable, args=["-m", "musescore_mcp.server"], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            call = lambda name, args={}: session.call_tool(name, args)
            status = payload(await call("live_status"))
            deadline = time.time() + 150
            while not status["connected"] and time.time() < deadline:
                await asyncio.sleep(1)
                status = payload(await call("live_status"))
            assert status["connected"], "plugin never connected"
            read_back = lambda: call("live_run_script", {"code": READ_BACK})
            base = payload(await read_back())
            print("base:", base, flush=True)
            print("lyrics:", payload(await call("live_set_lyrics", {"measure": 1, "syllables": ["Do", "Re", "Mi", "Fa"], "verse": 2})), flush=True)
            print("chords:", payload(await call("live_set_chord_symbols", {"measure": 1, "symbols": [{"beat": 0, "text": "Am"}, {"beat": 2, "text": "G7"}]})), flush=True)
            bad = await call("live_set_chord_symbols", {"measure": 1, "symbols": [{"beat": 0.5, "text": "C"}]})
            print("bad beat rejected:", bad.is_error, bad.content[0].text[:170], flush=True)
            print("key:", payload(await call("live_set_key_signature", {"measure": 2, "fifths": -3})), flush=True)
            via_read = payload(await call("live_read", {"measure_from": 1, "measure_to": 1}))
            first = via_read["events"][0]
            print("live_read first event:", first.get("lyrics"), first.get("chord_symbols"), flush=True)
            assert [l["text"] for l in first["lyrics"]] == ["La", "Do"] and first["chord_symbols"] == ["C", "Am"], first
            assert via_read["events"][2]["chord_symbols"] == ["G7"], via_read["events"][2]
            changed = payload(await read_back())
            print("changed:", changed, flush=True)
            for _ in range(3):   # key, chords, lyrics (the rejected chord call changes nothing)
                await call("live_undo")
            restored = payload(await read_back())
            print("restored:", restored, "equals base:", restored == base, flush=True)
            await asyncio.sleep(1)

asyncio.run(main())
