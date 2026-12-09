"""Score templates shipped with MuseScore (and the user's own template folder) as starting points for new scores."""
from __future__ import annotations

import os
from pathlib import Path

from . import musescore, scores
from .errors import MuseScoreError

SUFFIXES = (".mscz", ".mscx")


def template_roots() -> list[Path]:
    """MuseScore's ``templates`` folder next to the executable, the user's Templates folder, MUSESCORE_MCP_TEMPLATES."""
    roots: list[Path] = []
    exe = musescore.find_musescore()
    if exe is not None:
        for parent in list(exe.resolve().parents)[:4]:
            if (parent / "templates").is_dir():
                roots.append(parent / "templates")
                break
    home = Path.home() / "Documents" / "MuseScore4" / "Templates"
    if home.is_dir():
        roots.append(home)
    for extra in os.environ.get("MUSESCORE_MCP_TEMPLATES", "").split(os.pathsep):
        if extra and Path(extra).is_dir():
            roots.append(Path(extra))
    return roots


def list_templates() -> dict:
    items = []
    for root in template_roots():
        for path in sorted(root.rglob("*")):
            if path.suffix.lower() in SUFFIXES and path.name != "My_First_Score.mscx":
                name = path.stem
                items.append({"name": name, "category": path.relative_to(root).parts[0] if len(path.relative_to(root).parts) > 1 else "", "path": str(path)})
    return {"templates": items, "count": len(items), "roots": [str(r) for r in template_roots()]}


def resolve_template(template: str) -> Path:
    candidate = Path(template)
    if candidate.is_absolute():
        if not candidate.is_file() or candidate.suffix.lower() not in SUFFIXES:
            raise MuseScoreError("file_not_found", f"Template not found (need an existing .mscz/.mscx file): {template}", template=template)
        return candidate
    needle = template.lower().replace(" ", "_")
    entries = list_templates()["templates"]
    exact = [e for e in entries if e["name"].lower() == needle or e["name"].lower().split("-", 1)[-1] == needle]
    matches = exact or [e for e in entries if needle in e["name"].lower()]
    if len(matches) != 1:
        raise MuseScoreError("template_not_found" if not matches else "template_ambiguous",
                             f"{'No template' if not matches else 'Several templates'} match '{template}'.",
                             candidates=[m["name"] for m in matches] or [e["name"] for e in entries])
    return Path(matches[0]["path"])


def create_from_template(template: str, output: str, overwrite: bool = False) -> dict:
    """Convert a template to a new score file; the template is never modified. Add title/composer afterwards with live_set_metadata."""
    source = resolve_template(template)
    result = scores.export_score(str(source), output, overwrite=overwrite)
    return {"template": str(source), "files": result["files"], "format": result["format"]}
