"""Manual end-to-end check: style/page layout (needs MuseScore + started plugin; run on a copy)."""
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
                print(f"{name} {json.dumps(args or {})[:100]} -> {'ERROR ' if res.is_error else ''}{res.content[0].text.replace(chr(10), ' ')[:230]}", flush=True)

            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            await call("live_get_style", {"keys": ["pageWidth", "pageHeight", "staffDistance", "lyricsPlacement", "musicalSymbolFont"]})
            await call("live_set_style", {"values": {"staffDistance": 8, "pageWidth": 8.5, "pageHeight": 11}})
            await call("live_get_style", {"keys": ["staffDistance", "pageWidth", "pageHeight"]})
            await call("live_get_style", {"keys": ["noSuchStyleKey"]})
            await call("live_set_style", {"values": {"staffDistance": 9, "noSuchStyleKey": 1}})
            await call("live_set_style", {"values": {"staffDistance": "wide"}})
            await call("live_get_style", {"keys": ["staffDistance"]})
            await call("live_undo")
            await call("live_get_style", {"keys": ["staffDistance", "pageWidth"]})


asyncio.run(main())
