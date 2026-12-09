"""Manual end-to-end check of live_run_script (toolset 'script'): needs MuseScore + started plugin. Waits up to 150 s."""
import asyncio
import json
import os
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def payload(result):
    return {"error": result.content[0].text} if result.is_error else json.loads(result.content[0].text)


async def main():
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), MUSESCORE_MCP_TOOLSETS="script")
    params = StdioServerParameters(command=sys.executable, args=["-m", "musescore_mcp.server"], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            status = payload(await session.call_tool("live_status", {}))
            deadline = time.time() + 150
            while not status["connected"] and time.time() < deadline:
                await asyncio.sleep(1)
                status = payload(await session.call_tool("live_status", {}))
            assert status["connected"], "plugin never connected"
            run = lambda code: session.call_tool("live_run_script", {"code": code})
            print("measures:", payload(await run("return {measures: curScore.nmeasures, staves: curScore.nstaves, name: curScore.scoreName}")), flush=True)
            before = payload(await session.call_tool("live_read", {"measure_from": 1, "measure_to": 1}))
            changed = payload(await run("var c = curScore.newCursor(); c.rewind(0); curScore.startCmd(); c.setDuration(1, 4); c.addNote(79); curScore.endCmd(); return 'ok'"))
            print("change:", changed, flush=True)
            mid = payload(await session.call_tool("live_read", {"measure_from": 1, "measure_to": 1}))
            print("first note now:", mid["events"][0]["names"], flush=True)
            print("undo:", payload(await session.call_tool("live_undo", {})), flush=True)
            after = payload(await session.call_tool("live_read", {"measure_from": 1, "measure_to": 1}))
            print("restored:", after == before, flush=True)
            err = await run("return notDefinedVariable + 1")
            print("exception:", err.is_error, err.content[0].text[:200], flush=True)
            cli = payload(await session.call_tool("run_musescore_cli", {"args": ["--long-version"]}))
            print("cli:", cli["exit_code"], cli["stdout"].strip(), flush=True)
            await asyncio.sleep(1)

asyncio.run(main())
