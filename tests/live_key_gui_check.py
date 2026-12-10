"""Manual end-to-end check: notes written after a key-signature change are spelled for that key (needs MuseScore + started plugin; run on a copy).

Regression for the plugin bug where only KeySig.key was set (concertKey stayed -8) and notes came out as Abb/Fb/Bbb.
"""
import asyncio, json, os, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
CASES = [(1, ["G4", "E5", "F#4", "A4"], ["G", "E", "F#", "A"]), (-3, ["Bb4", "Eb5", "Ab4", "C5"], ["Bb", "Eb", "Ab", "C"]), (0, ["C5", "E5", "G5", "B4"], ["C", "E", "G", "B"])]


async def main():
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    async with stdio_client(StdioServerParameters(command=sys.executable, args=["-m", "musescore_mcp.server"], env=env)) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            for _ in range(150):
                if json.loads((await s.call_tool("live_status", {})).content[0].text)["connected"]:
                    break
                await asyncio.sleep(1)
            else:
                raise SystemExit("plugin never connected")
            failed = False
            for fifths, pitches, expected in CASES:
                await s.call_tool("live_set_key_signature", {"measure": 1, "fifths": fifths})
                await s.call_tool("live_write_measure", {"measure": 1, "events": [{"pitches": [p], "duration": "quarter"} for p in pitches]})
                events = json.loads((await s.call_tool("live_read", {"measure_from": 1, "measure_to": 1})).content[0].text)["events"]
                got = [e["spelling"][0] for e in events]
                print(fifths, got, "OK" if got == expected else f"FAIL (expected {expected})", flush=True)
                failed |= got != expected
            return failed


sys.exit(1 if asyncio.run(main()) else 0)
