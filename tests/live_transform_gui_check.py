"""Manual end-to-end check: transformations and voices (needs MuseScore + started plugin; run on a copy).

Usage: python tests/live_transform_gui_check.py [seconds_to_keep_the_server_running]
Start the plugin, click the 'Partitur' tab and a note once (see docs/LIMITS.md) before running.
"""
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
            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")

            async def call(name, args=None):
                res = await s.call_tool(name, args or {})
                print(f"{name} -> {'ERROR ' if res.is_error else ''}{res.content[0].text.replace(chr(10), ' ')[:160]}", flush=True)
                return res

            async def show(label, voice=1):
                res = await s.call_tool("live_read", {"measure_from": 1, "measure_to": 4, "staff": 1, "voice": voice})
                events = json.loads(res.content[0].text)["events"]
                print(label, [(e["measure"], e["beat"], "+".join(e.get("names", [])) or e["type"], e["quarters"]) for e in events], flush=True)

            q = lambda *p: {"pitches": list(p), "duration": "quarter"}
            await call("live_append_measures", {"count": 2})
            await call("live_write_measure", {"measure": 1, "events": [q("C4"), q("D4"), q("E4"), q("F4")]})
            await call("live_write_measure", {"measure": 2, "events": [q("G4"), q("A4"), q("B4"), q("C5")]})
            await show("start")
            await call("live_transform_measures", {"measure_from": 1, "measure_to": 2, "operation": "retrograde"})
            await show("retrograde")
            await call("live_transform_measures", {"measure_from": 1, "measure_to": 2, "operation": "invert", "axis": "C5"})
            await show("invert")
            await call("live_transform_measures", {"measure_from": 1, "measure_to": 2, "operation": "augment"})
            await show("augment")
            await call("live_transform_measures", {"measure_from": 1, "measure_to": 4, "operation": "diminish"})
            await show("diminish")
            await call("live_write_measure", {"measure": 1, "events": [q("C5"), q("D5"), q("E5"), q("F5")]})
            await call("live_write_measure", {"measure": 1, "voice": 2, "events": [q("C4"), q("D4"), q("E4"), q("F4")]})
            await call("live_rearrange_voices", {"measure_from": 1, "measure_to": 1, "mode": "merge", "voice": 1, "other_voice": 2})
            await show("merged")
            await call("live_rearrange_voices", {"measure_from": 1, "measure_to": 1, "mode": "split", "voice": 1, "other_voice": 2})
            await show("split v1")
            await show("split v2", 2)
            if len(sys.argv) > 1:
                await asyncio.sleep(float(sys.argv[1]))
            await call("live_clear_voice", {"measure_from": 1, "measure_to": 1, "voice": 2})
            await show("cleared v2", 2)


asyncio.run(main())
