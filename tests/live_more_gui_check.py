"""Manual end-to-end check of live_set_part (midi_program), live_color_range, live_set_measures_per_system, live_select_measures and
live_collapse_repeat. Needs MuseScore 4.7+ with a copy of a 10-measure score whose measures 1-2 equal 3-4 (e.g. C D C D ...), the
plugin started and the MuseScore main window ACTIVE for the delete step (PAUSE_BEFORE_DELETE seconds to click into the score).
Run on a copy; then save and inspect the file."""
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
            for _ in range(240):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")

            async def call(name, args):
                res = await s.call_tool(name, args)
                print(name, "ERROR" if res.is_error else "ok", res.content[0].text[:300].replace("\n", " "), flush=True)
                return res.is_error

            failed = False
            failed |= await call("live_set_part", {"part": 1, "midi_program": 40})
            failed |= not await call("live_set_part", {"part": 1, "midi_program": 300})
            failed |= await call("live_color_range", {"measure_from": 5, "measure_to": 6, "color": "#cc0000", "what": ["notes", "rests", "barlines"]})
            failed |= await call("live_color_range", {"measure_from": 6, "measure_to": 6})
            failed |= await call("live_set_measures_per_system", {"measure_from": 1, "measure_to": 10, "per_system": 2})
            failed |= await call("live_select_measures", {"measure_from": 2, "measure_to": 3})
            failed |= await call("live_select_measures", {"clear": True})
            failed |= not await call("live_collapse_repeat", {"first_from": 1, "first_to": 2, "repeat_from": 4})   # not directly after
            failed |= not await call("live_collapse_repeat", {"first_from": 2, "first_to": 3, "repeat_from": 4})   # passages differ
            await asyncio.sleep(float(os.environ.get("PAUSE_BEFORE_DELETE", "0")))
            failed |= await call("live_collapse_repeat", {"first_from": 1, "first_to": 2, "repeat_from": 3})
            return failed


sys.exit(1 if asyncio.run(main()) else 0)
