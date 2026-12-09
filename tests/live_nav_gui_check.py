"""Manual end-to-end check: navigation marks, removing/moving annotations, bowings (needs MuseScore + plugin; run on a copy)."""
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
            await call("live_add_navigation", {"items": [{"measure": 1, "kind": "segno"}, {"measure": 2, "kind": "ds_al_coda"}, {"measure": 2, "kind": "coda"}]})
            await call("live_add_markings", {"measure": 1, "items": [{"kind": "staff_text", "beat": 1, "text": "pizz."}, {"kind": "dynamic", "beat": 2, "text": "mf"}]})
            await call("live_add_articulations", {"measure": 1, "items": [{"kind": "up_bow", "beat": 0}, {"kind": "down_bow", "beat": 2}]})
            await call("live_move_annotation", {"measure": 1, "beat": 1, "kind": "staff_text", "to_measure": 1, "to_beat": 3})
            await call("live_move_annotation", {"measure": 1, "beat": 0, "kind": "dynamic", "to_measure": 1, "to_beat": 1})   # must fail: no dynamic there
            await call("live_move_annotation", {"measure": 1, "beat": 3, "kind": "staff_text", "to_measure": 1, "to_beat": 0.5})   # must fail: no note there
            await call("live_remove_annotations", {"measure": 1, "kinds": ["chord_symbol"]})
            await call("live_read", {"measure_from": 1, "measure_to": 2})
            await call("live_remove_annotations", {"measure": 2, "kinds": ["marker", "jump"]})
            await call("live_remove_annotations", {"measure": 1, "kinds": ["dynamic"], "beat": 2})


asyncio.run(main())
