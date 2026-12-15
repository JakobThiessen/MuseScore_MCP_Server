"""File backend: rehearsal mixes (practice tracks) for choirs and ensembles.

For every chosen part an audio file is written in which that part is louder than the others (``emphasize``), missing
(``omit``, "minus one") or alone (``solo``). MuseScore 4 keeps the mixer in ``audiosettings.json`` inside the .mscz; its
command-line audio export applies ``out.volumeDb`` and ``out.balance`` of each track (verified 2026-12-15 with MuseScore
4.7.8 on Windows: -30 dB arrive as -30 dB, balance -1 is the left channel; ``muted`` and MIDI volume in the .mscx are
ignored). Each mix is a temporary copy with changed mixer values; the source is never modified.
"""
from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path

from . import scores
from .editing import _safe_name
from .errors import MuseScoreError
from .spanners import _read

AUDIO_FORMATS = ("mp3", "wav", "flac", "ogg")
MIXES = {"emphasize": "emphasized", "omit": "without", "solo": "solo"}
SILENT_DB = -100.0   # far below audibility; the export renders it as silence (probe: about -105 dB residual)
MAX_PARTS = 32


def _parts(score) -> list[dict]:
    """Parts in score order: mixer part id, name and every instrument id (also instrument changes on its staves)."""
    staves = {s.get("id"): s for s in score.findall("Staff")}
    result = []
    for index, part in enumerate(score.findall("Part"), 1):
        name = (part.findtext("trackName") or "").strip()
        instruments = [i.get("id") for i in part.findall("Instrument") if i.get("id")]
        if not name:
            first = part.find("Instrument")
            name = ((first.findtext("longName") if first is not None else "") or "").strip() or f"Part {index}"
        for staff_ref in part.findall("Staff"):
            staff = staves.get(staff_ref.get("id"))
            if staff is None:
                continue
            for change in staff.iter("InstrumentChange"):
                inner = change.find("Instrument")
                if inner is not None and inner.get("id") and inner.get("id") not in instruments:
                    instruments.append(inner.get("id"))
        result.append({"index": index, "part_id": part.get("id") or str(index), "name": name, "instruments": instruments})
    return result


def _mixer(settings: dict, parts: list[dict], levels: dict[str, tuple[float, float]]) -> dict:
    """Copy of the mixer settings with (volumeDb, balance) per part id; existing tracks keep their sound and effects."""
    mixed = json.loads(json.dumps(settings))
    tracks = mixed.setdefault("tracks", [])
    seen = set()
    for track in tracks:
        part_id = str(track.get("partId"))
        if part_id in levels:
            out = track.setdefault("out", {})
            out["volumeDb"], out["balance"] = levels[part_id]
            seen.add((part_id, track.get("instrumentId")))
    for part in parts:
        for instrument in part["instruments"]:
            if (part["part_id"], instrument) not in seen and part["part_id"] in levels:
                volume, balance = levels[part["part_id"]]
                tracks.append({"instrumentId": instrument, "partId": part["part_id"],
                               "out": {"balance": balance, "fxChain": {}, "volumeDb": volume}})
    return mixed


def _write_mix(source: Path, settings: dict, target: Path) -> None:
    data = json.dumps(settings, indent=4).encode("utf-8")
    with zipfile.ZipFile(source) as archive, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        names = archive.namelist()
        for info in archive.infolist():
            out.writestr(info.filename, data if info.filename == "audiosettings.json" else archive.read(info.filename))
        if "audiosettings.json" not in names:
            out.writestr("audiosettings.json", data)


