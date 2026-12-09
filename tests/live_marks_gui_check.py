"""Manual end-to-end check: articulations, fermata, clef (needs MuseScore + started plugin; run on a copy)."""
import asyncio, json, os, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main():
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    async with stdio_client(StdioServerParameters(command=sys.executable, args=["-m", "musescore_mcp.server"], env=env)) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()

            async def call(name, args=None):
                res = await s.call_tool(name, args or {})
                print(f"{name} -> {'ERROR ' if res.is_error else ''}{res.content[0].text.replace(chr(10), ' ')[:240]}", flush=True)

            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            await call("live_write_measure", {"measure": 1, "events": [{"pitches": ["C4"], "duration": "quarter"}, {"pitches": ["E4"], "duration": "quarter"},
                                                                       {"rest": True, "duration": "quarter"}, {"pitches": ["G4"], "duration": "quarter"}]})
            await call("live_add_articulations", {"measure": 1, "items": [{"kind": "staccato", "beat": 0}, {"kind": "accent", "beat": 1}, {"kind": "fermata", "beat": 2}, {"kind": "tenuto", "beat": 3}]})
            await call("live_add_articulations", {"measure": 1, "items": [{"kind": "staccato", "beat": 2}]})
            await call("live_set_clef", {"measure": 2, "clef": "bass"})
            res = await s.call_tool("live_read", {"measure_from": 1, "measure_to": 1})
            for e in json.loads(res.content[0].text)["events"]:
                print(e["beat"], e["type"], e.get("names"), "articulations:", e.get("articulations"), "markings:", e.get("markings"))


asyncio.run(main())
