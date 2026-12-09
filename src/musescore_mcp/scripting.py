"""Free-form execution helpers for the opt-in ``script`` toolset. NOT sandboxed: arguments reach MuseScore unchecked."""
from __future__ import annotations

import tempfile

from . import musescore, toolsets
from .errors import MuseScoreError

MAX_ARGS = 64
TAIL = 4000


def run_cli(args: list[str], timeout: float = 120.0) -> dict:
    """Run the MuseScore command line with the given arguments (no shell; each list item is one argument)."""
    toolsets.require("script")
    if not 1 <= len(args) <= MAX_ARGS or any((not isinstance(a, str)) or "\x00" in a for a in args):
        raise MuseScoreError("invalid_arguments", f"args must be 1..{MAX_ARGS} strings without NUL characters.")
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-") as work:
        result = musescore.run(list(args), cwd=work, timeout=timeout)
    return {"exit_code": result.exit_code, "seconds": round(result.seconds, 2), "stdout": result.stdout[-TAIL:],
            "stderr": result.stderr[-TAIL:], "stdout_truncated": len(result.stdout) > TAIL}