def export_rehearsal_tracks(path: str, output_dir: str, mixes: list[str] | None = None, parts: list[int] | None = None,
                            format: str = "mp3", focus_db: float = 0.0, others_db: float = -12.0, pan: bool = False,
                            include_full_mix: bool = False, bitrate: int | None = None, overwrite: bool = False) -> dict:
    """Write practice tracks ``<score> - <part> - <mix>.<format>`` into ``output_dir``. The source is never modified."""
    source = scores.resolve_score(path)
    directory = Path(output_dir)
    if not directory.is_absolute() or not directory.is_dir():
        raise MuseScoreError("invalid_arguments", "output_dir must be an absolute path of an existing directory.", output_dir=output_dir)
    if format not in AUDIO_FORMATS:
        raise MuseScoreError("unsupported_format", f"format must be one of {', '.join(AUDIO_FORMATS)}.")
    mixes = list(mixes or ["emphasize"])
    if not mixes or len(set(mixes)) != len(mixes) or any(m not in MIXES for m in mixes):
        raise MuseScoreError("invalid_arguments", f"mixes must list each of {', '.join(MIXES)} at most once.")
    if not -60 <= focus_db <= 12 or not -60 <= others_db <= 12:
        raise MuseScoreError("invalid_arguments", "focus_db and others_db must be -60..12 dB.")
    if bitrate is not None and (format != "mp3" or not 32 <= bitrate <= 320):
        raise MuseScoreError("invalid_arguments", "bitrate (32..320 kbps) applies to mp3 only.")
    if pan and "emphasize" not in mixes:
        raise MuseScoreError("invalid_arguments", "pan applies to the 'emphasize' mix only.")

    with tempfile.TemporaryDirectory(prefix="ms-rehearsal-") as temp:
        work = Path(temp)
        if source.suffix.lower() == ".mscz":
            base = source
        else:
            base = work / "source.mscz"
            scores.export_score(str(source), str(base))
        tree, _inner = _read(base)
        score = tree.getroot().find("Score")
        if score is None or not score.findall("Part"):
            raise MuseScoreError("unsupported_format", "No <Score>/<Part> content found (is this a MuseScore 4 file?).")
        all_parts = _parts(score)
        if len(all_parts) < 2:
            raise MuseScoreError("invalid_arguments", "The score has only one part; rehearsal mixes need at least two.")
        chosen = parts or [p["index"] for p in all_parts]
        if len(set(chosen)) != len(chosen) or any(not 1 <= p <= len(all_parts) for p in chosen):
            raise MuseScoreError("invalid_arguments", f"parts must list part numbers 1..{len(all_parts)} once each.")
        if len(chosen) > MAX_PARTS:
            raise MuseScoreError("invalid_arguments", f"At most {MAX_PARTS} parts per call.")
        with zipfile.ZipFile(base) as archive:
            settings = json.loads(archive.read("audiosettings.json")) if "audiosettings.json" in archive.namelist() else {}

        jobs, used = [], set()

        def plan(label: str, levels: dict, part: str | None, mix: str) -> None:
            name = _safe_name(f"{source.stem} - {label}")
            while name.lower() in used:
                name += "_"
            used.add(name.lower())
            jobs.append({"target": directory / f"{name}.{format}", "levels": levels, "part": part, "mix": mix})

        for number in chosen:
            focus = all_parts[number - 1]
            for mix in mixes:
                levels = {}
                for other in all_parts:
                    is_focus = other is focus
                    if mix == "emphasize":
                        balance = (-1.0 if is_focus else 1.0) if pan else 0.0
                        levels[other["part_id"]] = (focus_db if is_focus else others_db, balance)
                    elif mix == "omit":
                        levels[other["part_id"]] = (SILENT_DB if is_focus else 0.0, 0.0)
                    else:
                        levels[other["part_id"]] = (0.0 if is_focus else SILENT_DB, 0.0)
                plan(f"{focus['name']} - {MIXES[mix]}", levels, focus["name"], mix)
        if include_full_mix:
            plan("full mix", {p["part_id"]: (0.0, 0.0) for p in all_parts}, None, "full")

        clashes = [j["target"] for j in jobs if j["target"].exists()]
        if clashes and not overwrite:
            raise MuseScoreError("file_exists", f"Output exists: {clashes[0]}; pass overwrite=true to replace it.", path=str(clashes[0]))
        files = []
        for index, job in enumerate(jobs):
            mix_score = work / f"mix{index}.mscz"
            _write_mix(base, _mixer(settings, all_parts, job["levels"]), mix_score)
            exported = scores.export_score(str(mix_score), str(job["target"]), overwrite=overwrite, bitrate=bitrate)
            files.append({"part": job["part"], "mix": job["mix"], "path": exported["files"][0]["path"],
                          "bytes": exported["files"][0]["bytes"], "seconds": exported["seconds"]})
    return {"source": str(source), "format": format, "parts": [{"number": p["index"], "name": p["name"]} for p in all_parts],
            "levels_db": {"focus": focus_db, "others": others_db, "silent": SILENT_DB}, "pan": pan, "files": files}
