"""Spike S1/S5: MuseScore CLI capabilities (headless). Works only on copies in a temp directory.

Usage: python spikes/s1_cli.py [path-to-mscz ...]   (default: two scores from Documents/MuseScore4/Scores)
Prints a JSON summary. Does not modify the source scores.
"""
import base64, json, os, shutil, subprocess, sys, tempfile, time, zipfile
from pathlib import Path

MUSESCORE = Path(os.environ.get("MUSESCORE_EXE", r"C:\Program Files\MuseScore 4\bin\MuseScore4.exe"))
SCORES = Path.home() / "Documents" / "MuseScore4" / "Scores"


def run(args, cwd, timeout=180):
    start = time.time()
    p = subprocess.run([str(MUSESCORE), *map(str, args)], cwd=cwd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr, round(time.time() - start, 1)


def json_out(stdout):
    start = stdout.find("{")
    return json.loads(stdout[start:]) if start >= 0 else None


def elements_json(stdout):
    """--score-elements prints '{"scoreElements": "[...]"}' with the inner JSON NOT escaped (invalid JSON); recover the inner text."""
    marker = '"scoreElements": "'
    start = stdout.find(marker)
    end = stdout.rfind('"' + chr(10) + '}')
    if start < 0 or end < 0:
        return []
    return json.loads(stdout[start + len(marker):end])


def notes(work, mscz):
    code, out, _, _ = run(["--score-elements", json.dumps({"types": ["Note"]}), mscz], work)
    items = elements_json(out)
    names = []
    for part in items:
        for group in part.get("types", []):
            for entry in group.get("Note", []):
                names.append((entry["measureIdx"], entry["beat"], entry["staffIdx"], entry["voiceIdx"], entry["name"]))
    return sorted(names)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sources = [Path(p) for p in sys.argv[1:]] or [SCORES / "Gott_ist_da.mscz", SCORES / "Am_Kreuz_C_Dur.mscz"]
    results = {"musescore": run(["--long-version"], ".")[1].strip(), "scores": {}}
    with tempfile.TemporaryDirectory(prefix="musescore-spike-") as base:
        work = Path(base)
        for src in sources:
            name = src.stem
            r = results["scores"][name] = {}
            shutil.copy(src, work / "a.mscz")
            # S1.1 batch job with several outputs per input
            job = [{"in": "a.mscz", "out": ["job.pdf", "job.mid", "job.musicxml"]}]  # nested lists are rejected (exit 1303)
            (work / "job.json").write_text(json.dumps(job), encoding="utf-8")
            code, _, err, sec = run(["-j", "job.json"], work)
            r["batch_job"] = {"exit": code, "seconds": sec, "outputs": {f: (work / f).exists() for f in ("job.pdf", "job.mid", "job.musicxml")}}
            # S1.2 transpose (by key) -> compare note names
            before = notes(work, "a.mscz")
            r["notes_before"] = len(before)
            code, out, _, sec = run(["--score-transpose", json.dumps({"mode": "by_key", "targetKey": 2, "direction": "closest"}), "a.mscz"], work)
            data = json_out(out)
            if data and data.get("mscz"):
                (work / "t.mscz").write_bytes(base64.b64decode(data["mscz"]))
                after = notes(work, "t.mscz")
                changed = sum(1 for x, y in zip(before, after) if x[4] != y[4])
                r["transpose_by_key"] = {"exit": code, "seconds": sec, "notes_after": len(after), "notes_changed": changed,
                                         "sample_before": [x[4] for x in before[:6]], "sample_after": [x[4] for x in after[:6]]}
            else:
                r["transpose_by_key"] = {"exit": code, "seconds": sec, "error": (out or "")[:300]}
            # S1.3 parts
            code, out, _, sec = run(["--score-parts", "a.mscz"], work)
            data = json_out(out)
            r["parts"] = {"exit": code, "seconds": sec, "names": data.get("parts") if data else None, "bins": len(data.get("partsBin", [])) if data else 0}
            # S1.4 import MusicXML -> MSCZ, S5 roundtrip metadata
            code, _, _, sec = run(["-o", "x.musicxml", "a.mscz"], work)
            code2, _, _, sec2 = run(["-o", "rt.mscz", "x.musicxml"], work)
            meta_a = json_out(run(["--score-meta", "a.mscz"], work)[1]) or {}
            meta_rt = json_out(run(["--score-meta", "rt.mscz"], work)[1]) or {}
            keys = ("measures", "pages", "keysig")
            before_rt = notes(work, "a.mscz")
            after_rt = notes(work, "rt.mscz") if (work / "rt.mscz").exists() else []
            lost = [n for n in before_rt if n[4:] not in [m[4:] for m in after_rt]] if after_rt else None
            r["musicxml_roundtrip"] = {"export_exit": code, "import_exit": code2, "seconds": [sec, sec2], "rt_exists": (work / "rt.mscz").exists(),
                                       "meta_equal": {k: (meta_a.get("metadata", {}).get(k), meta_rt.get("metadata", {}).get(k)) for k in keys},
                                       "notes": [len(before_rt), len(after_rt)]}
            # S5 MSCZ container: readable without MuseScore?
            with zipfile.ZipFile(work / "a.mscz") as z:
                members = z.namelist()
                mscx = next((m for m in members if m.endswith(".mscx")), None)
                head = z.read(mscx)[:200].decode("utf-8", "replace") if mscx else None
            r["mscz_container"] = {"members": members[:6], "mscx_head": head}
            # S1.5 image export
            code, _, _, sec = run(["-o", "img.png", "a.mscz"], work)
            r["png"] = {"exit": code, "seconds": sec, "files": sorted(p.name for p in work.glob("img*.png"))}
            for f in list(work.glob("*")):
                if f.name != "job.json":
                    f.unlink()
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
