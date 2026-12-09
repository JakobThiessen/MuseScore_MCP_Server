"""Manual end-to-end check of the live backend: needs MuseScore with a score open and the plugin started.

Run:  python tests/live_gui_check.py   (waits up to 120 s for the plugin to connect, then edits measure 2 and undoes it)
"""
import asyncio
import json
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def payload(result):
    text = result.content[0].text
    return json.loads(text) if not result.is_error else {"error": text}


async def main():
    params = StdioServerParameters(command=sys.executable, args=["-m", "musescore_mcp.server"], env={"PYTHONPATH": str(ROOT / "src")})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            status = payload(await session.call_tool("live_status", {}))
            print("status", status, flush=True)
            deadline = time.time() + 120
            while not status["connected"] and time.time() < deadline:
                await asyncio.sleep(1)
                status = payload(await session.call_tool("live_status", {}))
            assert status["connected"], "plugin never connected"
            print("connected", status["plugin"], flush=True)
            print("info", payload(await session.call_tool("live_info", {})), flush=True)
            before = payload(await session.call_tool("live_read", {"measure_from": 1, "measure_to": 2}))
            print("before", json.dumps(before), flush=True)
            first = payload(await session.call_tool("live_read", {"measure_from": 1, "measure_to": 1}))
            assert [e["measure"] for e in first["events"]] == [1, 1, 1, 1], first   # measure 1 only (C D E F)
            written = payload(await session.call_tool("live_write_measure", {"measure": 2, "events": [
                {"pitches": ["C5", "E5"], "duration": "half"}, {"pitches": ["G4"], "duration": "quarter"}, {"rest": True, "duration": "quarter"}]}))
            print("write", written, flush=True)
            after = payload(await session.call_tool("live_read", {"measure_from": 2, "measure_to": 2}))
            print("after", json.dumps(after), flush=True)
            too_long = await session.call_tool("live_write_measure", {"measure": 2, "events": [{"pitches": ["C4"], "duration": "whole"}, {"pitches": ["C4"], "duration": "quarter"}]})
            print("too_long error:", too_long.is_error, too_long.content[0].text[:160], flush=True)
            print("undo", payload(await session.call_tool("live_undo", {})), flush=True)
            restored = payload(await session.call_tool("live_read", {"measure_from": 1, "measure_to": 2}))
            print("restored equals before:", restored == before, json.dumps(restored), flush=True)
            await asyncio.sleep(1)

asyncio.run(main())
