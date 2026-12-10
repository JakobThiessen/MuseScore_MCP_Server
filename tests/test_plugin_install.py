import os
import tempfile
import unittest
from pathlib import Path

from musescore_mcp import plugin_install


class PluginInstallTests(unittest.TestCase):
    def test_status_install_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["MUSESCORE_MCP_PLUGIN_DIR"] = str(Path(tmp) / "plugins" / "musescore_mcp_live")
            try:
                status = plugin_install.install_plugin(False)
                self.assertFalse(status["installed"])
                self.assertFalse((Path(tmp) / "plugins").exists())      # status only: nothing written
                self.assertEqual(plugin_install.install_plugin(True)["action"], "installed")
                self.assertTrue(plugin_install.plugin_status()["up_to_date"])
                self.assertEqual(plugin_install.install_plugin(True)["action"], "none")
                Path(status["target"]).write_text("old", encoding="utf8")
                self.assertFalse(plugin_install.plugin_status()["up_to_date"])
                self.assertEqual(plugin_install.install_plugin(True)["action"], "updated")
                self.assertTrue(plugin_install.plugin_status()["up_to_date"])
            finally:
                del os.environ["MUSESCORE_MCP_PLUGIN_DIR"]


if __name__ == "__main__":
    unittest.main()
