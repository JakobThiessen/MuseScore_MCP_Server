"""Toolsets: ``core`` (all structured tools) is always on; ``script`` (free-form code) must be enabled explicitly.

``MUSESCORE_MCP_TOOLSETS`` is a comma-separated list, e.g. ``core,script`` or ``all``. Default: ``core``.
"""
from __future__ import annotations

import os

from .errors import MuseScoreError

KNOWN = ("core", "script")


def enabled() -> frozenset[str]:
    raw = os.environ.get("MUSESCORE_MCP_TOOLSETS", "core")
    names = {part.strip().lower() for part in raw.split(",") if part.strip()}
    if "all" in names:
        names = set(KNOWN)
    unknown = names - set(KNOWN)
    if unknown:
        raise MuseScoreError("invalid_toolset", f"Unknown toolset(s) {sorted(unknown)} in MUSESCORE_MCP_TOOLSETS; known: {list(KNOWN)} or 'all'.")
    names.add("core")
    return frozenset(names)


def require(name: str) -> None:
    if name not in enabled():
        raise MuseScoreError("toolset_disabled", f"The '{name}' toolset is not enabled. Set MUSESCORE_MCP_TOOLSETS=core,{name} and restart the server.")
