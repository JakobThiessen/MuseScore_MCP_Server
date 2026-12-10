"""File backend, editing side: transpose, split parts, batch export. Sources are never modified.

All results are written through :func:`scores.export_score`, so the atomic, no-clobber output rules apply.
"""
from __future__ import annotations

import base64
import json
import re
import tempfile
from pathlib import Path

from . import musescore, scores
from .errors import MuseScoreError

# MuseScore's interval list order (index = value of ``transposeInterval`` in by_interval mode); verified for
# m3 (7), M2 (4), M3 (8), P5 (14) and P8 (25) against real transpositions, see tests/test_integration.py.
INTERVALS = ("P1", "A1", "d2", "m2", "M2", "A2", "d3", "m3", "M3", "A3", "d4", "P4", "A4", "d5", "P5", "A5",
             "d6", "m6", "M6", "A6", "d7", "m7", "M7", "A7", "d8", "P8")
DIRECTIONS = ("up", "down", "closest")


def _decode_mscz(stdout: str, what: str) -> bytes:
    start = stdout.find("{")
    try:
        data = json.loads(stdout[start:])
        return base64.b64decode(data["mscz"])
    except (ValueError, KeyError) as error:
        raise MuseScoreError("musescore_failed", f"MuseScore {what} returned no score data.") from error


def transpose_options(mode: str, direction: str, target_key: int | None, interval: str | None, steps: int | None,
                      transpose_key_signatures: bool, transpose_chord_names: bool, use_double_sharps_flats: bool) -> dict:
    """Validate arguments and build the JSON for ``--score-transpose``."""
    if mode not in ("key", "interval", "diatonic"):
        raise MuseScoreError("invalid_arguments", "mode must be 'key', 'interval' or 'diatonic'.")
    options: dict = {"direction": direction, "transposeKeySignatures": transpose_key_signatures,
                     "transposeChordNames": transpose_chord_names, "useDoubleSharpsFlats": use_double_sharps_flats}
    if mode == "key":
        if direction not in DIRECTIONS:
            raise MuseScoreError("invalid_arguments", f"direction must be one of {DIRECTIONS} for mode 'key'.")
        if target_key is None or not -7 <= target_key <= 7 or interval is not None or steps is not None:
            raise MuseScoreError("invalid_arguments", "mode 'key' needs target_key (-7 flats .. 7 sharps) and no interval/steps.")
        return {"mode": "by_key", "targetKey": target_key, **options}
    if direction not in ("up", "down"):
        raise MuseScoreError("invalid_arguments", "direction must be 'up' or 'down' for modes 'interval' and 'diatonic'.")
    if target_key is not None:
        raise MuseScoreError("invalid_arguments", "target_key applies to mode 'key' only.")
    if mode == "interval":
        if interval not in INTERVALS or steps is not None:
            raise MuseScoreError("invalid_arguments", "mode 'interval' needs interval (e.g. 'M2', 'm3', 'P5', 'P8') and no steps.",
                                 intervals=list(INTERVALS))
        return {"mode": "by_interval", "transposeInterval": INTERVALS.index(interval), **options}
    if steps is None or not 1 <= steps <= 8 or interval is not None:
        raise MuseScoreError("invalid_arguments", "mode 'diatonic' needs steps 1..8 (1 = second, 2 = third, ...) and no interval.")
    return {"mode": "diatonically", "transposeInterval": steps, **options}


def transpose_score(path: str, output: str, mode: str, direction: str = "closest", target_key: int | None = None,
                    interval: str | None = None, steps: int | None = None, transpose_key_signatures: bool = True,
                    transpose_chord_names: bool = True, use_double_sharps_flats: bool = False, overwrite: bool = False) -> dict:
    """Transpose a whole score and write the result (format from the extension of ``output``)."""
    source = scores.resolve_score(path)
    options = transpose_options(mode, direction, target_key, interval, steps, transpose_key_signatures,
                                transpose_chord_names, use_double_sharps_flats)
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-") as directory:
        work = Path(directory)
        result = musescore.run(["--score-transpose", json.dumps(options), str(source)], cwd=work)
        if result.exit_code != 0:
            raise scores._failed(result, "--score-transpose")
        transposed = work / "transposed.mscz"
        transposed.write_bytes(_decode_mscz(result.stdout, "--score-transpose"))
        exported = scores.export_score(str(transposed), output, overwrite=overwrite)
    return {"source": str(source), "options": options, "files": exported["files"], "format": exported["format"]}


# instrument -> steps from concert pitch to written pitch: (interval, direction); more than an octave = several steps
INSTRUMENT_TRANSPOSITIONS = {
    "clarinet_bb": [("M2", "up")], "clarinet_a": [("m3", "up")], "clarinet_eb": [("m3", "down")],
    "bass_clarinet_bb": [("M2", "up"), ("P8", "up")],
    "trumpet_bb": [("M2", "up")], "cornet_bb": [("M2", "up")], "flugelhorn_bb": [("M2", "up")], "trumpet_c": [],
    "horn_f": [("P5", "up")], "english_horn_f": [("P5", "up")], "alto_flute_g": [("P4", "up")],
    "soprano_sax_bb": [("M2", "up")], "alto_sax_eb": [("M6", "up")], "tenor_sax_bb": [("M2", "up"), ("P8", "up")],
    "baritone_sax_eb": [("M6", "up"), ("P8", "up")],
    "piccolo": [("P8", "down")], "double_bass": [("P8", "up")], "guitar": [("P8", "up")], "contrabassoon": [("P8", "up")],
}


