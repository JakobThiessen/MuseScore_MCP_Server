"""Manual end-to-end check: tie, slur, grace notes, frames (4.7.8; click into the score window after starting the plugin) (needs MuseScore + started plugin; run on a copy)."""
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
                return res

            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            q = lambda p, d="quarter": {"pitches": [p], "duration": d}
            await call("live_write_measure", {"measure": 1, "events": [q("C4"), q("C4"), q("D4"), q("E4")]})
            await call("live_add_connection", {"kind": "tie", "measure": 1, "beat": 0})
            await call("live_add_connection", {"kind": "tie", "measure": 1, "beat": 2})  # must be rejected: next pitch differs
            await call("live_add_connection", {"kind": "acciaccatura", "measure": 1, "beat": 2})
            await call("live_add_connection", {"kind": "slur", "measure": 1, "beat": 2, "end_measure": 1, "end_beat": 3})
            await call("live_insert_frame", {"kind": "vbox", "measure": 2})
            res = await s.call_tool("live_read", {"measure_from": 1, "measure_to": 1})
            for e in json.loads(res.content[0].text)["events"]:
                print(e["beat"], e.get("names") or e["type"], e["quarters"])


asyncio.run(main())
