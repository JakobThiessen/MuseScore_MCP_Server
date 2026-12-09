"""MuseScore MCP server (stdio). Phase 1: file backend, read side and export."""
from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from . import __version__, musescore, scores
from .errors import MuseScoreError

mcp = MCPServer("MuseScore Server", version=__version__)

AbsPath = Annotated[str, Field(min_length=1, description="Absolute path of a score file (.mscz, .mscx, .musicxml, .mxl, .mid, ...). The file is never modified.")]


def _guard(function, *args, **kwargs) -> dict[str, Any]:
    """Run a backend call; turn structured errors into MCP tool errors carrying ``code: message``."""
    try:
        return function(*args, **kwargs)
    except MuseScoreError as error:
        details = f" {error.details}" if error.details else ""
        raise ToolError(f"{error.code}: {error.message}{details}") from error


@mcp.tool()
def get_capabilities() -> dict[str, Any]:
    """Report server version, MuseScore version/path, available backends and supported formats.

    The file backend needs a MuseScore Studio 4.x installation (headless command line); the live backend
    (plugin in the running MuseScore) is not implemented yet. Read-only.
    """
    try:
        info = musescore.version_info()
    except MuseScoreError as error:
        info = {"path": None, "version": None, "error": error.as_dict()}
    return {"server_version": __version__, "musescore": info,
            "backends": {"file": info.get("version") is not None, "live": False},
            "reference_model": "measure, staff and voice are 1-based; beat is the 0-based position inside the measure",
            "export_formats": list(scores.EXPORT_FORMATS), "read_extensions": sorted(scores.SCORE_EXTENSIONS),
            "limits": {"element_page": scores.MAX_ELEMENT_PAGE, "list_scores": scores.MAX_LIST_SCORES,
                       "timeout_seconds": musescore.DEFAULT_TIMEOUT}}


@mcp.tool()
def score_info(path: AbsPath) -> dict[str, Any]:
    """Read score metadata: title, subtitle, composer, number of measures and pages, parts, key and time signature, tempo, duration, source file version.

    Read-only; runs MuseScore headless (about 1-6 s). Errors: invalid_arguments, file_not_found, unsupported_format, musescore_not_found, musescore_failed, timeout.
    """
    return _guard(scores.score_info, path)


@mcp.tool()
def list_elements(
    path: AbsPath,
    types: Annotated[list[str] | None, Field(max_length=32, description="MuseScore element types to return, e.g. ['Note','Rest','Harmony','Lyrics','KeySig','TimeSig','BarLine']. Empty or omitted = all types.")] = None,
    part_id: Annotated[str | None, Field(description="Only elements of this part id (as returned in results).")] = None,
    measure_from: Annotated[int | None, Field(ge=1, description="First measure (1-based, inclusive).")] = None,
    measure_to: Annotated[int | None, Field(ge=1, description="Last measure (1-based, inclusive).")] = None,
    staff: Annotated[int | None, Field(ge=1, description="Only this staff (1-based).")] = None,
    voice: Annotated[int | None, Field(ge=1, le=4, description="Only this voice (1-based).")] = None,
    limit: Annotated[int, Field(ge=1, le=2000, description="Page size.")] = 200,
    offset: Annotated[int, Field(ge=0, description="Elements to skip (paging).")] = 0,
) -> dict[str, Any]:
    """List score elements with measure/beat/staff/voice references, sorted by position, with per-type counts and paging.

    Each element: type, part_id, instrument_id, measure (1-based), beat, staff (1-based), voice (1-based), name (pitch such as 'C4', chord symbol, lyric text, ...).
    Read-only. Errors: invalid_arguments, file_not_found, unsupported_format, elements_parse_failed (e.g. an element text contains a double quote), musescore_failed, timeout.
    """
    return _guard(scores.list_elements, path, types, part_id, measure_from, measure_to, staff, voice, limit, offset)


@mcp.tool()
def export_score(
    path: AbsPath,
    output: Annotated[str, Field(min_length=1, description="Absolute output file path; the extension selects the format (pdf, png, svg, musicxml, mxl, mid, mp3, wav, flac, ogg, mscz, mscx). Multi-page png/svg write <name>-<page>.<ext>.")],
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
    resolution: Annotated[int | None, Field(ge=10, le=2400, description="Image resolution in dpi (png/svg only).")] = None,
    trim_margin: Annotated[int | None, Field(ge=0, le=1000, description="Trim image to the content plus this margin in pixels (png/svg only).")] = None,
    bitrate: Annotated[int | None, Field(ge=32, le=320, description="MP3 bitrate in kbps (mp3 only).")] = None,
    include_parts: Annotated[bool, Field(strict=True, description="Append each part's pages to the PDF (pdf only).")] = False,
) -> dict[str, Any]:
    """Export a score to another format. The source is never modified; output is written atomically and never replaces existing files unless overwrite=true.

    Returns the written files. File output is not undoable. Errors: invalid_arguments, file_not_found, unsupported_format, file_exists, musescore_failed, timeout (after a timeout the export may have completed; do not retry blindly).
    """
    return _guard(scores.export_score, path, output, overwrite, resolution, trim_margin, bitrate, include_parts)


@mcp.tool()
def list_scores(
    directory: Annotated[str, Field(min_length=1, description="Absolute path of an existing directory.")],
    recursive: Annotated[bool, Field(strict=True, description="Search sub-directories too.")] = False,
    limit: Annotated[int, Field(ge=1, le=500, description="Maximum number of results.")] = 200,
) -> dict[str, Any]:
    """List MuseScore files (.mscz, .mscx) in a directory with size and modification time. Read-only; does not open the files."""
    return _guard(scores.list_scores, directory, recursive, limit)


def main():
    """Run the MCP server (stdio)."""
    mcp.run()


if __name__ == "__main__":
    main()
