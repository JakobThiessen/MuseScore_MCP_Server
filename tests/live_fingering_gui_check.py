"""Manual end-to-end check: fingering and measure numbering (needs MuseScore + started plugin; run on a copy)."""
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
                print(f"{name} -> {'ERROR ' if res.is_error else ''}{res.content[0].text.replace(chr(10), ' ')[:200]}", flush=True)

            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            q = lambda p: {"pitches": p if isinstance(p, list) else [p], "duration": "quarter"}
            await call("live_write_measure", {"measure": 1, "events": [q("C4"), q("D4"), q(["E4", "G4"]), q("F4")]})
            await call("live_add_fingering", {"measure": 1, "items": [{"beat": 0, "text": "1"}, {"beat": 1, "text": "2"}, {"beat": 2, "text": "5", "note": 2}]})
            await call("live_add_fingering", {"measure": 1, "items": [{"beat": 0.5, "text": "9"}]})
            await call("live_set_measure", {"measure": 1, "exclude_from_count": True})
            await call("live_set_measure", {"measure": 2, "number_offset": 10})
            res = await s.call_tool("live_read", {"measure_from": 1, "measure_to": 1})
            for e in json.loads(res.content[0].text)["events"]:
                print(e["beat"], e["names"], e.get("fingering"))


asyncio.run(main())
