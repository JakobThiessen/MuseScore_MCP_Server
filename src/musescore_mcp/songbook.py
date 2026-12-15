"""File backend: songbook / setlist PDF from several scores.

Every score is exported to PDF by MuseScore (from a temporary copy; with ``page_numbers`` its own page numbers are switched off in
the copy's style). The pages are joined with pypdf; optional: a table of contents with clickable entries, continuous page numbers
at the bottom of every music page and a bookmark per score. Sources are never modified.
"""
from __future__ import annotations

import io
import math
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from . import scores
from .errors import MuseScoreError

MAX_SCORES = 100
DIGIT_WIDTH = 0.556            # Helvetica: every digit is 556/1000 em wide
AVERAGE_WIDTH = 0.5


def _pdf_text(text: str) -> str:
    data = text.encode("cp1252", errors="replace").decode("latin-1")
    return "(" + data.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _text_pages(pages: list[tuple[float, float, list[tuple]]]):
    """Build a small PDF in memory: per page (width, height, [(x, y, size, text, bold)]); returns a PdfReader."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    fonts = DictionaryObject()
    for key, base in (("/F1", "/Helvetica"), ("/F2", "/Helvetica-Bold")):
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject(base), NameObject("/Encoding"): NameObject("/WinAnsiEncoding")})
        fonts[NameObject(key)] = writer._add_object(font)
    for width, height, items in pages:
        page = writer.add_blank_page(width, height)
        ops = []
        for x, y, size, text, bold in items:
            ops.append(f"BT /{'F2' if bold else 'F1'} {size:g} Tf {x:.2f} {y:.2f} Td {_pdf_text(text)} Tj ET")
        stream = DecodedStreamObject()
        stream.set_data("\n".join(ops).encode("latin-1"))
        page[NameObject("/Contents")] = writer._add_object(stream)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
    buffer = io.BytesIO()
    writer.write(buffer)
    buffer.seek(0)
    return PdfReader(buffer)


def _without_page_numbers(source: Path, target: Path) -> None:
    """Copy a .mscz without MuseScore's own page numbers (``showPageNumber`` off, page macros removed from header/footer)."""
    with zipfile.ZipFile(source) as archive, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for info in archive.infolist():
            data = archive.read(info.filename)
            if info.filename.endswith(".mss"):
                text = data.decode("utf-8")
                if "<showPageNumber>" in text:
                    text = re.sub(r"<showPageNumber>\d</showPageNumber>", "<showPageNumber>0</showPageNumber>", text)
                else:
                    text = text.replace("<Style>", "<Style>\n    <showPageNumber>0</showPageNumber>", 1)
                # MuseScore 4 prints the page number through the $p/$P/$n macros of the header and footer fields
                text = re.sub(r"(<(?:even|odd)(?:Header|Footer)[LCR]>)([^<]*)(</)",
                              lambda m: m.group(1) + re.sub(r"\$[pPn]", "", m.group(2)) + m.group(3), text)
                data = text.encode("utf-8")
            out.writestr(info.filename, data)


