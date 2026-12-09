"""Manual end-to-end check: note formatting (needs MuseScore + started plugin; run on a copy)."""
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
                print(f"{name} -> {'ERROR ' if res.is_error else ''}{res.content[0].text.replace(chr(10), ' ')[:220]}", flush=True)

            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            q = lambda p: {"pitches": [p], "duration": "eighth"}
            await call("live_write_measure", {"measure": 1, "events": [q("C5"), q("D5"), q("E5"), q("F5"), q("G5"), q("A5"), q("B5"), q("C6")]})
            await call("live_format_notes", {"measure": 1, "items": [
                {"beat": 0, "color": "#ff0000"}, {"beat": 0.5, "head": "cross"}, {"beat": 1, "head": "diamond", "color": "#0000ff"},
                {"beat": 1.5, "stem": "down"}, {"beat": 2, "visible": False}, {"beat": 3, "beam": "none"}]})
            res = await s.call_tool("live_read", {"measure_from": 1, "measure_to": 1})
            for e in json.loads(res.content[0].text)["events"]:
                print(e["beat"], e["names"], e.get("format"))
            await call("live_format_notes", {"measure": 1, "items": [{"beat": 0.25, "color": "#00ff00"}]})


asyncio.run(main())
