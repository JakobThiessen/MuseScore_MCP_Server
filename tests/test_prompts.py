"""MCP prompts: they are listed, render, and every tool they name exists."""
import asyncio
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from musescore_mcp import server


class PromptTests(unittest.TestCase):
    def test_prompts_name_real_tools(self):
        async def run():
            prompts = await server.mcp.list_prompts()
            tools = {t.name for t in await server.mcp.list_tools()}
            return prompts, tools
        prompts, tools = asyncio.run(run())
        names = {p.name for p in prompts}
        self.assertEqual(names, {"prepare_rehearsal", "review_score", "simplify_and_reduce", "lead_sheet_workflow", "compose_from_idea", "edit_live"})
        fn = {"prepare_rehearsal": ("a.mscz",), "review_score": ("a.mscz",), "simplify_and_reduce": ("a.mscz",),
              "lead_sheet_workflow": ("a.mscz",), "compose_from_idea": ("a waltz",), "edit_live": ("add a bass line",)}
        for name, args in fn.items():
            text = getattr(server, name)(*args)
            named = set(re.findall(r"`([a-z_]+)`", text))
            self.assertTrue(named, name)
            self.assertFalse(named - tools, f"{name} names unknown tools {named - tools}")


if __name__ == "__main__":
    unittest.main()