def create_songbook(items: list[dict], output: str, title: str | None = None, table_of_contents: bool = True, page_numbers: bool = True,
                    overwrite: bool = False) -> dict:
    """Join several scores into one PDF with table of contents, continuous page numbers and bookmarks."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.annotations import Link
    if not 1 <= len(items) <= MAX_SCORES:
        raise MuseScoreError("invalid_arguments", f"items must contain 1..{MAX_SCORES} scores.")
    target = Path(output)
    if not target.is_absolute() or target.suffix.lower() != ".pdf":
        raise MuseScoreError("invalid_arguments", "output must be an absolute path ending in .pdf.")
    if not target.parent.is_dir():
        raise MuseScoreError("invalid_arguments", f"Output directory does not exist: {target.parent}")
    if target.exists() and not overwrite:
        raise MuseScoreError("file_exists", f"Output exists: {target}; pass overwrite=true to replace it.", path=str(target))
    if title is not None and len(title) > 200:
        raise MuseScoreError("invalid_arguments", "title is limited to 200 characters.")
    sources = []
    for index, item in enumerate(items):
        if not isinstance(item, dict) or "path" not in item:
            raise MuseScoreError("invalid_arguments", f"items[{index}] needs 'path'.")
        source = scores.resolve_score(item["path"])
        if source.resolve() == target.resolve():
            raise MuseScoreError("invalid_arguments", "output must differ from the sources.")
        sources.append((source, item.get("title")))

    with tempfile.TemporaryDirectory(prefix="ms-songbook-") as temp:
        work = Path(temp)
        entries = []
        for index, (source, given_title) in enumerate(sources):
            base = source
            if source.suffix.lower() != ".mscz":
                base = work / f"src{index}.mscz"
                scores.export_score(str(source), str(base))
            if page_numbers:
                plain = work / f"plain{index}.mscz"
                _without_page_numbers(base, plain)
                base = plain
            pdf = work / f"score{index}.pdf"
            scores.export_score(str(base), str(pdf))
            name = given_title
            if not name:
                info = scores.score_info(str(base)).get("metadata") or {}
                name = (info.get("title") or "").strip() or source.stem
            entries.append({"title": name, "source": str(source), "pdf": pdf, "pages": len(PdfReader(str(pdf)).pages)})

        first_page = PdfReader(str(entries[0]["pdf"])).pages[0]
        width, height = float(first_page.mediabox.width), float(first_page.mediabox.height)
        margin, line = 56.0, 20.0
        first_rows = int((height - 2 * margin - 90) // line)
        other_rows = int((height - 2 * margin) // line)
        toc_pages = 0
        if table_of_contents:
            toc_pages = 1 if len(entries) <= first_rows else 1 + math.ceil((len(entries) - first_rows) / other_rows)
        page = toc_pages
        for entry in entries:
            entry["first_page"] = page + 1
            page += entry["pages"]

        writer = PdfWriter()
        links = []
        if table_of_contents:
            pages, rows, number = [], [], 0
            heading = title or "Contents"
            y = height - margin - 30
            rows.append((width / 2 - len(heading) * 20 * AVERAGE_WIDTH / 2, y, 20, heading, True))
            y -= 60
            for entry in entries:
                if y < margin:
                    pages.append((width, height, rows))
                    rows, y = [], height - margin - 10
                    number += 1
                label = f"{entry['first_page']}"
                text = entry["title"] if len(entry["title"]) <= 70 else entry["title"][:67] + "..."
                rows.append((margin, y, 12, text, False))
                rows.append((width - margin - len(label) * 12 * DIGIT_WIDTH, y, 12, label, False))
                links.append((number, (margin - 2, y - 4, width - margin + 2, y + 13), entry["first_page"] - 1))
                y -= line
            pages.append((width, height, rows))
            for toc_page in _text_pages(pages).pages:
                writer.add_page(toc_page)
        for entry in entries:
            reader = PdfReader(str(entry["pdf"]))
            for offset, source_page in enumerate(reader.pages):
                added = writer.add_page(source_page)
                if page_numbers:
                    number = str(entry["first_page"] + offset)
                    w, h = float(added.mediabox.width), float(added.mediabox.height)
                    overlay = _text_pages([(w, h, [(w / 2 - len(number) * 10 * DIGIT_WIDTH / 2, 24, 10, number, False)])]).pages[0]
                    added.merge_page(overlay)
            writer.add_outline_item(title=entry["title"], page_number=entry["first_page"] - 1)
        for toc_index, rect, page_index in links:
            writer.add_annotation(page_number=toc_index, annotation=Link(rect=rect, target_page_index=page_index))
        if title:
            writer.add_metadata({"/Title": title})
        result_file = work / "songbook.pdf"
        with open(result_file, "wb") as handle:
            writer.write(handle)
        total = len(writer.pages)
        os.replace(result_file, target) if result_file.drive == target.drive else shutil.move(str(result_file), target)
    return {"output": str(target), "bytes": target.stat().st_size, "pages": total, "table_of_contents_pages": toc_pages,
            "entries": [{k: v for k, v in e.items() if k != "pdf"} for e in entries]}
