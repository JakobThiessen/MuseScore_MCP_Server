"""Manual end-to-end check: insert measures, tie (same pitch only), slur (needs MuseScore + started plugin)."""
import asyncio, json, os, sys, time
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
                print(f"{name} {json.dumps(args or {})[:120]} -> {('ERROR ' if res.is_error else '') + res.content[0].text.replace(chr(10), ' ')[:260]}", flush=True)
                return res

            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            await call("live_info")
            await call("live_insert_measures", {"measure": 1, "count": 2})
            await call("live_info")
            await call("live_insert_measures", {"measure": 99, "count": 1})
            await call("live_info")
            await call("live_write_measure", {"measure": 1, "events": [
                {"pitches": ["C4"], "duration": "quarter"}, {"pitches": ["C4"], "duration": "quarter"},
                {"pitches": ["E4"], "duration": "quarter"}, {"pitches": ["G4"], "duration": "quarter"}]})
            await call("live_read", {"measure_from": 1, "measure_to": 1})
            await call("live_set_repeats", {"measure": 1, "repeat_start": True})
            await call("live_set_repeats", {"measure": 2, "repeat_end": True, "count": 3})
            await call("live_add_instrument", {"instrument_id": "violin"})
            await call("live_add_instrument", {"instrument_id": "no-such-instrument"})
            await call("live_info")
            await call("live_undo")
            await call("live_undo")
            await call("live_info")
            await call("live_read", {"measure_from": 1, "measure_to": 1})


asyncio.run(main())
