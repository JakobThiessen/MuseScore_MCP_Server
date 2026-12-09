"""Manual end-to-end check of the live editing tools (needs MuseScore + started plugin, waits 150 s).

Each step prints its result or error; nothing is asserted hard so one failing command does not hide the others.
Run only against a throw-away copy of a score.
"""
import asyncio
import json
import os
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def text(result):
    return ("ERROR " if result.is_error else "") + result.content[0].text.replace("\n", " ")[:400]


async def main():
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    params = StdioServerParameters(command=sys.executable, args=["-m", "musescore_mcp.server"], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def call(name, args=None):
                result = await session.call_tool(name, args or {})
                print(f"{name} {json.dumps(args or {})[:140]} -> {text(result)}", flush=True)
                return result

            deadline = time.time() + 150
            while time.time() < deadline:
                status = json.loads((await session.call_tool("live_status", {})).content[0].text)
                if status["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            await call("live_read", {"measure_from": 1, "measure_to": 2})
            await call("live_set_metadata", {"tags": {"composer": "Edit Check"}})
            await call("live_add_markings", {"measure": 1, "items": [
                {"kind": "tempo", "beat": 0, "bpm": 96}, {"kind": "dynamic", "beat": 0, "text": "mf"},
                {"kind": "rehearsal_mark", "beat": 0, "text": "A"}, {"kind": "staff_text", "beat": 1, "text": "dolce"}]})
            await call("live_read", {"measure_from": 1, "measure_to": 1})
            await call("live_add_tie", {"measure": 1, "beat": 0})
            await call("live_add_slur", {"measure_from": 1, "beat_from": 1, "measure_to": 1, "beat_to": 2})
            await call("live_set_pitch", {"measure": 1, "beat": 1, "pitches": [72]})
            await call("live_append_measures", {"count": 1})
            await call("live_set_time_signature", {"measure": 3, "numerator": 3, "denominator": 4})
            await call("live_delete_range", {"measure_from": 2, "measure_to": 2})
            await call("live_read_selection")
            await call("live_read", {"measure_from": 1, "measure_to": 3})
            for _ in range(4):
                await call("live_undo")
            await call("live_redo")
            await call("live_read", {"measure_from": 1, "measure_to": 3})


asyncio.run(main())
