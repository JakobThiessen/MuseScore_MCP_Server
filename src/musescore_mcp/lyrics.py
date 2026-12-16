"""File backend: lay a lyric text under the notes of a staff, with automatic syllable splitting.

The text uses the conventions of ABC ``w:`` lines: words are separated by spaces, ``-`` splits syllables you split yourself, ``_``
holds the previous syllable over one more note, ``*`` skips a note, ``~`` puts two words on one note. Words without ``-`` are split
automatically:

- ``hyphenator="builtin"``: a rule set for German and English (vowel groups as syllable cores, one consonant goes to the next
  syllable, of several only the last; ``sch``, ``ch``, ``ck``, ``ph``, ``th``, ``qu`` stay together). It is approximate: compound
  words (``Haus-auf-ga-be``) and many English words need a ``-`` from you.
- ``hyphenator="pyphen"``: the dictionaries of the optional package ``pyphen`` (not installed with this server; **ungeprueft**).

Syllables go to the chords of one staff and voice in order, from ``measure_from``; tied continuations and grace notes get none.
The source is never modified.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from .errors import MuseScoreError
from .scoreedit import _finish, _prepare
from .spanners import _text

LANGUAGES = {"de": "de_DE", "en": "en_US"}
VOWELS = set("aeiouäöüyAEIOUÄÖÜYéèáàâêîôûÉ")
DIGRAPHS = {"de": {"ei", "ai", "au", "eu", "äu", "ie", "aa", "ee", "oo", "ey", "ay"},
            "en": {"ea", "ee", "oo", "ou", "ai", "ay", "oa", "oi", "oy", "ie", "ey", "au", "aw", "ow", "ew", "ui"}}
UNITS = {"de": ("sch", "qu", "ch", "ck", "ph", "th", "ß"), "en": ("qu", "tch", "sh", "ch", "ck", "ph", "th", "wh", "gh")}
GRACE_TAGS = {"acciaccatura", "appoggiatura", "grace4", "grace8after", "grace16", "grace16after", "grace32", "grace32after"}


def _segments(word: str, language: str) -> list[tuple[str, bool]]:
    """Split a word into (letters, is_vowel_group) units."""
    units, index, lower = [], 0, word.lower()
    while index < len(word):
        unit = next((u for u in UNITS[language] if lower.startswith(u, index)), None)
        if unit:
            units.append((word[index:index + len(unit)], False))
            index += len(unit)
            continue
        char = word[index]
        if char in VOWELS and not (char in "yY" and index == 0):
            if units and units[-1][1] and (units[-1][0][-1] + char).lower() in DIGRAPHS[language] and len(units[-1][0]) == 1:
                units[-1] = (units[-1][0] + char, True)
            else:
                units.append((char, True))
        else:
            units.append((char, False))
        index += 1
    return units


def builtin_syllables(word: str, language: str = "de") -> list[str]:
    """Approximate syllables of one word (letters only; punctuation stays at the ends)."""
    match = re.match(r"^(\W*)(.*?)(\W*)$", word)
    lead, core, trail = match.groups()
    if len(core) < 3 or not core.isalpha():
        return [word]
    units = _segments(core, language)
    if language == "en" and len(units) > 2 and units[-1] == ("e", True) and not units[-2][1] and sum(v for _, v in units) > 1:
        units[-2:] = [(units[-2][0] + "e", False)]                      # silent final e: "love", "time"
    nuclei = [i for i, (_, vowel) in enumerate(units) if vowel]
    if len(nuclei) < 2:
        return [word]
    cuts = []
    for left, right in zip(nuclei, nuclei[1:]):
        between = right - left - 1
        if between == 0:
            cuts.append(right)
        elif language == "en" and between >= 2 and units[left + 1][0].lower() == "n" and units[left + 2][0].lower() == "g":
            cuts.append(left + 3)                                     # "sing-ing"
        else:
            cuts.append(right - 1)
    pieces, start = [], 0
    for cut in cuts:
        pieces.append("".join(u for u, _ in units[start:cut]))
        start = cut
    pieces.append("".join(u for u, _ in units[start:]))
    pieces = [p for p in pieces if p]
    pieces[0], pieces[-1] = lead + pieces[0], pieces[-1] + trail
    return pieces


def _pyphen(language: str):
    try:
        import pyphen  # type: ignore[import-not-found]
    except ImportError as error:
        raise MuseScoreError("invalid_arguments", "hyphenator 'pyphen' needs the package pyphen (pip install pyphen); use 'builtin' or split words with '-'.") from error
    return pyphen.Pyphen(lang=LANGUAGES[language])


def syllabify(text: str, language: str = "de", hyphenator: str = "builtin") -> tuple[list[tuple[str, str] | None], list[str]]:
    """Text -> per note (syllable, syllabic) or None (no syllable on that note), plus the words that were split automatically."""
    if language not in LANGUAGES:
        raise MuseScoreError("invalid_arguments", f"language must be one of {', '.join(LANGUAGES)}.")
    if hyphenator not in ("builtin", "pyphen", "none"):
        raise MuseScoreError("invalid_arguments", "hyphenator must be 'builtin', 'pyphen' or 'none'.")
    dictionary = _pyphen(language) if hyphenator == "pyphen" else None
    result: list[tuple[str, str] | None] = []
    split: list[str] = []
    for word in text.replace("\\-", "\x00").split():
        if word in ("|", "/"):
            continue
        if "-" not in word.strip("-") and hyphenator != "none" and "~" not in word and word not in ("_", "*"):
            core = word.rstrip("_")
            holds_suffix = word[len(core):]
            if dictionary is not None:
                pieces = dictionary.inserted(core, hyphen="-").split("-")
            else:
                pieces = builtin_syllables(core, language)
            if len(pieces) > 1:
                split.append("-".join(pieces))
                word = "-".join(pieces) + holds_suffix
        pieces = word.split("-")
        real = [p for p in pieces if p not in ("", "_", "*")]
        count = 0
        for index, piece in enumerate(pieces):
            if (piece == "" and index > 0) or piece in ("_", "*"):
                result.append(None)
                continue
            if piece == "":
                continue
            holds = len(piece) - len(piece.rstrip("_"))
            piece = piece.rstrip("_")
            count += 1
            syllabic = "single" if len(real) == 1 else ("begin" if count == 1 else ("end" if count == len(real) else "middle"))
            result.append((piece.replace("~", " ").replace("\x00", "-"), syllabic))
            result.extend([None] * holds)
    return result, split


def _is_grace(chord: ET.Element) -> bool:
    return any(child.tag in GRACE_TAGS for child in chord)


def _tied_continuation(chord: ET.Element) -> bool:
    notes = chord.findall("Note")
    return bool(notes) and all(any(s.get("type") == "Tie" and s.find("prev") is not None for s in n.findall("Spanner")) for n in notes)


def add_lyrics(path: str, output: str, text: str, staff: int = 1, voice: int = 1, verse: int = 1, measure_from: int = 1, language: str = "de",
               hyphenator: str = "builtin", replace: bool = True, overwrite: bool = False) -> dict:
    if not text.strip():
        raise MuseScoreError("invalid_arguments", "text is empty.")
    if not 1 <= voice <= 4 or not 1 <= verse <= 20:
        raise MuseScoreError("invalid_arguments", "voice must be 1..4 and verse 1..20.")
    syllables, split = syllabify(text, language, hyphenator)
    source, target, tree, inner, score = _prepare(path, output, overwrite)
    staves = score.findall("Staff")
    if not 1 <= staff <= len(staves):
        raise MuseScoreError("invalid_arguments", f"staff must be 1..{len(staves)}.")
    measures = staves[staff - 1].findall("Measure")
    if not 1 <= measure_from <= len(measures):
        raise MuseScoreError("invalid_arguments", f"measure_from must be 1..{len(measures)}.")
    chords: list[tuple[int, ET.Element]] = []
    for number, measure in enumerate(measures[measure_from - 1:], measure_from):
        voices = measure.findall("voice")
        if voice <= len(voices):
            chords.extend((number, chord) for chord in voices[voice - 1].findall("Chord") if not _is_grace(chord) and not _tied_continuation(chord))
    if not chords:
        raise MuseScoreError("invalid_arguments", f"Staff {staff}, voice {voice} has no notes from measure {measure_from}.")
    placed, replaced, last_measure = 0, 0, measure_from
    for (number, chord), syllable in zip(chords, syllables):
        if replace:
            for old in chord.findall("Lyrics"):
                if int(_text(old, "no") or 0) == verse - 1:
                    chord.remove(old)
                    replaced += 1
        if syllable is None:
            continue
        element = ET.Element("Lyrics")
        if verse > 1:
            ET.SubElement(element, "no").text = str(verse - 1)
        if syllable[1] != "single":
            ET.SubElement(element, "syllabic").text = syllable[1]
        ET.SubElement(element, "text").text = syllable[0]
        children = list(chord)
        index = next((i for i, c in enumerate(children) if c.tag == "Note"), len(children))
        chord.insert(index, element)
        placed += 1
        last_measure = number
    result = _finish(source, target, tree, inner, staff=staff, voice=voice, verse=verse)
    result.update({"syllables_placed": placed, "replaced": replaced, "last_measure": last_measure,
                   "unused_syllables": max(0, len(syllables) - len(chords)), "notes_without_text": max(0, len(chords) - len(syllables)),
                   "hyphenator": hyphenator, "split_words": split[:200]})
    if hyphenator == "builtin" and split:
        result["note"] = "Automatic splitting is approximate: check split_words and write '-' yourself where it is wrong."
    return result


def _read_score(path: str) -> tuple:
    from . import scores
    from .spanners import _read
    source = scores.resolve_score(path)
    if source.suffix.lower() not in (".mscz", ".mscx"):
        raise MuseScoreError("unsupported_format", "This tool reads .mscz/.mscx files; convert other formats first (export_score).")
    tree, _inner = _read(source)
    score = tree.getroot().find("Score")
    if score is None or not score.findall("Staff"):
        raise MuseScoreError("unsupported_format", "No <Score>/<Staff> content found (is this a MuseScore 4 file?).")
    return source, score


def export_lyrics(path: str, output: str | None = None, staff: int | None = None, verses: list[int] | None = None, line_breaks: str = "measure",
                  title: bool = True, overwrite: bool = False) -> dict:
    """Read the lyrics of a score as text per staff and verse (syllables of one word joined, melismas dropped); optionally write them to a .txt file."""
    from pathlib import Path
    if line_breaks not in ("none", "measure", "punctuation"):
        raise MuseScoreError("invalid_arguments", "line_breaks must be 'none', 'measure' or 'punctuation'.")
    target = None
    if output is not None:
        target = Path(output)
        if not target.is_absolute() or target.suffix.lower() != ".txt":
            raise MuseScoreError("invalid_arguments", "output must be an absolute path ending in .txt.")
        if not target.parent.is_dir():
            raise MuseScoreError("invalid_arguments", f"Output directory does not exist: {target.parent}")
        if target.exists() and not overwrite:
            raise MuseScoreError("file_exists", f"Output exists: {target}; pass overwrite=true to replace it.", path=str(target))
    source, score = _read_score(path)
    staves = score.findall("Staff")
    if staff is not None and not 1 <= staff <= len(staves):
        raise MuseScoreError("invalid_arguments", f"staff must be 1..{len(staves)}.")
    wanted = set(verses) if verses else None
    result_staves = []
    for number, element in enumerate(staves, 1):
        if staff is not None and number != staff:
            continue
        # verse -> list of (measure, syllabic, text)
        by_verse: dict[int, list[tuple[int, str, str]]] = {}
        for measure_number, measure in enumerate(element.findall("Measure"), 1):
            for voice in measure.findall("voice"):
                for chord in voice.findall("Chord"):
                    for lyric in chord.findall("Lyrics"):
                        text = _text(lyric, "text")
                        if text is None:
                            continue
                        verse = int(_text(lyric, "no") or 0) + 1
                        if wanted is None or verse in wanted:
                            by_verse.setdefault(verse, []).append((measure_number, _text(lyric, "syllabic") or "single", text))
        entries = []
        for verse in sorted(by_verse):
            lines: list[str] = []
            current, last_measure, joined = "", None, False
            for measure_number, syllabic, text in by_verse[verse]:
                new_line = (line_breaks == "measure" and last_measure is not None and measure_number != last_measure and not joined) or \
                           (line_breaks == "punctuation" and current and current.rstrip()[-1:] in ".,;:!?" and not joined)
                if new_line:
                    lines.append(current.strip())
                    current = ""
                elif current and not joined:
                    current += " "
                current += text
                joined = syllabic in ("begin", "middle")
                last_measure = measure_number
            if current.strip():
                lines.append(current.strip())
            entries.append({"verse": verse, "syllables": len(by_verse[verse]), "text": "\n".join(lines)})
        if entries:
            result_staves.append({"staff": number, "verses": entries})
    if not result_staves:
        raise MuseScoreError("invalid_arguments", "The score has no lyrics" + (" for the chosen staff/verses." if staff or verses else "."))
    heading = next((m.text for m in score.findall("metaTag") if m.get("name") == "workTitle"), None)
    blocks = []
    for item in result_staves:
        for entry in item["verses"]:
            blocks.append((f"{entry['verse']}." if len(item["verses"]) > 1 else "") + ("\n" if len(item["verses"]) > 1 else "") + entry["text"])
    document = ((heading.strip() + "\n\n") if title and heading and heading.strip() else "") + "\n\n".join(blocks) + "\n"
    result = {"source": str(source), "staves": result_staves, "document": document}
    if target is not None:
        target.write_text(document, encoding="utf-8")
        result["output"] = str(target)
    return result
