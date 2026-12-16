"""Opt-in 'script' toolset: default off, explicit on, errors, and real stdio tool lists."""
import asyncio
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

from musescore_mcp import live, musescore, scripting, toolsets  # noqa: E402
from musescore_mcp.errors import MuseScoreError  # noqa: E402
from test_live import FakePlugin  # noqa: E402
import time  # noqa: E402

SCRIPT_TOOLS = {"live_run_script", "run_musescore_cli"}


def code_of(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except MuseScoreError as error:
        return error.code
    return None


async def tool_names(toolsets_value):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), MUSESCORE_MCP_LIVE_PORT="18766")
    env.pop("MUSESCORE_MCP_TOOLSETS", None)
    if toolsets_value is not None:
        env["MUSESCORE_MCP_TOOLSETS"] = toolsets_value
    params = StdioServerParameters(command=sys.executable, args=["-m", "musescore_mcp.server"], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            caps = await session.call_tool("get_capabilities", {})
            return {t.name for t in tools.tools}, json.loads(caps.content[0].text)["toolsets"]


class ToolsetTests(unittest.TestCase):
    def test_parsing(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MUSESCORE_MCP_TOOLSETS", None)
            self.assertEqual(toolsets.enabled(), {"core"})
            os.environ["MUSESCORE_MCP_TOOLSETS"] = "script"
            self.assertEqual(toolsets.enabled(), {"core", "script"})
            os.environ["MUSESCORE_MCP_TOOLSETS"] = " ALL "
            self.assertEqual(toolsets.enabled(), {"core", "script"})
            os.environ["MUSESCORE_MCP_TOOLSETS"] = "core,bogus"
            self.assertEqual(code_of(toolsets.enabled), "invalid_toolset")

    def test_disabled_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MUSESCORE_MCP_TOOLSETS", None)
            self.assertEqual(code_of(scripting.run_cli, ["--long-version"]), "toolset_disabled")
            self.assertEqual(code_of(live.run_script, "return 1"), "toolset_disabled")

    def test_argument_limits_when_enabled(self):
        with mock.patch.dict(os.environ, {"MUSESCORE_MCP_TOOLSETS": "script"}):
            self.assertEqual(code_of(scripting.run_cli, []), "invalid_arguments")
            self.assertEqual(code_of(scripting.run_cli, ["a\x00b"]), "invalid_arguments")
            self.assertEqual(code_of(live.run_script, "   "), "invalid_arguments")
            self.assertEqual(code_of(live.run_script, "x" * 20001), "invalid_arguments")

    @unittest.skipIf(musescore.find_musescore() is None, "MuseScore not installed")
    def test_run_cli(self):
        with mock.patch.dict(os.environ, {"MUSESCORE_MCP_TOOLSETS": "script"}):
            result = scripting.run_cli(["--long-version"])
            self.assertEqual(result["exit_code"], 0)
            self.assertIn("4.", result["stdout"])
            bad = scripting.run_cli(["--no-such-option-xyz"])
            self.assertNotEqual(bad["exit_code"], 0)

    def test_run_script_through_bridge(self):
        bridge = live.LiveBridge(port=0)
        old, live.BRIDGE = live.BRIDGE, bridge
        bridge.start()

        def handler(command):
            self.assertEqual(command["op"], "script")
            if "throw" in command["args"]["code"]:
                raise RuntimeError("ReferenceError: x is not defined")
            if "big" in command["args"]["code"]:
                return {"value": "y" * 200_000}
            return {"value": {"measures": 2}}
        plugin = FakePlugin(bridge.port, handler)
        plugin.start()
        try:
            time.sleep(0.3)
            with mock.patch.dict(os.environ, {"MUSESCORE_MCP_TOOLSETS": "script"}):
                self.assertEqual(live.run_script("return {measures: 2}"), {"value": {"measures": 2}})
                self.assertEqual(code_of(live.run_script, "throw x"), "live_command_failed")
                self.assertEqual(code_of(live.run_script, "return big"), "result_too_large")
        finally:
            plugin.running = False
            time.sleep(0.2)
            live.BRIDGE = old
            bridge.stop()


class TransportTests(unittest.TestCase):
    def test_tool_lists(self):
        default_tools, default_sets = asyncio.run(tool_names(None))
        self.assertEqual(default_sets, ["core"])
        self.assertFalse(SCRIPT_TOOLS & default_tools)
        self.assertEqual(len(default_tools), 104)
        script_tools, script_sets = asyncio.run(tool_names("core,script"))
        self.assertEqual(script_sets, ["core", "script"])
        self.assertTrue(SCRIPT_TOOLS <= script_tools)
        self.assertEqual(len(script_tools), 106)


if __name__ == "__main__":
    unittest.main()
