"""Manual end-to-end check: layout breaks, stretch, parts (needs MuseScore + started plugin; run on a copy)."""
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
                print(f"{name} {json.dumps(args or {})[:90]} -> {'ERROR ' if res.is_error else ''}{res.content[0].text.replace(chr(10), ' ')[:260]}", flush=True)

            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            await call("live_info")
            await call("live_set_layout", {"measure": 1, "line_break": "line", "stretch": 1.5})
            await call("live_set_layout", {"measure": 1, "line_break": "page"})
            await call("live_set_layout", {"measure": 1, "line_break": "none", "stretch": 1})
            await call("live_add_instrument", {"instrument_id": "violin"})
            await call("live_set_part", {"part": 2, "volume": 70, "pan": 90})
            await call("live_set_part", {"part": 2, "show": False})
            await call("live_set_part", {"part": 2, "show": True})
            await call("live_set_part", {"part": 9, "volume": 10})
            await call("live_info")
            await call("live_undo")


asyncio.run(main())
