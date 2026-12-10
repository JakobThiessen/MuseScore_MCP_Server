"""Manual check of live_remove_instrument(backup=true), list_backups and restore_backup (MuseScore 4.7+, plugin started, on a COPY of a one-part score).
Adds a violin, removes it with a backup, lists and restores the backup; prints what happened."""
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

            async def call(name, args):
                nonlocal failed
                res = await s.call_tool(name, args)
                text = res.content[0].text
                print(name, "ERROR" if res.is_error else "ok", text[:240].replace("\n", " "), flush=True)
                failed |= res.is_error
                return json.loads(text) if not res.is_error else {}

            await call("live_add_instrument", {"instrument_id": "violin"})
            removed = await call("live_remove_instrument", {"part": 2, "backup": True})
            backup = removed.get("backup")
            print("backup exists:", bool(backup) and Path(backup).is_file(), backup)
            failed |= not (backup and Path(backup).is_file())
            listing = await call("list_backups", {})
            failed |= listing.get("count", 0) < 1
            out = str(Path(os.environ.get("TEMP", ".")) / "restored-from-backup.mscz")
            await call("restore_backup", {"backup": backup, "output": out, "overwrite": True})
            print("restored exists:", Path(out).is_file())
            failed |= not Path(out).is_file()
            return failed


sys.exit(1 if asyncio.run(main()) else 0)