def transpose_for_instrument(path: str, output: str, instrument: str, direction: str = "to_written", overwrite: bool = False) -> dict:
    """Transpose a whole score between concert pitch and the written pitch of a transposing instrument (e.g. clarinet in Bb: written
    a major second above the sound). ``to_concert`` does the opposite. The format follows the extension of ``output``."""
    if instrument not in INSTRUMENT_TRANSPOSITIONS:
        raise MuseScoreError("invalid_arguments", f"instrument must be one of {', '.join(INSTRUMENT_TRANSPOSITIONS)}.")
    if direction not in ("to_written", "to_concert"):
        raise MuseScoreError("invalid_arguments", "direction must be to_written or to_concert.")
    steps = INSTRUMENT_TRANSPOSITIONS[instrument]
    if direction == "to_concert":
        steps = [(interval, "down" if way == "up" else "up") for interval, way in reversed(steps)]
    if not steps:
        raise MuseScoreError("invalid_arguments", f"{instrument} sounds as written; nothing to transpose.")
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-") as directory:
        current = path
        for number, (interval, way) in enumerate(steps, 1):
            last = number == len(steps)
            target = output if last else str(Path(directory) / f"step{number}.mscz")
            result = transpose_score(current, target, "interval", way, None, interval, None, True, True, False, overwrite if last else True)
            current = target
    result["instrument"] = instrument
    result["steps"] = [f"{way} {interval}" for interval, way in steps]
    return result


def _safe_name(text: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text).strip(" .")
    return cleaned or "part"


def extract_parts(path: str, output_dir: str, format: str = "mscz", overwrite: bool = False) -> dict:
    """Write every part of a score as its own file ``<score> - <part>.<format>`` into ``output_dir``."""
    source = scores.resolve_score(path)
    directory = Path(output_dir)
    if not directory.is_absolute() or not directory.is_dir():
        raise MuseScoreError("invalid_arguments", "output_dir must be an absolute path of an existing directory.", output_dir=output_dir)
    if format not in scores.EXPORT_FORMATS:
        raise MuseScoreError("unsupported_format", f"Unsupported format '{format}'.", supported=list(scores.EXPORT_FORMATS))
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-") as temp:
        work = Path(temp)
        result = musescore.run(["--score-parts", str(source)], cwd=work)
        try:
            data = json.loads(result.stdout[result.stdout.find("{"):])
            names, blobs = data["parts"], data["partsBin"]
        except (ValueError, KeyError) as error:
            raise scores._failed(result, "--score-parts") from error
        if len(names) != len(blobs):
            raise MuseScoreError("musescore_failed", "MuseScore returned an inconsistent part list.")
        targets, used = [], set()
        for index, name in enumerate(names):
            label = _safe_name(f"{source.stem} - {name}")
            while label.lower() in used:
                label += f" ({index + 1})"
            used.add(label.lower())
            targets.append(directory / f"{label}.{format}")
        clashes = [t for t in targets if t.exists() or (format in ("png", "svg") and list(directory.glob(f"{t.stem}-*{t.suffix}")))]
        if clashes and not overwrite:
            raise MuseScoreError("file_exists", f"Output exists: {clashes[0]}; pass overwrite=true to replace it.", path=str(clashes[0]))
        files = []
        for index, (name, blob, target) in enumerate(zip(names, blobs, targets)):
            part_file = work / f"part{index}.mscz"
            part_file.write_bytes(base64.b64decode(blob))
            exported = scores.export_score(str(part_file), str(target), overwrite=True if overwrite else False)
            files.append({"part": name, "files": exported["files"]})
    return {"source": str(source), "parts": files}


def batch_export(items: list[dict], overwrite: bool = False, continue_on_error: bool = False) -> dict:
    """Export several scores; each item is ``{"path": ..., "output": ...}``. Sequential, per-item results."""
    if not 1 <= len(items) <= 100:
        raise MuseScoreError("invalid_arguments", "items must contain 1..100 entries.")
    outputs = [str(Path(item["output"])) for item in items if "output" in item]
    if len(outputs) != len(items) or any("path" not in item for item in items):
        raise MuseScoreError("invalid_arguments", "Every item needs 'path' and 'output'.")
    if len({o.lower() for o in outputs}) != len(outputs):
        raise MuseScoreError("invalid_arguments", "Output paths must be unique.")
    results = []
    for index, item in enumerate(items):
        try:
            exported = scores.export_score(item["path"], item["output"], overwrite=overwrite)
            results.append({"index": index, "ok": True, "files": exported["files"]})
        except MuseScoreError as error:
            results.append({"index": index, "ok": False, "error": error.as_dict()})
            if not continue_on_error:
                break
    failed = sum(1 for r in results if not r["ok"])
    return {"requested": len(items), "processed": len(results), "succeeded": len(results) - failed, "failed": failed,
            "stopped_early": len(results) < len(items), "results": results}
