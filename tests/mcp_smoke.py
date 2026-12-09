"""End-to-end test over the real MCP stdio transport (requires MuseScore for the content checks)."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "data" / "simple.musicxml"
EXPECTED_TOOLS = {"get_capabilities", "score_info", "list_elements", "export_score", "list_scores"}


def payload(result):
    if result.structured_content is not None:
        return result.structured_content
    return json.loads(result.content[0].text)


async def run():
    environment = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1")
    parameters = StdioServerParameters(command=sys.executable, args=["-m", "musescore_mcp.server"], env=environment)
    checks = []
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-smoke-") as directory:
        work = Path(directory)
        async with stdio_client(parameters) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                names = {tool.name for tool in (await session.list_tools()).tools}
                assert names == EXPECTED_TOOLS, names
                checks.append(f"{len(names)} tools registered")
                caps = payload(await session.call_tool("get_capabilities", {}))
                assert caps["backends"]["file"] is True and caps["backends"]["live"] is False, caps
                checks.append(f"capabilities: MuseScore {caps['musescore']['version']}")
                # build a score through the server's own export path is not possible; create it with the CLI
                from musescore_mcp import musescore
                score = work / "simple.mscz"
                assert musescore.run(["-o", str(score), str(FIXTURE)], cwd=work).exit_code == 0
                info = payload(await session.call_tool("score_info", {"path": str(score)}))
                assert info["metadata"]["measures"] == 2, info
                checks.append("score_info")
                elements = payload(await session.call_tool("list_elements", {"path": str(score), "types": ["Note"]}))
                assert [e["name"] for e in elements["elements"]] == ["C4", "D4", "E4", "F4", "G4"], elements
                checks.append("list_elements")
                out = work / "out.musicxml"
                exported = payload(await session.call_tool("export_score", {"path": str(score), "output": str(out)}))
                assert out.exists() and exported["files"][0]["bytes"] > 0
                checks.append("export_score")
                listing = payload(await session.call_tool("list_scores", {"directory": str(work)}))
                assert listing["total"] == 1, listing
                checks.append("list_scores")
                # error paths: structured code in the tool error text, isError set, nothing written
                again = await session.call_tool("export_score", {"path": str(score), "output": str(out)})
                assert again.is_error and "file_exists" in again.content[0].text, again
                missing = await session.call_tool("score_info", {"path": str(work / "nope.mscz")})
                assert missing.is_error and "file_not_found" in missing.content[0].text, missing
                bad = await session.call_tool("list_elements", {"path": str(score), "limit": 0})
                assert bad.is_error, bad
                checks.append("error paths (file_exists, file_not_found, schema limit)")
    print(json.dumps({"success": True, "checks": checks}, indent=2))


if __name__ == "__main__":
    asyncio.run(run())
