"""Install or check the 'MuseScore MCP Live' plugin in the user's MuseScore plugin folder."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from .errors import MuseScoreError

PLUGIN_NAME = "musescore_mcp_live"
FILE_NAME = PLUGIN_NAME + ".qml"


def packaged_plugin() -> Path:
    """The plugin file shipped with this package (wheel) or, in a source checkout, plugin/ in the repository."""
    here = Path(__file__).resolve().parent
    for candidate in (here / "plugin" / FILE_NAME, here.parent.parent / "plugin" / FILE_NAME):
        if candidate.is_file():
            return candidate
    raise MuseScoreError("plugin_not_found", "The packaged plugin file was not found.")


def plugin_dir() -> Path:
    override = os.environ.get("MUSESCORE_MCP_PLUGIN_DIR")
    return Path(override) if override else Path.home() / "Documents" / "MuseScore4" / "Plugins" / PLUGIN_NAME


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plugin_status() -> dict:
    source, target = packaged_plugin(), plugin_dir() / FILE_NAME
    installed = target.is_file()
    return {"installed": installed, "up_to_date": installed and _sha(source) == _sha(target), "source": str(source), "target": str(target)}


def install_plugin(install: bool = False) -> dict:
    """Status of the installed plugin; with ``install`` copy the packaged file (creating the folder, replacing an older copy)."""
    status = plugin_status()
    if not install:
        return {**status, "action": "none", "next": "Call with install=true to copy the plugin." if not status["up_to_date"] else "Plugin is up to date."}
    target = Path(status["target"])
    if status["up_to_date"]:
        return {**status, "action": "none", "next": "Plugin is already up to date."}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(Path(status["source"]).read_bytes())
    return {**plugin_status(), "action": "updated" if status["installed"] else "installed",
            "next": "In MuseScore: Plug-ins > Plugin manager, enable 'MuseScore MCP Live' (first time only); restart MuseScore if it was already running with an older version; then start it from the Plug-ins menu."}
