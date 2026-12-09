"""Manual end-to-end check: tuplets (needs MuseScore + started plugin, fresh copy of tests/data/simple.musicxml)."""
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
                text = res.content[0].text
                print(f"{name} -> {'ERROR ' if res.is_error else ''}{text.replace(chr(10), ' ')[:240]}", flush=True)
                return res

            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            await call("live_write_tuplet", {"measure": 1, "beat": 0, "actual": 3, "normal": 2, "base": "eighth",
                                             "events": [{"pitches": ["C4"]}, {"pitches": ["E4"]}, {"pitches": ["G4", "C5"]}]})
            await call("live_write_tuplet", {"measure": 1, "beat": 2, "actual": 5, "normal": 4, "base": "16th",
                                             "events": [{"pitches": ["D4"]}, {"rest": True}, {"pitches": ["F4"]}, {"pitches": ["A4"]}, {"pitches": ["B4"]}]})
            res = await s.call_tool("live_read", {"measure_from": 1, "measure_to": 1})
            for e in json.loads(res.content[0].text)["events"]:
                print(e["beat"], e["type"], e.get("names"), round(e["quarters"], 3))
            await call("live_write_tuplet", {"measure": 1, "beat": 0.5, "actual": 3, "normal": 2, "base": "eighth", "events": [{}, {}, {}]})
            await call("live_undo")
            await call("live_undo")


asyncio.run(main())
