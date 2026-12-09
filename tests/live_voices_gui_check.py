"""Manual end-to-end check: voices and respelling (needs MuseScore + started plugin; run on a copy)."""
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

            async def call(name, args=None, show=True):
                res = await s.call_tool(name, args or {})
                if show:
                    print(f"{name} -> {'ERROR ' if res.is_error else ''}{res.content[0].text.replace(chr(10), ' ')[:220]}", flush=True)
                return res

            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            q = lambda p, d="quarter": {"pitches": [p], "duration": d}
            await call("live_write_measure", {"measure": 1, "events": [q("C#5"), q("D5"), q("F#5"), q("A5")]})
            await call("live_write_measure", {"measure": 1, "voice": 2, "events": [q("C4", "half"), q("G3", "half")]})
            await call("live_respell_notes", {"measure": 1, "items": [{"beat": 0, "spellings": ["Db"]}, {"beat": 2, "spellings": ["Gb"]}]})
            await call("live_respell_notes", {"measure": 1, "items": [{"beat": 1, "spellings": ["Eb"]}]})
            for v in (1, 2):
                res = await call("live_read", {"measure_from": 1, "measure_to": 1, "voice": v}, show=False)
                print("voice", v, [(e["beat"], e.get("spelling"), e["quarters"]) for e in json.loads(res.content[0].text)["events"]])
            await call("live_undo")


asyncio.run(main())
