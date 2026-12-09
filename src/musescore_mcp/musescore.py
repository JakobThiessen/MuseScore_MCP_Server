"""Locate and run the MuseScore command line (headless converter mode)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .errors import MuseScoreError

DEFAULT_TIMEOUT = float(os.environ.get("MUSESCORE_MCP_TIMEOUT_SECONDS", "120"))
# MuseScore prints this harmless MuseSampler message on every start.
_NOISE = ("Instrument folder environment variable not defined",)


@dataclass
class RunResult:
    exit_code: int
    stdout: str
    stderr: str
    seconds: float


def find_musescore() -> Path | None:
    """MUSESCORE_EXE, then well-known install locations, then PATH."""
    configured = os.environ.get("MUSESCORE_EXE")
    if configured:
        path = Path(configured)
        return path if path.is_file() else None
    candidates: list[Path] = []
    if sys.platform == "win32":
        for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            if root:
                candidates.append(Path(root) / "MuseScore 4" / "bin" / "MuseScore4.exe")
    elif sys.platform == "darwin":
        candidates.append(Path("/Applications/MuseScore 4.app/Contents/MacOS/mscore"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    for name in ("MuseScore4", "mscore4", "musescore4", "mscore", "musescore"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def require_musescore() -> Path:
    exe = find_musescore()
    if exe is None:
        raise MuseScoreError("musescore_not_found",
                             "MuseScore executable not found; install MuseScore Studio 4.x or set MUSESCORE_EXE.")
    return exe


def run(args: list, cwd: str | Path | None = None, timeout: float | None = None) -> RunResult:
    """Run MuseScore headless; never raises for a non-zero exit (callers decide)."""
    exe = require_musescore()
    started = time.monotonic()
    limit = DEFAULT_TIMEOUT if timeout is None else timeout
    try:
        process = subprocess.run([str(exe), *map(str, args)], cwd=str(cwd) if cwd else None, capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=limit)
    except subprocess.TimeoutExpired as error:
        raise MuseScoreError("timeout", f"MuseScore did not finish within {limit:g} s; the operation may or may not have "
                             "completed, do not retry blindly.", timeout_seconds=limit) from error
    stderr = "\n".join(line for line in process.stderr.splitlines() if not any(noise in line for noise in _NOISE))
    return RunResult(process.returncode, process.stdout, stderr, round(time.monotonic() - started, 2))


def version_info() -> dict:
    """Executable path and version (parsed from ``--long-version``)."""
    exe = require_musescore()
    result = run(["--long-version"], timeout=30)
    text = result.stdout.strip()
    match = re.search(r"Version\s+([0-9][0-9.]*)", text)
    build = re.search(r"Build\s+([0-9a-f]+)", text)
    return {"path": str(exe), "version": match.group(1) if match else None, "build": build.group(1) if build else None,
            "raw": text}
