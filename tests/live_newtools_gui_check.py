"""Manual end-to-end check of the live tools delete_measures, add_spanners, set_barlines, set_ghost_notes and the instrument tools.

Needs MuseScore (4.7+) with a copy of a >= 10-measure score open, the MuseScore main window ACTIVE (time-delete needs it) and the
plugin started. Run on a copy; then save and inspect the file (see docs/LIMITS.md). Prints each result.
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
            for _ in range(240):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")

            async def call(name, args):
                res = await s.call_tool(name, args)
                text = res.content[0].text
                print(name, "ERROR" if res.is_error else "ok", text[:300], flush=True)
                return res.is_error

            failed = False
            failed |= await call("live_set_barlines", {"items": [{"measure": 1, "style": "double"}, {"measure": 2, "style": "dashed"}, {"measure": 3, "style": "final"}, {"measure": 4, "style": "dotted"}, {"measure": 9, "style": "heavy"}]})
            failed |= await call("live_add_spanners", {"hairpins": [{"kind": "crescendo", "measure": 1, "beat": 0, "to_measure": 1, "to_beat": 4}, {"kind": "diminuendo", "measure": 2, "beat": 0, "to_measure": 3, "to_beat": 0}],
                                                       "voltas": [{"measure": 9, "endings": [1]}, {"measure": 10, "endings": [2]}]})
            failed |= await call("live_set_ghost_notes", {"items": [{"measure": 1, "beat": 0}]})
            failed |= await call("live_add_instrument", {"instrument_id": "violin"})
            failed |= await call("live_add_instrument", {"instrument_id": "flute"})
            failed |= await call("live_rename_instrument", {"part": 2, "name": "Geige", "abbreviation": "Ge."})
            failed |= await call("live_move_instrument", {"part": 3, "to_part": 1})
            failed |= await call("live_remove_instrument", {"part": 2})
            await asyncio.sleep(float(os.environ.get("PAUSE_BEFORE_DELETE", "0")))  # time to click into the score so its window is active
            failed |= await call("live_delete_measures", {"measure_from": 5, "measure_to": 8})
            # error cases must be errors
            failed |= not await call("live_delete_measures", {"measure_from": 1, "measure_to": 50})
            failed |= not await call("live_remove_instrument", {"part": 9})
            return failed


sys.exit(1 if asyncio.run(main()) else 0)
