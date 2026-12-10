"""Manual check of live_remove_articulations and live_add_label (MuseScore 4.7+, plugin started, on a COPY with a free measure 1).
Writes four quarter notes, adds staccato/accent/fermata, removes staccato and the fermata, adds a label; save and inspect the file."""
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
            failed = False

            async def call(name, args, expect_error=False):
                nonlocal failed
                res = await s.call_tool(name, args)
                print(name, "ERROR" if res.is_error else "ok", res.content[0].text[:160].replace("\n", " "), flush=True)
                failed |= res.is_error != expect_error

            ev = [{"duration": "quarter", "pitches": [p]} for p in ("C5", "D5", "E5", "F5")]
            await call("live_write_measure", {"measure": 1, "events": ev})
            await call("live_add_articulations", {"measure": 1, "items": [{"beat": 0, "kind": "staccato"}, {"beat": 1, "kind": "accent"}, {"beat": 2, "kind": "fermata"}, {"beat": 3, "kind": "staccato"}]})
            await call("live_remove_articulations", {"measure_from": 1, "kinds": ["staccato", "fermata"]})
            await call("live_remove_articulations", {"measure_from": 1, "kinds": ["bogus"]}, expect_error=True)
            await call("live_add_label", {"measure": 1, "text": "Intro", "beat": 0, "background": "#ffd0d0"})
            await call("live_add_label", {"measure": 1, "text": "x", "background": "red"}, expect_error=True)
            return failed


sys.exit(1 if asyncio.run(main()) else 0)
