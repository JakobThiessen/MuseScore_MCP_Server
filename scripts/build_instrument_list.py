"""Regenerate src/musescore_mcp/instruments_4_7.json from the instruments.xml of an installed MuseScore.

Usage: python scripts/build_instrument_list.py "C:/Program Files/MuseScore 4/instruments/instruments.xml" 4.7.8
Ranges are concert MIDI pitches (amateur = aPitchRange, professional = pPitchRange), as MuseScore uses them.
"""
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def _range(text):
    if not text or "-" not in text:
        return None
    low, high = text.split("-", 1)
    return [int(low), int(high)]


def main(source: str, version: str) -> None:
    entries = []
    root = ET.parse(source).getroot()
    by_id = {i.get("id"): i for i in root.iter("Instrument")}

    def field(inst, name):
        # <init>other</init> inherits every field the instrument does not set itself
        seen = set()
        while inst is not None and inst.get("id") not in seen:
            seen.add(inst.get("id"))
            if inst.findtext(name) is not None:
                return inst.findtext(name)
            inst = by_id.get(inst.findtext("init") or "")
        return None

    for group in root.iter("InstrumentGroup"):
        for inst in group.findall("Instrument"):
            entry = {"id": inst.get("id"), "name": inst.findtext("longName") or inst.findtext("trackName") or "", "group": group.get("id"),
                     "staves": int(inst.findtext("staves") or 1), "musicxml_id": inst.findtext("musicXMLid") or ""}
            amateur, pro = _range(field(inst, "aPitchRange")), _range(field(inst, "pPitchRange"))
            if amateur:
                entry["range_amateur"] = amateur
            if pro:
                entry["range_pro"] = pro
            if field(inst, "drumset") == "1":
                entry["drumset"] = True
            if field(inst, "transposeChromatic"):
                entry["transpose_chromatic"] = int(field(inst, "transposeChromatic"))
            entries.append(entry)
    target = Path(__file__).resolve().parents[1] / "src" / "musescore_mcp" / "instruments_4_7.json"
    target.write_text(json.dumps({"musescore_version": version, "instruments": entries}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(entries)} instruments -> {target}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "4.7.8")
