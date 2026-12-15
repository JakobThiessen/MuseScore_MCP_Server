"""File backend, read side and export (headless MuseScore command line).

Reference model used in all results: ``measure`` is 1-based, ``staff`` and ``voice`` are 1-based, ``beat`` is the
0-based position inside the measure as reported by MuseScore (in beats of the time signature denominator).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from . import musescore
from .errors import MuseScoreError

SCORE_EXTENSIONS = {".mscz", ".mscx", ".mxl", ".musicxml", ".xml", ".mid", ".midi", ".gp", ".gp3", ".gp4", ".gp5", ".gpx"}
EXPORT_FORMATS = ("pdf", "png", "svg", "musicxml", "mxl", "mid", "mp3", "wav", "flac", "ogg", "mscz", "mscx")
MAX_ELEMENT_PAGE = 2000
MAX_LIST_SCORES = 500


def resolve_score(path: str) -> Path:
    """Validate a source score path (absolute, existing file, known extension). Never touches the file."""
    candidate = Path(path)
    if not candidate.is_absolute():
        raise MuseScoreError("invalid_arguments", "path must be absolute.", path=path)
    if not candidate.is_file():
        raise MuseScoreError("file_not_found", f"Score file not found: {candidate}", path=str(candidate))
    if candidate.suffix.lower() not in SCORE_EXTENSIONS:
        raise MuseScoreError("unsupported_format", f"Unsupported score extension '{candidate.suffix}'.",
                             supported=sorted(SCORE_EXTENSIONS))
    return candidate


def _failed(result: musescore.RunResult, what: str) -> MuseScoreError:
    return MuseScoreError("musescore_failed", f"MuseScore {what} failed (exit code {result.exit_code}); "
                          "see MuseScore log for the cause.", exit_code=result.exit_code, stderr=result.stderr[-500:])


def _first_json(text: str):
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON in output")
    return json.loads(text[start:])


def parse_elements_output(stdout: str) -> list:
    """``--score-elements`` prints ``{"scoreElements": "[...]"}`` where the inner JSON is not escaped (invalid JSON).

    Recover the inner text and parse it. Raises ``MuseScoreError('elements_parse_failed')`` when impossible
    (for example when an element name itself contains a double quote).
    """
    marker = '"scoreElements": "'
    start = stdout.find(marker)
    end = stdout.rfind('"' + chr(10) + "}")
    if start < 0 or end < start:
        raise MuseScoreError("elements_parse_failed", "MuseScore returned no element list.")
    try:
        return json.loads(stdout[start + len(marker):end])
    except ValueError as error:
        raise MuseScoreError("elements_parse_failed", f"Could not parse the element list: {error}") from error


def score_info(path: str) -> dict:
    """Metadata of a score (title, composer, measures, parts, key/time signature, duration, source version)."""
    source = resolve_score(path)
    result = musescore.run(["--score-meta", str(source)])
    try:
        data = _first_json(result.stdout)["metadata"]
    except (ValueError, KeyError) as error:
        raise _failed(result, "--score-meta") from error
    return {"path": str(source), "seconds": result.seconds, "metadata": data}


_PITCH_NAME = re.compile(r"^([A-G])([#b]{1,2})(-?\d+)$")  # 4.7.x prints F#4/Bb3, 4.6.x F♯4/B♭3: keep the 4.6 form


def _scan_elements(source: Path, types: list[str] | None):
    """Run ``--score-elements``. 4.7.x takes no options and prints valid JSON; 4.6.x takes a JSON option and prints a broken wrapper."""
    result = musescore.run(["--score-elements", str(source)])
    if result.exit_code == 0:
        try:
            parsed = _first_list(result.stdout)
            if isinstance(parsed, list):
                return parsed, result
        except ValueError:
            pass
    result = musescore.run(["--score-elements", json.dumps({"types": list(types or [])}), str(source)])
    try:
        return parse_elements_output(result.stdout), result
    except MuseScoreError as error:
        if error.code == "elements_parse_failed" and result.exit_code != 0:
            raise _failed(result, "--score-elements") from error
        raise


def _first_list(text: str):
    start = text.find("[{")
    if start < 0:
        raise ValueError("no JSON list in output")
    return json.loads(text[start:])


def list_elements(path: str, types: list[str] | None = None, part_id: str | None = None, measure_from: int | None = None,
                  measure_to: int | None = None, staff: int | None = None, voice: int | None = None,
                  limit: int = 200, offset: int = 0) -> dict:
    """Elements of a score (notes, rests, chord symbols, lyrics, ...), filtered and paged."""
    if not 1 <= limit <= MAX_ELEMENT_PAGE:
        raise MuseScoreError("invalid_arguments", f"limit must be 1..{MAX_ELEMENT_PAGE}.")
    if offset < 0:
        raise MuseScoreError("invalid_arguments", "offset must be >= 0.")
    for name, value in (("measure_from", measure_from), ("measure_to", measure_to), ("staff", staff), ("voice", voice)):
        if value is not None and value < 1:
            raise MuseScoreError("invalid_arguments", f"{name} is 1-based and must be >= 1.")
    if measure_from and measure_to and measure_from > measure_to:
        raise MuseScoreError("invalid_arguments", "measure_from must be <= measure_to.")
    source = resolve_score(path)
    parts, result = _scan_elements(source, types)
    wanted = set(types or [])
    rows = []
    for part in parts:
        if part_id is not None and str(part.get("partId")) != part_id:
            continue
        # 4.7.x: flat list in "elements"; 4.6.x: grouped by type in "types"
        entries = [(e.get("type"), e) for e in part.get("elements", [])]
        for group in part.get("types", []):
            for element_type, grouped in group.items():
                entries += [(element_type, e) for e in grouped]
        expanded = []
        for element_type, entry in entries:
            # 4.7.x reports simultaneous notes as one "Chord" entry with a "notes" list; "Note" queries must see every note of it.
            if element_type == "Chord" and isinstance(entry.get("notes"), list):
                names = [_PITCH_NAME.sub(lambda m: m.group(1) + m.group(2).replace("#", "♯").replace("b", "♭") + m.group(3), str(n.get("name"))) for n in entry["notes"] if isinstance(n, dict)]
                if wanted and "Note" in wanted:
                    expanded += [("Note", {**{k: v for k, v in entry.items() if k != "notes"}, "name": n}) for n in names]
                if wanted and "Chord" not in wanted:
                    continue
                entry = {**entry, "name": "+".join(names)}
            expanded.append((element_type, entry))
        for element_type, entry in expanded:
            if wanted and element_type not in wanted:
                continue
            name = entry.get("name") if entry.get("name") is not None else entry.get("text")
            if isinstance(name, str) and element_type in ("Note", "Chord"):   # chord symbols like Bb7 are not pitches
                name = _PITCH_NAME.sub(lambda m: m.group(1) + m.group(2).replace("#", "♯").replace("b", "♭") + m.group(3), name)
            row = {"type": element_type, "part_id": part.get("partId"), "instrument_id": part.get("instrumentId"),
                   "measure": entry.get("measureIdx", 0) + 1, "beat": entry.get("beat", 0), "staff": entry.get("staffIdx", 0) + 1,
                   "voice": entry.get("voiceIdx", 0) + 1, "name": name}
            if (measure_from and row["measure"] < measure_from) or (measure_to and row["measure"] > measure_to):
                continue
            if (staff and row["staff"] != staff) or (voice and row["voice"] != voice):
                continue
            rows.append(row)
    rows.sort(key=lambda r: (r["measure"], r["beat"], r["staff"], r["voice"], r["type"]))
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["type"]] = counts.get(row["type"], 0) + 1
    page = rows[offset:offset + limit]
    return {"path": str(source), "total": len(rows), "type_counts": counts, "offset": offset, "returned": len(page),
            "truncated": offset + len(page) < len(rows), "elements": page, "seconds": result.seconds}


def export_score(path: str, output: str, overwrite: bool = False, resolution: int | None = None,
                 trim_margin: int | None = None, bitrate: int | None = None, include_parts: bool = False) -> dict:
    """Export a score; the format follows the extension of ``output``. The source is never modified.

    Multi-page PNG/SVG exports write ``<stem>-<page>.<ext>``. Output is created atomically (temporary directory, then
    moved); an existing target is only replaced with ``overwrite=true``.
    """
    source = resolve_score(path)
    target = Path(output)
    if not target.is_absolute():
        raise MuseScoreError("invalid_arguments", "output must be an absolute path.", output=output)
    ext = target.suffix.lower().lstrip(".")
    if ext not in EXPORT_FORMATS:
        raise MuseScoreError("unsupported_format", f"Unsupported export format '{ext}'.", supported=list(EXPORT_FORMATS))
    if not target.parent.is_dir():
        raise MuseScoreError("invalid_arguments", f"Output directory does not exist: {target.parent}")
    if target.resolve() == source.resolve():
        raise MuseScoreError("invalid_arguments", "output must differ from the source score.")
    if resolution is not None and not (10 <= resolution <= 2400 and ext in ("png", "svg")):
        raise MuseScoreError("invalid_arguments", "resolution (10..2400 dpi) applies to png/svg only.")
    if trim_margin is not None and not (0 <= trim_margin <= 1000 and ext in ("png", "svg")):
        raise MuseScoreError("invalid_arguments", "trim_margin (0..1000 px) applies to png/svg only.")
    if bitrate is not None and not (32 <= bitrate <= 320 and ext == "mp3"):
        raise MuseScoreError("invalid_arguments", "bitrate (32..320 kbps) applies to mp3 only.")
    if include_parts and ext != "pdf":
        raise MuseScoreError("invalid_arguments", "include_parts applies to pdf only.")

    existing = [target] if target.exists() else []
    existing += sorted(target.parent.glob(f"{target.stem}-*{target.suffix}")) if ext in ("png", "svg") else []
    if existing and not overwrite:
        raise MuseScoreError("file_exists", f"Output exists: {existing[0]}; pass overwrite=true to replace it.",
                             path=str(existing[0]))
    arguments = ["-o", None, str(source)]
    if resolution:
        arguments += ["-r", str(resolution)]
    if trim_margin is not None:
        arguments += ["-T", str(trim_margin)]
    if bitrate:
        arguments += ["-b", str(bitrate)]
    if include_parts:
        arguments += ["-P"]
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-") as directory:
        work = Path(directory)
        arguments[1] = str(work / target.name)
        result = musescore.run(arguments, cwd=work)
        produced = sorted(work.glob(f"{target.stem}*{target.suffix}"))
        if result.exit_code != 0 or not produced:
            raise _failed(result, "export")
        written = []
        for item in produced:
            destination = target.parent / item.name
            os.replace(item, destination) if item.parent.drive == destination.parent.drive else shutil.move(str(item), destination)
            written.append({"path": str(destination), "bytes": destination.stat().st_size})
    return {"source": str(source), "format": ext, "files": written, "seconds": result.seconds}


def list_scores(directory: str, recursive: bool = False, limit: int = 200) -> dict:
    """Score files (.mscz/.mscx) in a directory (read-only)."""
    root = Path(directory)
    if not root.is_absolute() or not root.is_dir():
        raise MuseScoreError("invalid_arguments", "directory must be an absolute path of an existing directory.", directory=directory)
    if not 1 <= limit <= MAX_LIST_SCORES:
        raise MuseScoreError("invalid_arguments", f"limit must be 1..{MAX_LIST_SCORES}.")
    pattern = "**/*" if recursive else "*"
    found = sorted(p for p in root.glob(pattern) if p.is_file() and p.suffix.lower() in (".mscz", ".mscx"))
    items = [{"path": str(p), "name": p.name, "bytes": p.stat().st_size, "modified": int(p.stat().st_mtime)} for p in found[:limit]]
    return {"directory": str(root), "total": len(found), "returned": len(items), "truncated": len(found) > limit, "scores": items}
