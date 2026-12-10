"""Manual check of live_beam_over_rests (MuseScore 4.7+, plugin started, on a COPY of any score with a free measure 1).
Writes 16th, 16th rest, 8th, quarter, half rest into measure 1, beams over the rests and prints the result; look at measure 1
(16th + rest + eighth should be one beam) and check the saved file."""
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
            ev = [{"duration": "16th", "pitches": ["C5"]}, {"duration": "16th", "rest": True}, {"duration": "eighth", "pitches": ["E5"]},
                  {"duration": "quarter", "pitches": ["G5"]}, {"duration": "half", "rest": True}]
            res = await s.call_tool("live_write_measure", {"measure": 1, "events": ev})
            print("write", res.is_error, res.content[0].text[:120].replace("\n", " "))
            res = await s.call_tool("live_beam_over_rests", {"measure_from": 1})
            print("beam", res.is_error, res.content[0].text[:200].replace("\n", " "))
            await asyncio.sleep(float(os.environ.get("HOLD", "0")))
            return res.is_error


sys.exit(1 if asyncio.run(main()) else 0)
