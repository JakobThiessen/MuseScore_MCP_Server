"""MuseScore MCP server (stdio). File backend: read side, export, and editing (transpose, parts, batch, create)."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field

from . import __version__, abc, analysis, chords, clicktrack, compare, difficulty, drums, editing, exercises, filemeta, functions, generate, leadsheet, live, lyrics, measure_repeat, musescore, pianoreduction, plugin_install, proofread, ranges, rehearsal, scoreedit, scores, scripting, simplify, songbook, spanners, structure, templates, textexport, toolsets, voiceleading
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
    (plugin 'MuseScore MCP Live' in the running MuseScore, see live_status) is true only while that plugin is connected. Editing tools write new files and never modify the source. Read-only.
    """
    try:
        info = musescore.version_info()
    except MuseScoreError as error:
        info = {"path": None, "version": None, "error": error.as_dict()}
    return {"server_version": __version__, "musescore": info,
            "backends": {"file": info.get("version") is not None, "live": live.BRIDGE.status()["connected"]},
            "toolsets": sorted(toolsets.enabled()),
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
def score_structure(
    path: AbsPath,
    part: Annotated[int, Field(ge=1, le=64, description="Part to read (1-based); structure marks are the same in practice for all parts.")] = 1,
) -> dict[str, Any]:
    """Read the structure of a score file: time/key changes, tempo, repeat signs (with count), volta endings, segno/coda/jump marks, rehearsal marks and special barlines, per measure.

    Read-only; goes through a MusicXML export (MuseScore headless unless the file is already .musicxml). Only measures with something to report are listed.
    Errors: invalid_arguments, file_not_found, unsupported_format, musescore_failed, musicxml_parse_failed, timeout.
    """
    return _guard(structure.score_structure, path, part)


@mcp.tool()
def find_repeated_measures(
    path: AbsPath,
    part: Annotated[int, Field(ge=1, le=64)] = 1,
    max_length: Annotated[int, Field(ge=1, le=16, description="Longest block of measures to test for immediate repetition.")] = 8,
) -> dict[str, Any]:
    """Find identical measures and blocks of measures that repeat right after themselves (candidates for repeat signs). Suggestions only; the file is not changed.

    Compares pitches, durations and voices (ignores lyrics, chord symbols, text); rest-only measures are skipped. Apply a suggestion in the open score with live_set_repeats.
    Errors: invalid_arguments, file_not_found, unsupported_format, musescore_failed, musicxml_parse_failed, timeout.
    """
    return _guard(structure.find_repeated_measures, path, part, max_length)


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


class VoltaSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measure_from: int = Field(ge=1, le=100000, description="First measure of the volta bracket.")
    measure_to: int = Field(ge=1, le=100000, description="Last measure of the bracket.")
    endings: list[int] = Field(min_length=1, max_length=9, description="Ending numbers shown, e.g. [1] or [1, 2].")
    closed: bool = Field(default=True, description="Closing hook at the end (true for the first ending, false for the last).")
    repeat_end: bool = Field(default=False, description="Also put a repeat barline at the end of measure_to (usual for the first ending).")


class HairpinSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["crescendo", "diminuendo"]
    measure: int = Field(ge=1, le=100000, description="Start measure.")
    beat: float = Field(default=0, ge=0, lt=64, description="Start beat in quarter notes from the measure start (0 = first beat); must be a note/rest start.")
    to_measure: int | None = Field(default=None, ge=1, le=100000, description="End measure (default: the start measure).")
    to_beat: float | None = Field(default=None, ge=0, le=64, description="End beat in quarter notes; default: end of to_measure.")
    staff: int = Field(default=1, ge=1, le=64)
    voice: int = Field(default=1, ge=1, le=4)
    placement: Literal["above", "below"] = "below"


class GlissandoSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measure: int = Field(ge=1, le=100000, description="Measure of the start note.")
    beat: float = Field(ge=0, lt=64, description="Beat (quarter notes from the measure start) of the start note.")
    to_measure: int | None = Field(default=None, ge=1, le=100000, description="Measure of the end note (default: same measure).")
    to_beat: float = Field(ge=0, lt=64, description="Beat of the end note.")
    note: int = Field(default=1, ge=1, le=16, description="Start note within a chord (file order, usually lowest first).")
    to_note: int = Field(default=1, ge=1, le=16, description="End note within a chord.")
    staff: int = Field(default=1, ge=1, le=64)
    voice: int = Field(default=1, ge=1, le=4)
    style: Literal["straight", "wavy"] = "straight"
    text: str | None = Field(default=None, max_length=20, description="Optional text on the line, e.g. gliss.")


@mcp.tool()
def add_spanners(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx, MuseScore 4); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new .mscz or .mscx file.")],
    voltas: Annotated[list[VoltaSpec] | None, Field(max_length=32)] = None,
    hairpins: Annotated[list[HairpinSpec] | None, Field(max_length=32)] = None,
    overwrite: Annotated[bool, Field(strict=True)] = False,
    glissandi: Annotated[list[GlissandoSpec] | None, Field(max_length=32)] = None,
) -> dict[str, Any]:
    """Write a copy of a score with voltas (1st/2nd endings), hairpins (crescendo/diminuendo) and/or glissandi (line between two notes) added, by editing the score file. The live plugin API cannot create these. Voltas go on staff 1; hairpins need positions on note starts and voices without tuplets (whole measures always work). The result is re-opened by MuseScore to count the elements."""
    return _guard(spanners.add_spanners, path, output, [v.model_dump() for v in voltas or []], [h.model_dump() for h in hairpins or []], overwrite, [g.model_dump() for g in glissandi or []])


class BarlineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measure: int = Field(ge=1, le=100000, description="The barline at the END of this measure.")
    style: Literal["normal", "double", "dashed", "dotted", "final", "heavy", "reverse_final", "short", "tick"]


class GhostNoteItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measure: int = Field(ge=1, le=100000)
    beat: float = Field(default=0, ge=0, lt=64, description="Beat of the note (quarter notes from the measure start).")
    note: int = Field(default=1, ge=1, le=16, description="Note within a chord (file order, usually lowest first).")
    staff: int = Field(default=1, ge=1, le=64)
    voice: int = Field(default=1, ge=1, le=4)


@mcp.tool()
def set_barlines(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new .mscz or .mscx file.")],
    items: Annotated[list[BarlineItem], Field(min_length=1, max_length=128)],
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Write a copy of a score with other barlines (double, dashed, dotted, final, heavy, ...) at the end of measures, on all staves, by editing the score file (the plugin API cannot). Repeat signs are set with the live repeat tools."""
    return _guard(scoreedit.set_barlines, path, output, [i.model_dump() for i in items], overwrite)


@mcp.tool()
def set_metadata(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new .mscz or .mscx file.")],
    tags: Annotated[dict[str, str], Field(min_length=1, max_length=32, description="title, subtitle, composer, lyricist, arranger, copyright or any other meta tag -> text. Title, subtitle, composer and lyricist also update the title frame.")],
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Write a copy of a score with new metadata (title, composer, ...) and matching title-frame texts, by editing the score file (no MuseScore window needed)."""
    return _guard(filemeta.set_metadata, path, output, tags, overwrite)


@mcp.tool()
def set_tempo(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new .mscz or .mscx file.")],
    measure: Annotated[int, Field(ge=1, le=100000)],
    bpm: Annotated[float, Field(ge=10, le=400)],
    beat: Annotated[float, Field(ge=0, le=64, description="0-based beat in quarter notes; a note or rest must start there (staff 1, voice 1).")] = 0,
    unit: Annotated[Literal["quarter", "half", "eighth", "dotted_quarter"], Field(description="Beat unit the bpm refers to.")] = "quarter",
    text: Annotated[str | None, Field(max_length=100, description="Optional word in front, e.g. Allegro.")] = None,
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Write a copy of a score with a tempo mark (replacing an existing one at that position) by editing the score file."""
    return _guard(filemeta.set_tempo, path, output, measure, bpm, beat, unit, text, overwrite)


@mcp.tool()
def keep_parts(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new .mscz or .mscx file.")],
    parts: Annotated[list[int] | None, Field(min_length=1, max_length=64, description="1-based part numbers to keep.")] = None,
    staves: Annotated[list[int] | None, Field(min_length=1, max_length=64, description="Alternative to parts: 1-based staff numbers; the parts owning them are kept.")] = None,
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Write a copy of a score that contains only the listed instruments (give parts or staves), by editing the score file. Title frame, repeats, breaks, tempo marks, rehearsal marks and voltas move to the first staff that stays. For the live equivalent use live_remove_instrument."""
    return _guard(filemeta.keep_parts, path, output, parts, overwrite, staves)


@mcp.tool()
def export_instruments(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new file; the extension selects the format (pdf, png, svg, musicxml, mxl, mid, mscz).")],
    parts: Annotated[list[int] | None, Field(min_length=1, max_length=64, description="1-based part numbers (instruments) to include.")] = None,
    staves: Annotated[list[int] | None, Field(min_length=1, max_length=64, description="Alternative to parts: 1-based staff numbers; the parts owning them are included.")] = None,
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Write single instruments of a score as their own sheet (e.g. a PDF of only the violin), without MuseScore's parts feature: the other instruments are removed in a temporary copy, which is then exported. Tempo marks, rehearsal marks, repeats and the title are kept. The source is never modified."""
    return _guard(filemeta.export_instruments, path, output, parts, staves, overwrite)


@mcp.tool()
def list_instruments(
    query: Annotated[str | None, Field(max_length=80, description="Filter by text in id, name, group or MusicXML id, e.g. 'guitar'.")] = None,
    limit: Annotated[int, Field(ge=1, le=700)] = 200,
) -> dict[str, Any]:
    """List the instrument ids of the installed MuseScore (name, group, staves). Use an id with live_add_instrument."""
    return _guard(analysis.list_instruments, query, limit)


@mcp.tool()
def check_instrument_ranges(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
    output: Annotated[str | None, Field(description="Optional absolute .mscz/.mscx path: writes a copy with the reported notes coloured (red = outside the professional range, orange = outside the amateur range).")] = None,
    level: Annotated[Literal["amateur", "professional"], Field(description="'amateur' reports notes outside the amateur range (and the professional one); 'professional' only notes outside the professional range.")] = "amateur",
    overwrite: Annotated[bool, Field(strict=True, description="Replace an existing output file.")] = False,
) -> dict[str, Any]:
    """Check every note against the pitch range of its instrument (MuseScore's amateur and professional ranges, sounding pitch). Drum sets are skipped.

    Per part: range, lowest/highest note, counts; per finding: part, staff, measure (1-based, pickup = 1), voice, beat (quarters from the measure start),
    pitch (sounding) and written_pitch for transposing instruments. Errors: invalid_arguments, file_not_found, unsupported_format, file_exists, musescore_failed.
    """
    return _guard(ranges.check_instrument_ranges, path, output, level, overwrite)


@mcp.tool()
def proofread_score(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
    checks: Annotated[list[Literal["metadata", "measure_length", "range", "dynamics", "articulation", "voice_leading", "leaps", "spelling", "empty_parts", "melisma_slurs", "syncopation"]] | None,
                      Field(max_length=11, description="Checks to run; default all.")] = None,
    voice_leading_parts: Annotated[Literal["vocal", "all"], Field(description="Parallel fifths/octaves: only between vocal parts (default) or between all monophonic lines.")] = "vocal",
    max_findings: Annotated[int, Field(ge=1, le=1000)] = 300,
) -> dict[str, Any]:
    """Proofread a score and return a report with measure references: missing title/tempo, measure lengths, notes outside the instrument range,
    parts starting without dynamics, different articulations in parts with the same rhythm, parallel fifths/octaves and leaps over an octave in
    vocal lines, double accidentals, empty parts, melismas without a slur, notes syncopated across the middle of a 4/4 or 2/2 measure. Severity: error, warning, info. 'report' is the same as readable text. Read-only.

    Errors: invalid_arguments, file_not_found, unsupported_format (only .mscz/.mscx; convert others with export_score).
    """
    return _guard(proofread.proofread_score, path, checks, voice_leading_parts, max_findings)


@mcp.tool()
def analyze_harmony(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
    measure_from: Annotated[int, Field(ge=1, le=100000)] = 1,
    measure_to: Annotated[int | None, Field(ge=1, le=100000)] = None,
    step: Annotated[float, Field(ge=0.5, le=8, description="Analysis grid in quarter notes (1 = every beat).")] = 1.0,
) -> dict[str, Any]:
    """Name the chords of a score from the pitches of all pitched parts (template match on pitch classes: triads, sevenths, sus, power chords; slash chord for other bass notes). Not a functional/key analysis."""
    return _guard(analysis.analyze_harmony, path, measure_from, measure_to, step)


@mcp.tool()
def analyze_difficulty(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
) -> dict[str, Any]:
    """Estimate how hard a score is, per part and overall: range, notes outside the amateur range, smallest note value and share of fast notes, tuplets, leaps, chromatic notes, notes per measure, simultaneous notes, key/time signature changes and tempo. Each part and the score get a level 1 (very easy) to 5 (very hard).

    A heuristic for orientation (which part needs rehearsal, does the piece suit the ensemble); harmony and style are not measured. Read-only.
    Errors: invalid_arguments (no notes), file_not_found, unsupported_format.
    """
    return _guard(difficulty.analyze_difficulty, path)


@mcp.tool()
def compare_scores(
    path_a: Annotated[str, Field(min_length=1, description="Absolute path of the first (older) score (.mscz or .mscx); never modified.")],
    path_b: Annotated[str, Field(min_length=1, description="Absolute path of the second (newer) score (.mscz or .mscx); never modified.")],
    ignore: Annotated[list[Literal["notes", "lyrics", "chords", "dynamics", "tempo", "articulations", "text", "signatures"]] | None,
                      Field(max_length=8, description="Categories that are not compared.")] = None,
    max_differences: Annotated[int, Field(ge=1, le=2000)] = 200,
) -> dict[str, Any]:
    """Compare two versions of a score and list what changed per staff and measure: notes and rests, lyrics, chord symbols, dynamics, tempo, articulations, texts, key/time signatures, plus part/staff/measure counts and metadata (title, composer, ...). 'removed' lines exist only in A, 'added' only in B.

    Parts and staves are matched by position. Slurs, hairpins, layout and playback settings are not compared. Read-only.
    Errors: invalid_arguments, file_not_found, unsupported_format.
    """
    return _guard(compare.compare_scores, path_a, path_b, ignore, max_differences)


@mcp.tool()
def export_click_track(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute .wav path of the click track.")],
    count_in: Annotated[int, Field(ge=0, le=8, description="Count-in measures before the music (in the start tempo and meter).")] = 1,
    bpm: Annotated[float | None, Field(ge=20, le=400, description="Fixed tempo in quarter notes per minute instead of the tempo marks of the score.")] = None,
    subdivide: Annotated[bool, Field(strict=True, description="Add quiet clicks between the beats (eighth notes).")] = False,
    follow_repeats: Annotated[bool, Field(strict=True, description="Play repeats, voltas and D.C./D.S. jumps like MuseScore; false = written order.")] = True,
    measure_from: Annotated[int, Field(ge=1, le=100000)] = 1,
    measure_to: Annotated[int | None, Field(ge=1, le=100000)] = None,
    overwrite: Annotated[bool, Field(strict=True, description="Replace an existing output file.")] = False,
) -> dict[str, Any]:
    """Write a click track (metronome with count-in, mono 16-bit WAV) that follows the time signatures and tempo marks of a score, with an accented first beat. 6/8, 9/8 and 12/8 click in dotted quarters. Gradual tempo changes (rit./accel.) are not followed. Does not need MuseScore; the score is never modified.

    Use it with export_rehearsal_tracks or play it to a choir. Errors: invalid_arguments, file_not_found, unsupported_format, file_exists.
    """
    return _guard(clicktrack.create_click_track, path, output, count_in, bpm, subdivide, follow_repeats, measure_from, measure_to, overwrite)


@mcp.tool()
def analyze_functions(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
    key: Annotated[str | None, Field(description="Key to analyse in, e.g. C, Am, F#m, Bb, 'd minor'. Default: detected from the notes (pitch-class profile with a bonus for the key signature).")] = None,
    measure_from: Annotated[int, Field(ge=1)] = 1,
    measure_to: Annotated[int | None, Field(ge=1, description="Default: last measure.")] = None,
    step: Annotated[float, Field(ge=0.5, le=8, description="Chord grid in quarter notes.")] = 1.0,
) -> dict[str, Any]:
    """Functional harmony of a score: the key, every chord as roman numeral with inversion figures (I, V65, ii7, vii\u00b0 ...) and function (T tonic, S subdominant, D dominant), the progression and cadences (authentic, plagal, deceptive, half).

    A heuristic for orientation: chords are template matches per beat (passing notes are not filtered), one key for the whole range, no modulations. analyze_harmony gives the plain chord names. Read-only.
    Errors: invalid_arguments (bad key or range, no pitched notes), file_not_found, unsupported_format.
    """
    return _guard(functions.analyze_functions, path, key, measure_from, measure_to, step)


@mcp.tool()
def check_voice_leading(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
    parts: Annotated[list[int] | None, Field(max_length=16, description="Part numbers (1-based) to check; default all. At most 8 lines (staff/voice) in total.")] = None,
    measure_from: Annotated[int, Field(ge=1)] = 1,
    measure_to: Annotated[int | None, Field(ge=1, description="Default: last measure.")] = None,
    checks: Annotated[list[Literal["parallel_fifths", "parallel_octaves", "hidden", "crossing", "spacing", "leaps"]] | None,
                      Field(max_length=6, description="Default: all checks.")] = None,
    max_issues: Annotated[int, Field(ge=1, le=1000)] = 200,
) -> dict[str, Any]:
    """Check the voice leading between all pairs of lines (every staff and voice of every part is one line): parallel fifths and octaves (error), hidden fifths/octaves in the outer lines, voice crossing in score order, spacing of more than an octave between the upper lines, and leaps larger than an octave. Each issue has measure, beat, the lines and the notes.

    Textbook rules for orientation, not a verdict (a keyboard or modern texture breaks them on purpose). Chords inside a line: the highest note counts; pitches are sounding pitches. Read-only.
    Errors: invalid_arguments (fewer than two or more than 8 pitched lines, unknown check), file_not_found, unsupported_format.
    """
    return _guard(voiceleading.check_voice_leading, path, parts, measure_from, measure_to, checks, max_issues)


# --- prompts: ready-made workflows built from the tools (the text only names tools; tests check that every named tool exists) ---


@mcp.prompt(title="Prepare a choir or ensemble rehearsal")
def prepare_rehearsal(path: str, voices: str = "") -> str:
    """Rehearsal package for a score: check it, then practice tracks, lyrics, chords and a click track."""
    focus = f" Focus on these voices/parts: {voices}." if voices else ""
    return (f"Prepare a rehearsal for the score {path}.{focus} Work on copies only; never change the original.\n"
            "1. `proofread_score` and `check_instrument_ranges`: report real problems (missing lyrics, ranges, repeats) before anything else.\n"
            "2. `analyze_difficulty`: say which part needs the most rehearsal.\n"
            "3. `export_rehearsal_tracks`: practice mixes per voice (own voice loud, others soft) in a new folder.\n"
            "4. `export_lyrics` and `list_chords`: lyric sheet and chord overview.\n"
            "5. `export_click_track`: a count-in click for the tempo of the piece.\n"
            "Finish with a short list of the files and where they are, and what you could not check.")


@mcp.prompt(title="Review a score")
def review_score(path: str) -> str:
    """Proofread, ranges, voice leading and harmony of a score as one report."""
    return (f"Review the score {path} without changing it.\n"
            "1. `proofread_score`: notation problems.\n"
            "2. `check_instrument_ranges`: notes outside the range of each instrument.\n"
            "3. `check_voice_leading`: parallel fifths/octaves, crossings, spacing (textbook rules; say if the texture, e.g. piano, makes them irrelevant).\n"
            "4. `analyze_functions`: key, roman numerals, cadences.\n"
            "5. `analyze_difficulty`: playability.\n"
            "Report findings by measure, most serious first, and mark what is a heuristic.")


@mcp.prompt(title="Make a simpler or reduced version")
def simplify_and_reduce(path: str, goal: str = "easier for beginners") -> str:
    """Derive an easier or reduced version of a score."""
    return (f"Make a version of {path} that is {goal}. The original stays untouched; write to a new file.\n"
            "1. `analyze_difficulty` to see what is hard.\n"
            "2. `simplify_score` for rhythm and ornaments, or `create_piano_reduction` to fold several parts into two staves.\n"
            "3. `compare_scores` between original and new version to list what changed.\n"
            "Tell the user what was dropped or simplified.")


@mcp.prompt(title="Lead sheet and chords")
def lead_sheet_workflow(path: str) -> str:
    """Lead sheet and chord overview for a song."""
    return (f"Make a lead sheet for {path}.\n"
            "1. `list_chords`: are chord symbols already in the score? If not, use `analyze_harmony` or `analyze_functions` to find them.\n"
            "2. `create_lead_sheet`: melody with chord symbols and lyrics in a new file.\n"
            "3. `convert_chord_symbols` if the user wants another notation (e.g. German H/B).\n"
            "Check the result with `proofread_score`.")


@mcp.prompt(title="Write a score from an idea")
def compose_from_idea(idea: str) -> str:
    """Create a new score from a description."""
    return (f"Create a score for this idea: {idea}\n"
            "1. Write the music as ABC notation and create the file with `create_score_from_abc` (one voice per part, put key, meter and tempo in the header).\n"
            "2. Verify with `proofread_score` and `check_instrument_ranges`; for several voices also `check_voice_leading`.\n"
            "3. Add words with `add_lyrics` if it is a song.\n"
            "Show the user the ABC and the result of the checks.")


@mcp.prompt(title="Edit the open score live")
def edit_live(task: str) -> str:
    """Change the score that is open in MuseScore, step by step, safely."""
    return (f"Change the open score in MuseScore live: {task}\n"
            "1. `live_status` and `live_info`: is the plugin connected, which score, how many measures and parts?\n"
            "2. `live_read_selection` or `live_read`: look at the measures involved before writing.\n"
            "3. Make the change with the specific live tool (e.g. `live_write_measure`, `live_set_chord_symbols`, `live_apply_harmony`); one measure at a time for larger edits.\n"
            "4. Read back with `live_read` and compare with what was intended.\n"
            "5. If something is wrong, `live_undo`. Tell the user about changes that need the MuseScore window in front (ties, slurs, deleting).")


@mcp.tool()
def export_notation(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
    format: Annotated[Literal["abc", "lilypond"], Field(description="abc = ABC notation (.abc), lilypond = LilyPond source (.ly).")],
    output: Annotated[str | None, Field(description="Absolute path of the text file to write (.abc or .ly). Omit to get the text in the result (up to 30000 characters).")] = None,
    parts: Annotated[list[int] | None, Field(max_length=32, description="Part numbers (1-based) to export; default all.")] = None,
    title: Annotated[str | None, Field(description="Title line; default: the title of the score.")] = None,
    overwrite: Annotated[bool, Field(description="Replace an existing output file.")] = False,
) -> dict[str, Any]:
    """Export a score as ABC notation or LilyPond source text (read-only on the score). One voice per staff and voice. Carried over: notes, chords, rests, ties, tuplets, key/time/tempo changes, chord symbols, lyrics (all verses), dynamics, staccato/accent, repeat barlines. Not carried over (counted in `warnings`): grace notes, slurs, voltas (ABC gets the ending numbers), ornaments, fermatas, text marks, clef changes inside a staff.

    ABC output is checked by importing it again with create_score_from_abc (tests). The LilyPond text is NOT compiled by this project (unverified): run lilypond on it before relying on it. Written pitches are kept (transposing instruments stay as written).
    Errors: invalid_arguments (bad format/output/range, no pitched notes), output_exists, file_not_found, unsupported_format.
    """
    return _guard(textexport.export_notation, path, format, output, parts, title, overwrite)


@mcp.tool()
def create_piano_reduction(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute output file path; the extension selects the format (mscz, pdf, musicxml, ...).")],
    parts: Annotated[list[int] | None, Field(max_length=64, description="Parts (1-based) to include; default all pitched parts.")] = None,
    split: Annotated[int, Field(ge=36, le=84, description="MIDI pitch where the hands split: notes from here up go to the right hand (60 = middle C).")] = 60,
    title: Annotated[str | None, Field(max_length=200, description="Title; default the title of the source.")] = None,
    overwrite: Annotated[bool, Field(strict=True, description="Replace an existing output file.")] = False,
) -> dict[str, Any]:
    """Reduce several parts (e.g. a choir SATB) to a piano score with two staves: all pitched notes are split by pitch into a right and a left hand and written as chords, sustained notes tied. Title, composer, tempo, key and time signatures are kept; lyrics, dynamics and articulations are not.

    Everything is rounded to sixteenth notes (tuplets are not kept); the result reports how many notes moved and the largest chord per hand. Chords are not thinned out. The source is never modified.
    Errors: invalid_arguments, file_not_found, unsupported_format, file_exists, musescore_failed, timeout.
    """
    return _guard(pianoreduction.create_piano_reduction, path, output, parts, split, title, overwrite)


@mcp.tool()
def create_lead_sheet(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the full score; never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute output file path; the extension selects the format (mscz, pdf, musicxml, ...).")],
    melody_part: Annotated[int, Field(ge=1, le=64, description="Part (1-based) that carries the melody; its first staff, voice 1, top note of chords is kept.")] = 1,
    chords: Annotated[Literal["auto", "existing", "analysis"], Field(description="'existing' = chord symbols already in the score (any part), 'analysis' = recognised from the other parts (all parts if there is only one), 'auto' = existing if there are any.")] = "auto",
    chord_rhythm: Annotated[Literal["beat", "half", "measure"], Field(description="Analysis grid: every beat, every half note, or one chord per measure.")] = "beat",
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
) -> dict[str, Any]:
    """Make a lead sheet from a full score: the melody part (lyrics kept) with chord symbols above it; all other parts are removed. The source is never modified.

    Recognised chords are spelled for the key signature (sharps/flats). A chord change inside a long melody note is placed with an offset.
    Errors: invalid_arguments, file_not_found, unsupported_format, file_exists, musescore_failed, timeout.
    """
    return _guard(leadsheet.create_lead_sheet, path, output, melody_part, chords, chord_rhythm, overwrite)


@mcp.tool()
def convert_chord_symbols(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute .mscz/.mscx path of the new score.")],
    mode: Annotated[Literal["transpose", "capo", "nashville", "roman"], Field(description="transpose: move chord symbols by semitones; capo: chord shapes for a capo on a fret; nashville: Nashville numbers; roman: roman numerals.")],
    semitones: Annotated[int | None, Field(ge=-11, le=11, description="transpose only.")] = None,
    capo: Annotated[int | None, Field(ge=1, le=11, description="capo only: fret of the capo.")] = None,
    key: Annotated[str | None, Field(max_length=4, description="nashville/roman: key such as 'G', 'Em', 'Bb', 'F#m'; default the key signature of each measure as major.")] = None,
    overwrite: Annotated[bool, Field(strict=True, description="Replace an existing output file.")] = False,
) -> dict[str, Any]:
    """Convert all chord symbols of a score; notes are not changed (to transpose the music use transpose_score). The source is never modified.

    Roots and bass notes are spelled for the resulting key. Nashville numbers appear above, roman numerals below the staff (MuseScore's analysis style).
    Errors: invalid_arguments (also: no chord symbols), file_not_found, unsupported_format, file_exists, musescore_failed.
    """
    return _guard(chords.convert_chord_symbols, path, output, mode, semitones, capo, key, overwrite)


@mcp.tool()
def simplify_score(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score; never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute output file path; the extension selects the format (mscz, pdf, musicxml, ...).")],
    min_duration: Annotated[Literal["none", "16th", "eighth", "quarter", "half"], Field(description="Rhythm grid: per cell the first note stays and lasts until the next one; shorter notes and tuplets go. 'none' keeps the rhythm.")] = "eighth",
    remove_ornaments: Annotated[bool, Field(strict=True, description="Remove trills, mordents, turns, tremolo, arpeggio signs, glissandi and grace notes.")] = True,
    chords: Annotated[Literal["keep", "top"], Field(description="'top' keeps only the highest note of every chord.")] = "keep",
    fit_range: Annotated[bool, Field(strict=True, description="Move notes outside the amateur range of each instrument by octaves into it.")] = True,
    remove_articulations: Annotated[bool, Field(strict=True, description="Also remove staccato, accents, tenuto and similar marks.")] = False,
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
) -> dict[str, Any]:
    """Write an easier version of a score (for learners or a quick read-through). The source is never modified.

    Reports what changed (ornaments, grace notes, dropped notes, lost lyric syllables, chord notes, octave moves). Lyrics of dropped notes are lost.
    Errors: invalid_arguments, file_not_found, unsupported_format, file_exists, musescore_failed, timeout.
    """
    return _guard(simplify.simplify_score, path, output, min_duration, remove_ornaments, chords, fit_range, remove_articulations, overwrite)


@mcp.tool()
def add_lyrics(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute .mscz/.mscx path of the new score.")],
    text: Annotated[str, Field(min_length=1, max_length=20000, description="Lyric text. Spaces separate words; '-' splits syllables yourself, '_' holds the previous syllable over one more note, '*' skips a note, '~' joins two words on one note. Words without '-' are split automatically.")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
    verse: Annotated[int, Field(ge=1, le=20, description="Verse (lyric line) number.")] = 1,
    measure_from: Annotated[int, Field(ge=1, le=100000, description="First measure that receives text.")] = 1,
    language: Annotated[Literal["de", "en"], Field(description="Language for automatic syllable splitting.")] = "de",
    hyphenator: Annotated[Literal["builtin", "pyphen", "none"], Field(description="builtin = approximate rules for German/English; pyphen = dictionaries of the optional pyphen package (if installed); none = only your own '-'.")] = "builtin",
    replace: Annotated[bool, Field(strict=True, description="Remove existing text of this verse on the notes that are reached.")] = True,
    overwrite: Annotated[bool, Field(strict=True, description="Replace an existing output file.")] = False,
) -> dict[str, Any]:
    """Lay a lyric text under the notes of a staff, one syllable per note, with automatic syllable splitting. The source is never modified.

    Tied continuations and grace notes get no syllable. The result lists the automatically split words (check them), unused syllables and notes left without text.
    Errors: invalid_arguments, file_not_found, unsupported_format, file_exists, musescore_failed.
    """
    return _guard(lyrics.add_lyrics, path, output, text, staff, voice, verse, measure_from, language, hyphenator, replace, overwrite)


@mcp.tool()
def export_lyrics(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
    output: Annotated[str | None, Field(description="Optional absolute .txt path; the text is written there (UTF-8).")] = None,
    staff: Annotated[int | None, Field(ge=1, le=64, description="Only this staff (1-based); default all staves with lyrics.")] = None,
    verses: Annotated[list[int] | None, Field(max_length=20, description="Only these verses (1-based); default all.")] = None,
    line_breaks: Annotated[Literal["none", "measure", "punctuation"], Field(description="New line per measure, after , . ; : ! ?, or none.")] = "measure",
    title: Annotated[bool, Field(strict=True, description="Put the work title above the text of the document.")] = True,
    overwrite: Annotated[bool, Field(strict=True, description="Replace an existing output file.")] = False,
) -> dict[str, Any]:
    """Read the lyrics of a score as plain text per staff and verse (syllables of a word joined). 'document' is a ready-to-print text with the verses numbered. Read-only unless output is given (then only that .txt is written).

    Errors: invalid_arguments (also: no lyrics), file_not_found, unsupported_format, file_exists.
    """
    return _guard(lyrics.export_lyrics, path, output, staff, verses, line_breaks, title, overwrite)


@mcp.tool()
def list_chords(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the score (.mscz or .mscx); never modified.")],
    staff: Annotated[int | None, Field(ge=1, le=64, description="Only the chord symbols of this staff (1-based).")] = None,
    timeline: Annotated[bool, Field(strict=True, description="Also list the chords of every measure (chord@beat for changes inside a measure).")] = True,
) -> dict[str, Any]:
    """List the chord symbols of a score: each distinct chord with its count and, as a table, the chords of every measure. Reads the symbols that exist in the score (analyze_harmony recognises chords from the notes). Read-only.

    Errors: invalid_arguments (also: no chord symbols), file_not_found, unsupported_format.
    """
    return _guard(chords.list_chords, path, staff, timeline)


@mcp.tool()
def add_text_frame(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new .mscz or .mscx file.")],
    text: Annotated[str | None, Field(max_length=4000, description="Text of the frame; line breaks with newline characters.")] = None,
    position: Annotated[Literal["start", "end", "before_measure"], Field(description="Where the frame goes: start of the score, end of the score (closing notes) or before a measure.")] = "end",
    before_measure: Annotated[int | None, Field(ge=1, le=100000, description="Measure for position 'before_measure'.")] = None,
    structure: Annotated[bool, Field(strict=True, description="Add one line per rehearsal mark, e.g. 'A: measure 1-8' (a song-structure page).")] = False,
    height: Annotated[float, Field(ge=1, le=100, description="Frame height in staff spaces.")] = 10,
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Write a copy of a score with a text frame (closing notes, a note page, or a list of the sections from the rehearsal marks) at the start, at the end or before a measure, by editing the score file (the plugin API cannot fill frames)."""
    return _guard(filemeta.add_text_frame, path, output, text, position, before_measure, structure, height, overwrite)


@mcp.tool()
def number_bars_as_played(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new .mscz or .mscx file.")],
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Write a copy whose measure numbers follow the playing order: after each repeated section the number jumps by the measures played extra (an 8-bar section played twice adds 8). Voltas and D.C./D.S. are not followed. Useful after collapsing a repeated passage into repeat signs."""
    return _guard(filemeta.number_bars_as_played, path, output, overwrite)


class MeasureRepeatGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    first_measure: int = Field(ge=2, le=100000, description="First bar of the group; the sign repeats the bars right before it.")
    size: Literal[1, 2, 4] = Field(description="Number of bars repeated: 1, 2 or 4.")


@mcp.tool()
def add_measure_repeats(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new .mscz or .mscx file.")],
    groups: Annotated[list[MeasureRepeatGroup] | None, Field(min_length=1, max_length=64, description="Groups to replace; or use auto.")] = None,
    staves: Annotated[list[int] | None, Field(min_length=1, max_length=64, description="1-based staves to change (and compare with auto); default all.")] = None,
    force: Annotated[bool, Field(strict=True, description="Replace bars even if they differ from the bars before them.")] = False,
    overwrite: Annotated[bool, Field(strict=True)] = False,
    auto: Annotated[bool, Field(strict=True, description="Find the groups automatically: every bar (or 2 or 4 bars) equal to the bars before it on all chosen staves.")] = False,
    sizes: Annotated[list[Literal[1, 2, 4]] | None, Field(min_length=1, max_length=3, description="With auto: which group sizes to use (default 1, 2, 4).")] = None,
) -> dict[str, Any]:
    """Write a copy of a score where groups of 1, 2 or 4 bars are replaced by measure-repeat signs (the '%' simile signs), by editing the score file (the plugin API cannot). Checks that each group equals the bars before it unless force=true. Voices 2-4 of the group and content such as lyrics are dropped; the result lists what was dropped."""
    return _guard(measure_repeat.add_measure_repeats, path, output, [g.model_dump() for g in groups] if groups else None, staves, force, overwrite, auto, list(sizes) if sizes else None)


@mcp.tool()
def list_backups() -> dict[str, Any]:
    """List the MusicXML backups written by live_remove_instrument(backup=true) in the temp folder, newest first."""
    return _guard(filemeta.list_backups)


@mcp.tool()
def restore_backup(
    backup: Annotated[str, Field(min_length=1, description="Absolute path of a backup (.mxl/.musicxml), see list_backups.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new score file; the extension selects the format (mscz, musicxml, pdf, ...).")],
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Turn a backup into a new score file (it never replaces the open score; open the result in MuseScore). The backup is not modified."""
    return _guard(filemeta.restore_backup, backup, output, overwrite)


@mcp.tool()
def add_ghost_notes(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx, saved by MuseScore 4.7); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new .mscz or .mscx file.")],
    items: Annotated[list[GhostNoteItem], Field(min_length=1, max_length=128)],
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Write a copy of a score with parentheses around notes (ghost notes) by editing the score file (the plugin API cannot). Needs the MuseScore 4.7 file format."""
    return _guard(scoreedit.add_ghost_notes, path, output, [i.model_dump() for i in items], overwrite)


@mcp.tool()
def delete_measures(
    path: Annotated[str, Field(min_length=1, description="Absolute path of the source score (.mscz or .mscx); never modified.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the new .mscz or .mscx file.")],
    measure_from: Annotated[int, Field(ge=2, le=100000, description="First measure to delete (measure 1 cannot be deleted).")],
    measure_to: Annotated[int, Field(ge=2, le=100000)],
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Write a copy of a score without the given measures (all staves) by editing the score file (the plugin API cannot). Refused when a clef, time or key change lies in the range or when a slur, tie, hairpin or volta crosses its border."""
    return _guard(scoreedit.delete_measures, path, output, measure_from, measure_to, overwrite)


@mcp.tool()
def list_templates() -> dict[str, Any]:
    """List score templates: those shipped with MuseScore (Treble Clef, SATB, Jazz Combo, String Quartet, ...), the user's Documents\MuseScore4\Templates folder and folders in MUSESCORE_MCP_TEMPLATES. Read-only."""
    return _guard(templates.list_templates)


@mcp.tool()
def create_score_from_template(
    template: Annotated[str, Field(min_length=1, description="Template name from list_templates (e.g. 'Jazz_Combo', 'SATB', 'String_Quartet') or an absolute .mscz/.mscx path.")],
    output: Annotated[str, Field(min_length=1, description="Absolute output file path; the extension selects the format (mscz, musicxml, pdf, ...).")],
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
) -> dict[str, Any]:
    """Create a new, empty score with the instruments and layout of a template. The template is never changed. Afterwards open it in MuseScore and fill it with the live_* tools (title/composer: live_set_metadata).

    Errors: template_not_found, template_ambiguous (lists candidates), file_exists, invalid_arguments, unsupported_format, musescore_failed, timeout.
    """
    return _guard(templates.create_from_template, template, output, overwrite)


@mcp.tool()
def create_drum_chart(
    pattern: Annotated[dict[str, str], Field(description="Drum name -> one string per bar on a 16th grid ('x' = hit, '.' = rest); 16 characters for 4/4. Names: kick, snare, side_stick, clap, hihat, hihat_open, pedal_hihat, crash, ride, ride_bell, tom_high, tom_mid, tom_low, floor_tom, cowbell. Hands share voice 1 (stems up), kick and pedal hi-hat voice 2 (stems down).")],
    output: Annotated[str, Field(min_length=1, description="Absolute output file path; the extension selects the format (mscz, musicxml, pdf, ...).")],
    bars: Annotated[int, Field(ge=1, le=64, description="The pattern is repeated for this many bars.")] = 1,
    beats: Annotated[int, Field(ge=1, le=8, description="Quarter notes per bar (pattern strings need 4 characters per beat).")] = 4,
    tempo_bpm: Annotated[int | None, Field(ge=20, le=400)] = None,
    title: Annotated[str | None, Field(max_length=200)] = None,
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
) -> dict[str, Any]:
    """Create a drum-set chart (groove) from a step pattern, e.g. rock beat: {"hihat": "x.x.x.x.x.x.x.x.", "snare": "....x.......x...", "kick": "x.......x........"}.

    Errors: invalid_arguments (unknown drum, wrong pattern length), file_exists, unsupported_format, musescore_failed, timeout.
    """
    return _guard(drums.create_drum_chart, {"pattern": pattern, "bars": bars, "beats": beats, "tempo_bpm": tempo_bpm, "title": title}, output, overwrite)


class ExportItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, description="Absolute path of the source score.")
    output: str = Field(min_length=1, description="Absolute output path; the extension selects the format.")


Duration = Literal["whole", "half", "quarter", "eighth", "16th", "32nd"]


class NoteEvent(BaseModel):
    """One event of a measure: a note, a chord (several pitches) or a rest."""
    model_config = ConfigDict(extra="forbid")
    duration: Duration
    dots: int = Field(default=0, ge=0, le=2, description="Number of augmentation dots.")
    pitch: str | None = Field(default=None, description="Pitch such as C4, F#5, Bb3 (scientific octave, C4 = middle C).")
    pitches: list[str] | None = Field(default=None, max_length=8, description="Several pitches sounding together (chord); use instead of pitch.")
    rest: bool = Field(default=False, description="True for a rest (no pitch).")
    lyric: str | None = Field(default=None, max_length=64, description="Syllable sung on this note.")
    chord: str | None = Field(default=None, max_length=12, description="Chord symbol above this event: root plus m, 7, maj7, m7, dim, aug, sus4 or sus2 (e.g. C, F#m, Bb7).")


class PartSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(default="Piano", max_length=64, description="Part name shown in the score.")
    clef: Literal["treble", "bass", "alto", "tenor"] = "treble"
    measures: list[list[NoteEvent]] = Field(min_length=1, max_length=500, description="Measures; each is a list of events whose lengths must add up to the time signature.")


class ScoreChange(BaseModel):
    """A change that takes effect at the start of a measure (applies to all parts)."""
    model_config = ConfigDict(extra="forbid")
    measure: int = Field(ge=2, le=500, description="First measure with the new setting (measure 1 uses the score-level values).")
    tempo_bpm: int | None = Field(default=None, ge=20, le=400)
    beats: int | None = Field(default=None, ge=1, le=32, description="New time signature numerator (give with beat_type).")
    beat_type: Literal[1, 2, 4, 8, 16] | None = None
    key_fifths: int | None = Field(default=None, ge=-7, le=7)


class ScoreSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, max_length=200)
    composer: str | None = Field(default=None, max_length=200)
    lyricist: str | None = Field(default=None, max_length=200)
    key_fifths: int = Field(default=0, ge=-7, le=7, description="Key signature: -7 (7 flats) .. 7 (7 sharps), 0 = C major / A minor.")
    beats: int = Field(default=4, ge=1, le=32, description="Time signature numerator.")
    beat_type: Literal[1, 2, 4, 8, 16] = Field(default=4, description="Time signature denominator.")
    tempo_bpm: int | None = Field(default=None, ge=20, le=400, description="Quarter notes per minute (shown above the first measure).")
    changes: list[ScoreChange] | None = Field(default=None, max_length=64, description="Tempo, time-signature and key changes at later measures; later measures must add up to the then-current time signature.")
    parts: list[PartSpec] = Field(min_length=1, max_length=16)


@mcp.tool()
def transpose_score(
    path: AbsPath,
    output: Annotated[str, Field(min_length=1, description="Absolute output file path for the transposed score; the extension selects the format (mscz, musicxml, pdf, ...).")],
    mode: Annotated[Literal["key", "interval", "diatonic"], Field(description="'key': transpose to target_key; 'interval': by a named interval; 'diatonic': by scale steps.")],
    direction: Annotated[Literal["up", "down", "closest"], Field(description="'closest' is only valid for mode 'key'; modes 'interval' and 'diatonic' need up or down.")] = "closest",
    target_key: Annotated[int | None, Field(ge=-7, le=7, description="Mode 'key': target key signature, -7 (flats) .. 7 (sharps); e.g. 2 = D major.")] = None,
    interval: Annotated[Literal["P1", "A1", "d2", "m2", "M2", "A2", "d3", "m3", "M3", "A3", "d4", "P4", "A4", "d5", "P5", "A5", "d6", "m6", "M6", "A6", "d7", "m7", "M7", "A7", "d8", "P8"] | None, Field(description="Mode 'interval': P perfect, M major, m minor, A augmented, d diminished + number, e.g. M2, m3, P5, P8.")] = None,
    steps: Annotated[int | None, Field(ge=1, le=8, description="Mode 'diatonic': scale steps (1 = a second, 2 = a third, ...).")] = None,
    transpose_key_signatures: Annotated[bool, Field(strict=True)] = True,
    transpose_chord_names: Annotated[bool, Field(strict=True)] = True,
    use_double_sharps_flats: Annotated[bool, Field(strict=True, description="Allow double sharps/flats instead of re-spelling.")] = False,
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
) -> dict[str, Any]:
    """Transpose a whole score by key, interval or scale steps and write the result to a new file. The source is never modified.

    Not undoable (file output). Errors: invalid_arguments, file_not_found, unsupported_format, file_exists, musescore_failed, timeout.
    """
    return _guard(editing.transpose_score, path, output, mode, direction, target_key, interval, steps,
                  transpose_key_signatures, transpose_chord_names, use_double_sharps_flats, overwrite)


@mcp.tool()
def transpose_for_instrument(
    path: AbsPath,
    output: Annotated[str, Field(min_length=1, description="Absolute output file path; the extension selects the format (mscz, musicxml, pdf, ...).")],
    instrument: Annotated[Literal["clarinet_bb", "clarinet_a", "clarinet_eb", "bass_clarinet_bb", "trumpet_bb", "cornet_bb", "flugelhorn_bb", "horn_f", "english_horn_f", "alto_flute_g", "soprano_sax_bb", "alto_sax_eb", "tenor_sax_bb", "baritone_sax_eb", "piccolo", "double_bass", "guitar", "contrabassoon"], Field(description="Transposing instrument.")],
    direction: Annotated[Literal["to_written", "to_concert"], Field(description="to_written: concert pitch -> notation of that instrument; to_concert: the reverse.")] = "to_written",
    overwrite: Annotated[bool, Field(strict=True)] = False,
) -> dict[str, Any]:
    """Transpose a whole score between concert pitch and the written pitch of a transposing instrument (clarinet in Bb: written a major second higher; horn in F: a fifth; alto sax: a sixth; ...). Key signatures and chord names move with it. The source is never modified."""
    return _guard(editing.transpose_for_instrument, path, output, instrument, direction, overwrite)


@mcp.tool()
def extract_parts(
    path: AbsPath,
    output_dir: Annotated[str, Field(min_length=1, description="Absolute path of an existing directory; files are named '<score> - <part>.<format>'.")],
    format: Annotated[Literal["mscz", "pdf", "musicxml", "mxl", "mid", "png", "svg", "mp3"], Field(description="Output format of each part file.")] = "mscz",
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
) -> dict[str, Any]:
    """Write every part (instrument) of a score as its own file. The source is never modified.

    Errors: invalid_arguments, file_not_found, unsupported_format, file_exists (checked before anything is written), musescore_failed, timeout.
    """
    return _guard(editing.extract_parts, path, output_dir, format, overwrite)


@mcp.tool()
def export_rehearsal_tracks(
    path: AbsPath,
    output_dir: Annotated[str, Field(min_length=1, description="Absolute path of an existing directory; files are named '<score> - <part> - <mix>.<format>'.")],
    mixes: Annotated[list[Literal["emphasize", "omit", "solo"]] | None, Field(max_length=3, description="Mixes per part: 'emphasize' (part at focus_db, others at others_db), 'omit' (part silent, 'minus one'), 'solo' (part alone). Default ['emphasize'].")] = None,
    parts: Annotated[list[int] | None, Field(max_length=32, description="Part numbers (1-based, score order) that get their own tracks; default all parts. The other parts still sound in the mix.")] = None,
    format: Annotated[Literal["mp3", "wav", "flac", "ogg"], Field(description="Audio format.")] = "mp3",
    focus_db: Annotated[float, Field(ge=-60, le=12, description="Volume of the practised part in the 'emphasize' mix (dB).")] = 0.0,
    others_db: Annotated[float, Field(ge=-60, le=12, description="Volume of all other parts in the 'emphasize' mix (dB).")] = -12.0,
    pan: Annotated[bool, Field(strict=True, description="In the 'emphasize' mix put the practised part fully left and the others fully right.")] = False,
    include_full_mix: Annotated[bool, Field(strict=True, description="Also write '<score> - full mix' with all parts at 0 dB.")] = False,
    bitrate: Annotated[int | None, Field(ge=32, le=320, description="MP3 bitrate in kbps (mp3 only).")] = None,
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
) -> dict[str, Any]:
    """Write rehearsal mixes (practice tracks) for choirs and ensembles: per part an audio file with that part louder, missing or alone. The source is never modified.

    Works through the mixer settings of a temporary copy (volume and balance per part) and MuseScore's audio export; the sound is the score's own sound profile.
    Takes about as long as one audio export per file (parts x mixes, plus the full mix). Errors: invalid_arguments, file_not_found, unsupported_format,
    file_exists (checked before anything is written), musescore_failed, timeout.
    """
    return _guard(rehearsal.export_rehearsal_tracks, path, output_dir, mixes, parts, format, focus_db, others_db, pan, include_full_mix, bitrate, overwrite)


class SongbookItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, description="Absolute path of a score (.mscz, .mscx, .musicxml, .mxl, .mid, ...).")
    title: str | None = Field(default=None, max_length=200, description="Title in the table of contents; default the score title or file name.")


@mcp.tool()
def create_songbook(
    items: Annotated[list[SongbookItem], Field(min_length=1, max_length=100, description="Scores in book order.")],
    output: Annotated[str, Field(min_length=1, description="Absolute path of the PDF to write.")],
    title: Annotated[str | None, Field(max_length=200, description="Book title (heading of the table of contents and PDF title).")] = None,
    table_of_contents: Annotated[bool, Field(strict=True, description="Start with a table of contents (clickable entries).")] = True,
    page_numbers: Annotated[bool, Field(strict=True, description="Continuous page numbers at the bottom of every music page (MuseScore's own page numbers are switched off in the copies).")] = True,
    overwrite: Annotated[bool, Field(strict=True, description="Replace an existing output file.")] = False,
) -> dict[str, Any]:
    """Join several scores into one songbook/setlist PDF: optional table of contents, continuous page numbers and a bookmark per score. Sources are never modified.

    Takes one PDF export per score. Errors: invalid_arguments, file_not_found, unsupported_format, file_exists, musescore_failed, timeout.
    """
    return _guard(songbook.create_songbook, [item.model_dump() for item in items], output, title, table_of_contents, page_numbers, overwrite)


@mcp.tool()
def batch_export(
    items: Annotated[list[ExportItem], Field(min_length=1, max_length=100, description="Scores to convert (path + output); outputs must be unique.")],
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
    continue_on_error: Annotated[bool, Field(strict=True, description="Keep going after a failed item (default: stop at the first failure).")] = False,
) -> dict[str, Any]:
    """Convert several scores one after another (also imports: a .musicxml/.mid/.gp source with a .mscz output creates a MuseScore file).

    Per-item results; items already written stay in place (no rollback of file output). Errors per item as in export_score.
    """
    return _guard(editing.batch_export, [item.model_dump() for item in items], overwrite, continue_on_error)


@mcp.tool()
def create_score(
    spec: Annotated[ScoreSpec, Field(description="Structured score: title/composer, key, time signature, tempo and parts with measures of events.")],
    output: Annotated[str, Field(min_length=1, description="Absolute output file path; the extension selects the format (mscz, musicxml, pdf, ...).")],
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
) -> dict[str, Any]:
    """Create a new score from a structured specification (no free-form code). Every measure must add up to the time signature.

    Example event: {"pitch": "C4", "duration": "quarter", "lyric": "La", "chord": "C"}; rest: {"rest": true, "duration": "half"}; chord: {"pitches": ["C4","E4","G4"], "duration": "whole"}.
    Errors: invalid_arguments (names the offending part/measure/event), measure_length_mismatch, file_exists, unsupported_format, musescore_failed, timeout.
    """
    return _guard(generate.create_score, spec.model_dump(exclude_none=True), output, overwrite)


@mcp.tool()
def create_exercise_sheet(
    output: Annotated[str, Field(min_length=1, description="Absolute path of the worksheet; the extension selects the format (pdf, mscz, png, ...).")],
    kind: Annotated[Literal["note_names", "intervals", "triads", "inversions", "key_signatures", "scales", "scales_down", "modes", "rhythm", "triplets", "transposition"], Field(description="Topic of the worksheet. inversions: triads in root position/first/second inversion; scales: one octave up (major, natural/harmonic/melodic minor); scales_down: descending; modes: dorian, phrygian, lydian, mixolydian, locrian; rhythm: one 4/4 measure, the answer is the counting (1 + 2 (3) 4, rests in parentheses); triplets: rhythm with eighth-note triplets (1 trip let); transposition: a four-note motif and an interval instruction, the answer is the transposed motif (ignores task).")],
    task: Annotated[Literal["identify", "construct"], Field(description="identify: music given, name it; construct: name given (above the measure), write the music.")] = "identify",
    count: Annotated[int, Field(ge=1, le=48, description="Number of tasks (one measure each).")] = 12,
    difficulty: Annotated[Literal["easy", "medium", "hard"], Field(description="easy: natural notes near the staff; medium: accidentals; hard: ledger lines, augmented/diminished, up to 7 accidentals.")] = "easy",
    clef: Annotated[Literal["treble", "bass"], Field()] = "treble",
    language: Annotated[Literal["de", "en"], Field(description="Language of names (de: H, Fis, gr3, c-Moll; en: B, F#, M3, C minor) and titles.")] = "de",
    harmonic: Annotated[bool, Field(strict=True, description="Intervals as a chord (true) or one after the other (false).")] = True,
    title: Annotated[str | None, Field(max_length=200)] = None,
    seed: Annotated[int | None, Field(ge=0, le=2**31, description="Random seed; the same seed gives the same sheet. Returned when omitted.")] = None,
    solution_output: Annotated[str | None, Field(description="Path of the solution sheet; default <name>-loesung / <name>-solution next to the worksheet.")] = None,
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
) -> dict[str, Any]:
    """Generate a music theory worksheet and its solution sheet (note names, intervals, triads and inversions, key signatures, scales up/down, modes, rhythm, triplets, transposition).

    Each task is one numbered measure; answers appear as text under the notes on the solution sheet and as a blank on the worksheet.
    Errors: invalid_arguments, file_exists, musescore_failed, timeout.
    """
    return _guard(exercises.create_exercise_sheet, output, kind, task, count, difficulty, clef, language, harmonic, title, seed, solution_output, overwrite)


@mcp.tool()
def create_score_from_abc(
    abc_text: Annotated[str, Field(min_length=1, max_length=200000, description="ABC notation (ABC 2.1), e.g. 'X:1\\nT:Title\\nM:4/4\\nL:1/8\\nK:G\\nGABc d2B2|...'. Several voices (V:) become parts; w: lines are lyrics.")],
    output: Annotated[str, Field(min_length=1, description="Absolute output file path; the extension selects the format (mscz, musicxml, pdf, png, mid, mp3, ...).")],
    tune: Annotated[int | None, Field(ge=0, description="X: number of the tune to convert when the text holds several; default the first.")] = None,
    overwrite: Annotated[bool, Field(strict=True, description="Replace existing output files.")] = False,
) -> dict[str, Any]:
    """Create a score from ABC notation (own converter to MusicXML, then MuseScore). Usually the shortest way to write a melody, lead sheet or folk tune.

    Supported: header fields (T C M L Q K V P), inline fields, accidentals (held within the bar), octave marks, lengths, broken rhythm, rests, Z multi-measure rests, chords,
    ties, slurs, tuplets, grace notes, chord symbols, text annotations, decorations (articulations, ornaments, fermata, dynamics, hairpins, segno/coda),
    barlines, repeats and endings, pickup bar, clefs, key modes, lyrics. Unknown symbols are skipped and listed in 'warnings'; measures whose length does not match
    the time signature are listed in 'irregular_measures'. Errors: invalid_arguments (no K: field, unsupported key/meter, no notes), file_exists, unsupported_format, musescore_failed, timeout.
    """
    return _guard(abc.create_score_from_abc, abc_text, output, tune, overwrite)


class LiveEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    duration: Duration
    dots: int = Field(default=0, ge=0, le=2)
    pitches: list[str] | None = Field(default=None, max_length=8, description="Pitches such as C4, F#5, Bb3; several make a chord.")
    rest: bool = Field(default=False, description="True for a rest.")


@mcp.tool()
def install_live_plugin(
    install: Annotated[bool, Field(strict=True, description="Copy the plugin into Documents/MuseScore4/Plugins/musescore_mcp_live/ (creates or replaces the file). False only reports the state.")] = False,
) -> dict[str, Any]:
    """Check (default) or install/update the 'MuseScore MCP Live' plugin file shipped with this server. Writes only the plugin file in the MuseScore plugin folder; enabling it in the plugin manager and starting it stays manual in MuseScore."""
    return _guard(plugin_install.install_plugin, install)


@mcp.tool()
def live_status() -> dict[str, Any]:
    """Live backend status: is the 'MuseScore MCP Live' plugin running in MuseScore and connected? Starts the local bridge (127.0.0.1) on first use. Read-only.

    The plugin (file plugin/musescore_mcp_live.qml) must be copied to Documents/MuseScore4/Plugins/<name>/, activated once in MuseScore (Plug-ins page)
    and started once per MuseScore session from the menu Plug-ins; MuseScore has no autostart for plugins.
    """
    def run():
        live.BRIDGE.start()
        return live.BRIDGE.status()
    return _guard(run)


@mcp.tool()
def live_info() -> dict[str, Any]:
    """Name, measure count and staff count of the score currently open in MuseScore. Errors: plugin_not_connected, timeout, live_command_failed."""
    return _guard(live.BRIDGE.call, "info")


@mcp.tool()
def live_read(
    measure_from: Annotated[int, Field(ge=1, le=100000)] = 1,
    measure_to: Annotated[int | None, Field(ge=1, le=100000, description="Default: last measure.")] = None,
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
) -> dict[str, Any]:
    """Read chords and rests of one staff/voice in the open score: measure, beat (quarter notes from the measure start), MIDI pitches and names, length in quarters. Read-only."""
    return _guard(live.read_measures, measure_from, measure_to, staff, voice)


@mcp.tool()
def live_write_measure(
    measure: Annotated[int, Field(ge=1, le=100000, description="1-based measure number; its content in this staff/voice is replaced from the start.")],
    events: Annotated[list[LiveEvent], Field(min_length=1, max_length=64, description="Notes, chords and rests in order; must not exceed the measure length.")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
    notation_rules: Annotated[bool, Field(description="Apply the notation rules to the measure after writing (beams break at every beat; with two voices on the staff: stems up for voice 1, down for voice 2). Same undo step.")] = True,
) -> dict[str, Any]:
    """Write notes/chords/rests into one measure of the open score (visible at once in MuseScore). One undo step: use live_undo or Ctrl+Z.

    Notation rules (notation_rules=true, default): beams are broken at every metric beat, so an eighth rest followed by three eighths shows the first note with a flag and the next two beamed (MuseScore's own grouping would beam all three); with a second voice on the staff the stems of voice 1 point up and those of voice 2 down. Chords are not split into voices: write each voice with its own voice number.

    Not saved automatically; save in MuseScore. Errors: invalid_arguments, plugin_not_connected, live_command_failed (e.g. too long for the measure), timeout.
    """
    return _guard(live.write_measure, measure, [event.model_dump() for event in events], staff, voice, notation_rules)


@mcp.tool()
def live_undo() -> dict[str, Any]:
    """Undo the last change in the open MuseScore score (also changes made by hand). Errors: plugin_not_connected, timeout."""
    return _guard(live.BRIDGE.call, "undo")


class ChordSymbol(BaseModel):
    model_config = ConfigDict(extra="forbid")
    beat: float = Field(ge=0, lt=64, description="Quarter notes from the measure start; must hit a note or rest (0 = first beat).")
    text: str = Field(min_length=1, max_length=24, description="Chord symbol text, e.g. C, F#m7, Bb/D, Gsus4.")


@mcp.tool()
def live_set_lyrics(
    measure: Annotated[int, Field(ge=1, le=100000)],
    syllables: Annotated[list[str], Field(min_length=1, max_length=64, description="One syllable per chord/note from the measure start; '' skips a note; use 'word-' style hyphens as in MuseScore.")],
    verse: Annotated[int, Field(ge=1, le=8)] = 1,
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
) -> dict[str, Any]:
    """Add lyrics to the notes of one measure in the open score (live). One undo step. Rests are skipped. Errors: plugin_not_connected, live_command_failed, timeout."""
    return _guard(live.set_lyrics, measure, syllables, verse, staff, voice)


@mcp.tool()
def live_set_chord_symbols(
    measure: Annotated[int, Field(ge=1, le=100000)],
    symbols: Annotated[list[ChordSymbol], Field(min_length=1, max_length=32)],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
) -> dict[str, Any]:
    """Add chord symbols (harmony text) above a measure of the open score (live). One undo step; fails if a beat has no note or rest."""
    return _guard(live.set_chord_symbols, measure, [s.model_dump() for s in symbols], staff)


@mcp.tool()
def live_apply_harmony(
    measure_from: Annotated[int, Field(ge=1, le=100000)] = 1,
    measure_to: Annotated[int | None, Field(ge=1, le=100000, description="Default: last measure.")] = None,
    staff: Annotated[int, Field(ge=1, le=64, description="Staff that receives the chord symbols (usually the melody).")] = 1,
    step: Annotated[float, Field(ge=0.5, le=8, description="Analysis grid in quarter notes (1 = every beat, 4 = every whole note in 4/4).")] = 1.0,
    source_staves: Annotated[list[int] | None, Field(max_length=64, description="Staves whose notes are analysed; default every staff except drum parts.")] = None,
    key_fifths: Annotated[int | None, Field(ge=-7, le=7, description="Spell chord roots for this key (sharps for > 0, flats for < 0).")] = None,
    dry_run: Annotated[bool, Field(strict=True, description="Only report the chords, write nothing.")] = False,
) -> dict[str, Any]:
    """Recognise chords from the notes of the open score and write them as chord symbols (live). One undo step per measure.

    Template match on the sounding pitch classes (triads, sevenths, sus, power chords, slash chords); repeated chords are written once.
    A symbol needs a note or rest starting on the staff at that beat; other positions and beats that already have a chord symbol are listed in 'skipped'.
    """
    return _guard(live.apply_harmony, measure_from, measure_to, staff, step, source_staves, key_fifths, dry_run)


@mcp.tool()
def live_set_key_signature(
    measure: Annotated[int, Field(ge=1, le=100000, description="The key signature starts at this measure.")],
    fifths: Annotated[int, Field(ge=-7, le=7, description="-7 (7 flats) .. 0 (C major / A minor) .. 7 (7 sharps).")],
) -> dict[str, Any]:
    """Insert a key signature at a measure of the open score (live); notes are not transposed. One undo step."""
    return _guard(live.set_key_signature, measure, fifths)


class LiveHairpin(BaseModel):
    kind: Literal["crescendo", "diminuendo"]
    measure: Annotated[int, Field(ge=1, le=100000)]
    beat: Annotated[float, Field(ge=0, le=64, description="0-based beat in quarter notes.")] = 0
    to_measure: Annotated[int | None, Field(ge=1, le=100000, description="Default: same measure.")] = None
    to_beat: Annotated[float, Field(ge=0, le=64)]
    staff: Annotated[int, Field(ge=1, le=64)] = 1
    voice: Annotated[int, Field(ge=1, le=4)] = 1


class LiveVolta(BaseModel):
    measure: Annotated[int, Field(ge=1, le=100000)]
    to_measure: Annotated[int | None, Field(ge=1, le=100000, description="Last measure of the ending (default: same measure).")] = None
    endings: Annotated[list[int], Field(min_length=1, max_length=4, description="Ending numbers, e.g. [1] or [2].")] = [1]
    text: Annotated[str | None, Field(max_length=20, description="Label (default: '1.' / '2.').")] = None


class LiveBarline(BaseModel):
    measure: Annotated[int, Field(ge=1, le=100000)]
    style: Literal["normal", "double", "dashed", "final", "dotted", "reverse_final", "heavy", "double_heavy"]


class LiveGhostNote(BaseModel):
    measure: Annotated[int, Field(ge=1, le=100000)]
    beat: Annotated[float, Field(ge=0, le=64)] = 0
    note: Annotated[int, Field(ge=1, le=32, description="Note of the chord, 1 = lowest in file order.")] = 1
    ghost: bool = True
    staff: Annotated[int, Field(ge=1, le=64)] = 1
    voice: Annotated[int, Field(ge=1, le=4)] = 1


class Marking(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["tempo", "dynamic", "staff_text", "rehearsal_mark", "system_text"]
    beat: float = Field(ge=0, lt=64, description="Quarter notes from the measure start; must hit a note or rest.")
    text: str | None = Field(default=None, max_length=80, description="Text (dynamic e.g. mf, rehearsal mark e.g. A, staff text e.g. pizz.); optional label for tempo.")
    bpm: float | None = Field(default=None, ge=20, le=400, description="Only for kind=tempo: quarter notes per minute.")


@mcp.tool()
def live_append_measures(count: Annotated[int, Field(ge=1, le=256)] = 1) -> dict[str, Any]:
    """Append empty measures at the end of the open score (live). One undo step."""
    return _guard(live.append_measures, count)


@mcp.tool()
def live_insert_measures(
    measure: Annotated[int, Field(ge=1, le=100000, description="New empty measures are inserted BEFORE this measure; a number beyond the last measure appends.")],
    count: Annotated[int, Field(ge=1, le=64)] = 1,
) -> dict[str, Any]:
    """Insert empty measures before a measure of the open score (live). Not possible directly before the last measure (use live_append_measures); one undo step per measure."""
    return _guard(live.insert_measures, measure, count)


class TupletEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pitches: list[str] | None = Field(default=None, max_length=8, description="Pitches such as C4, F#5; several make a chord.")
    rest: bool = Field(default=False, description="True for a rest.")


@mcp.tool()
def live_write_tuplet(
    measure: Annotated[int, Field(ge=1, le=100000)],
    beat: Annotated[float, Field(ge=0, lt=64, description="Quarter notes from the measure start; must hit a note or rest. Existing content there is replaced.")],
    actual: Annotated[int, Field(ge=2, le=16, description="Number of notes in the group, e.g. 3 for a triplet.")],
    normal: Annotated[int, Field(ge=1, le=16, description="Normal notes the group replaces, e.g. 2 for a triplet (3:2).")],
    base: Annotated[Literal["half", "quarter", "eighth", "16th", "32nd"], Field(description="Written note value inside the group, e.g. eighth.")],
    events: Annotated[list[TupletEvent], Field(min_length=2, max_length=16, description="Exactly `actual` notes/chords/rests.")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
) -> dict[str, Any]:
    """Write a tuplet (triplet, quintuplet, ...) at a beat of the open score (live). Example: actual=3, normal=2, base=eighth = an eighth-note triplet filling one quarter. One undo step."""
    return _guard(live.write_tuplet, measure, beat, actual, normal, base, [e.model_dump() for e in events], staff, voice)


class ArticulationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["staccato", "accent", "tenuto", "marcato", "staccatissimo", "fermata", "up_bow", "down_bow", "harmonic"]
    beat: float = Field(ge=0, lt=64, description="Quarter notes from the measure start; must hit a note (a fermata may also sit on a rest).")


@mcp.tool()
def live_add_articulations(
    measure: Annotated[int, Field(ge=1, le=100000)],
    items: Annotated[list[ArticulationItem], Field(min_length=1, max_length=32)],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
) -> dict[str, Any]:
    """Add staccato, accent, tenuto, marcato, staccatissimo, fermata, up_bow, down_bow or harmonic marks to notes of a measure (live). One undo step; the whole call is rejected if a beat has no note."""
    return _guard(live.add_articulations, measure, [i.model_dump() for i in items], staff, voice)


class NavigationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measure: int = Field(ge=1, le=100000, description="Measure where the mark sits (at its start).")
    kind: Literal["segno", "varsegno", "coda", "varcoda", "codetta", "fine", "to_coda",
                  "dc", "dc_al_fine", "dc_al_coda", "ds", "ds_al_fine", "ds_al_coda"] = Field(description="Marker (segno, coda, 'To Coda', Fine, ...) or a jump text (D.C./D.S. with target presets).")


@mcp.tool()
def live_add_navigation(items: Annotated[list[NavigationItem], Field(min_length=1, max_length=32)]) -> dict[str, Any]:
    """Add Segno, Coda, 'To Coda', Fine and D.C./D.S. jump marks to measures of the open score (live). Jumps get MuseScore's jump/play-until/continue targets (segno, coda, fine). One undo step; remove with live_remove_annotations (kinds marker/jump)."""
    return _guard(live.add_navigation, [i.model_dump() for i in items])


@mcp.tool()
def live_remove_annotations(
    measure: Annotated[int, Field(ge=1, le=100000)],
    kinds: Annotated[list[Literal["chord_symbol", "dynamic", "tempo", "staff_text", "system_text", "rehearsal_mark", "marker", "jump"]], Field(min_length=1, max_length=8, description="What to remove; marker = Segno/Coda/Fine, jump = D.C./D.S.")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    beat: Annotated[float | None, Field(ge=0, lt=64, description="Only marks at this beat (not for marker/jump, which belong to the whole measure). Omit for the whole measure.")] = None,
) -> dict[str, Any]:
    """Remove chord symbols, dynamics, tempo/staff/system texts, rehearsal marks, markers or jumps from a measure (live). Returns what was removed. One undo step per removed mark."""
    return _guard(live.remove_annotations, measure, list(kinds), staff, beat)


@mcp.tool()
def live_move_annotation(
    measure: Annotated[int, Field(ge=1, le=100000)],
    beat: Annotated[float, Field(ge=0, lt=64)],
    kind: Literal["chord_symbol", "dynamic", "tempo", "staff_text", "system_text", "rehearsal_mark"],
    to_measure: Annotated[int, Field(ge=1, le=100000)],
    to_beat: Annotated[float, Field(ge=0, lt=64, description="Must hit a note or rest.")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
) -> dict[str, Any]:
    """Move one chord symbol, dynamic, tempo, staff/system text or rehearsal mark to another position (live; the old mark is deleted, a new one with the same text is created). The target is checked first. Fails if several marks of that kind sit at the source beat."""
    return _guard(live.move_annotation, measure, beat, kind, to_measure, to_beat, staff)


class SectionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measure: int = Field(ge=1, le=100000, description="First measure of the section.")
    name: str = Field(min_length=1, max_length=40, description="Section name shown as rehearsal mark, e.g. Intro, Verse, Chorus.")
    section_break: bool = Field(default=False, description="Also set a section break after the previous measure.")


@mcp.tool()
def live_mark_sections(items: Annotated[list[SectionItem], Field(min_length=1, max_length=32)]) -> dict[str, Any]:
    """Mark the song form of the open score (live): a rehearsal mark with the section name at the start of each section and, optionally, a section break before it. One undo step per mark."""
    return _guard(live.mark_sections, [i.model_dump() for i in items])


@mcp.tool()
def live_clear_voice(
    measure_from: Annotated[int, Field(ge=1, le=100000)],
    measure_to: Annotated[int, Field(ge=1, le=100000)],
    voice: Annotated[int, Field(ge=2, le=4, description="Voice 2-4 (voice 1 always keeps its rests).")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
) -> dict[str, Any]:
    """Remove all notes and rests of one voice (2-4) in a measure range (live; selection + delete, two undo steps)."""
    return _guard(live.clear_voice, measure_from, measure_to, staff, voice)


@mcp.tool()
def live_transform_measures(
    measure_from: Annotated[int, Field(ge=1, le=100000)],
    measure_to: Annotated[int, Field(ge=1, le=100000)],
    operation: Annotated[Literal["retrograde", "invert", "augment", "diminish"], Field(description="retrograde = play backwards (equal complete measures), invert = mirror the pitches around an axis, augment = all lengths x2, diminish = all lengths x0.5.")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
    axis: Annotated[str | None, Field(description="invert only: axis pitch such as D4; default = the first note of the range.")] = None,
    target_start: Annotated[int | None, Field(ge=1, le=100000, description="First measure to write the result to (default: in place). Existing content there is replaced; measures are appended if needed.")] = None,
) -> dict[str, Any]:
    """Transform a range of the open score (live) by reading and rewriting its notes, chords and rests: retrograde, inversion, augmentation or diminution (rhythm x2 or x0.5, re-barred into measures of the source length).

    Only notes, chords and rests: lyrics, chord symbols, markings, articulations and formatting are not carried over; tuplets and events that would cross a barline (needs ties) are rejected before anything is written. Quantizing is not offered (notation is already quantized). One undo step per measure."""
    return _guard(live.transform_measures, measure_from, measure_to, operation, staff, voice, axis, target_start)


@mcp.tool()
def live_rearrange_voices(
    measure_from: Annotated[int, Field(ge=1, le=100000)],
    measure_to: Annotated[int, Field(ge=1, le=100000)],
    mode: Annotated[Literal["merge", "split"], Field(description="merge = notes of other_voice become chord notes of voice (same rhythm required), other_voice is emptied; split = the lowest notes of the chords of voice move to other_voice.")],
    voice: Annotated[int, Field(ge=1, le=4, description="The main voice.")] = 1,
    other_voice: Annotated[int, Field(ge=2, le=4)] = 2,
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
) -> dict[str, Any]:
    """Merge two voices into chords or split chords into two voices in the open score (live), by reading and rewriting notes. Notes only (no lyrics/markings); tuplets are rejected. Undo steps: one per measure written plus the clearing of the emptied voice."""
    return _guard(live.rearrange_voices, measure_from, measure_to, staff, mode, voice, other_voice)


@mcp.tool()
def live_set_clef(
    measure: Annotated[int, Field(ge=1, le=100000)],
    clef: Annotated[Literal["treble", "bass", "alto", "tenor", "soprano", "mezzo_soprano"], Field(description="Clef that starts at this measure.")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
) -> dict[str, Any]:
    """Insert a clef change at a measure (live). Notes keep their pitch. One undo step."""
    return _guard(live.set_clef, measure, clef, staff)


class Respelling(BaseModel):
    model_config = ConfigDict(extra="forbid")
    beat: float = Field(ge=0, lt=64, description="Quarter notes from the measure start; must hit a note or chord.")
    spellings: list[str] = Field(min_length=1, max_length=16, description="One note name per chord note in order, without octave: Db, C#, F##, Bbb, Fx. Must match the sounding pitch (enharmonic only).")


@mcp.tool()
def live_respell_notes(
    measure: Annotated[int, Field(ge=1, le=100000)],
    items: Annotated[list[Respelling], Field(min_length=1, max_length=32)],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
) -> dict[str, Any]:
    """Change the spelling (accidental) of notes without changing the sound, e.g. C# to Db (live). A spelling that does not match the pitch is rejected before anything changes. One undo step."""
    return _guard(live.respell_notes, measure, [i.model_dump() for i in items], staff, voice)


@mcp.tool()
def live_get_style(keys: Annotated[list[str], Field(min_length=1, max_length=64, description="Style keys, e.g. pageWidth, pageHeight (inches), pageOddLeftMargin, staffDistance, staffUpperBorder, lyricsPlacement, musicalSymbolFont, spatium. An unknown key is an error.")]) -> dict[str, Any]:
    """Read style values of the open score (live). Lengths of the page are in inches, other distances in staff spaces. Read-only."""
    return _guard(live.get_style, keys)


@mcp.tool()
def live_set_style(values: Annotated[dict[str, float | int | str | bool], Field(description="Style key -> new value, e.g. {\"staffDistance\": 7.5, \"pageWidth\": 8.5}. Page sizes in inches, distances in staff spaces.")]) -> dict[str, Any]:
    """Change style/page-layout values of the open score (live). Unknown keys or values MuseScore does not accept change nothing (all-or-nothing). Returns before/after. One undo step."""
    return _guard(live.set_style, values)


class NoteFormat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    beat: float = Field(ge=0, lt=64, description="Quarter notes from the measure start; must hit a note or chord.")
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$", description="Note color, e.g. #ff0000.")
    visible: bool | None = Field(default=None, description="False hides the note (it still sounds).")
    head: Literal["normal", "cross", "plus", "xcircle", "withx", "triangle_up", "triangle_down", "diamond"] | None = None
    stem: Literal["auto", "up", "down"] | None = None
    beam: Literal["auto", "begin", "middle", "end", "none"] | None = Field(default=None, description="Beam mode of this note within its group. In MuseScore 4.7 only auto, begin and none take effect: begin starts a new beam group at this note, none/end isolate it by starting new groups at it and at the next note; middle cannot join beams that MuseScore breaks by default and is treated like auto.")


@mcp.tool()
def live_format_notes(
    measure: Annotated[int, Field(ge=1, le=100000)],
    items: Annotated[list[NoteFormat], Field(min_length=1, max_length=32)],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
) -> dict[str, Any]:
    """Set color, visibility, note head, stem direction and beam mode of notes in a measure (live). Applies to all notes of a chord. One undo step; rejected as a whole if a beat has no note."""
    return _guard(live.format_notes, measure, [i.model_dump(exclude_none=True) for i in items], staff, voice)


class OrnamentItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["tremolo_eighth", "tremolo_16th", "tremolo_32nd", "tremolo_64th", "tremolo_buzz", "arpeggio", "arpeggio_up", "arpeggio_down"]
    beat: float = Field(ge=0, lt=64, description="Quarter notes from the measure start; must hit a note or chord (an arpeggio needs 2+ notes).")


@mcp.tool()
def live_add_connection(
    kind: Annotated[Literal["tie", "slur", "acciaccatura", "appoggiatura"], Field(description="tie: to the next chord (same pitch needed); slur: from the note at measure/beat to end_measure/end_beat; acciaccatura/appoggiatura: grace note before the note, with the same pitch (change it afterwards if needed).")],
    measure: Annotated[int, Field(ge=1, le=100000)],
    beat: Annotated[float, Field(ge=0, lt=64, description="Quarter notes from the measure start; must hit a note or chord.")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
    end_measure: Annotated[int | None, Field(ge=1, le=100000, description="Slur only.")] = None,
    end_beat: Annotated[float | None, Field(ge=0, lt=64, description="Slur only.")] = None,
) -> dict[str, Any]:
    """Add a tie, slur or grace note (live; works from MuseScore 4.7.8, not in 4.6.5). Ties and grace notes are read back and rejected if nothing was created; slurs cannot be read back through the plugin API. Uses the selection and MuseScore commands, so each is its own undo step."""
    return _guard(live.add_connection, kind, measure, beat, staff, voice, end_measure, end_beat)


@mcp.tool()
def live_insert_frame(
    kind: Annotated[Literal["vbox", "hbox", "textframe"], Field(description="vbox: vertical frame; hbox: horizontal frame; textframe: text frame.")],
    measure: Annotated[int, Field(ge=1, le=100000, description="The frame is inserted before this measure.")],
) -> dict[str, Any]:
    """Insert a frame (vertical, horizontal or text frame) before a measure (live; works from MuseScore 4.7.8). Its content cannot be edited through the plugin API. Errors: invalid_arguments, plugin_not_connected, live_command_failed, timeout."""
    return _guard(live.insert_frame, kind, measure)


@mcp.tool()
def live_add_ornaments(
    measure: Annotated[int, Field(ge=1, le=100000)],
    items: Annotated[list[OrnamentItem], Field(min_length=1, max_length=32)],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
) -> dict[str, Any]:
    """Add single-note tremolos (1-4 strokes or buzz roll) and arpeggios (plain, up, down) to a measure (live). One undo step; rejected as a whole if a beat has no suitable note. Glissandi are not supported (see docs/LIMITS.md)."""
    return _guard(live.add_ornaments, measure, [i.model_dump() for i in items], staff, voice)


@mcp.tool()
def live_copy_measures(
    source_from: Annotated[int, Field(ge=1, le=100000)],
    source_to: Annotated[int, Field(ge=1, le=100000)],
    target_start: Annotated[int, Field(ge=1, le=100000, description="First target measure; it and the following measures must exist (use live_append_measures) and are overwritten.")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
    with_text: Annotated[bool, Field(strict=True, description="Also copy chord symbols, lyrics, dynamics, staff/system text and rehearsal marks.")] = True,
) -> dict[str, Any]:
    """Copy the notes, chords and rests of measures to another place in the open score (live, by reading and rewriting, not the MuseScore clipboard), plus, unless with_text is false, chord symbols, lyrics, dynamics, tempo marks and text marks. Tuplets of equal notes, articulations and fermatas are copied too; formatting, slurs, ties and grace notes are not. One undo step per measure."""
    return _guard(live.copy_measures, source_from, source_to, target_start, staff, voice, with_text)


@mcp.tool()
def live_set_layout(
    measure: Annotated[int, Field(ge=1, le=100000)],
    line_break: Annotated[Literal["none", "line", "page", "section"] | None, Field(description="Break after this measure: line (system break), page, section (section break), or none to remove existing breaks.")] = None,
    stretch: Annotated[float | None, Field(ge=0.1, le=4, description="Relative width of this measure (1 = automatic).")] = None,
) -> dict[str, Any]:
    """Set a line/page/section break and/or the width stretch of a measure in the open score (live). One undo step. Frames/text blocks are not supported (see docs/LIMITS.md)."""
    return _guard(live.set_layout, measure, line_break, stretch)


@mcp.tool()
def live_set_part(
    part: Annotated[int, Field(ge=1, le=64, description="1-based part number as listed by live_info.")],
    show: Annotated[bool | None, Field(description="Show or hide the part in the score.")] = None,
    volume: Annotated[int | None, Field(ge=0, le=127, description="Playback volume; 0 silences the part (a real mute switch is not available in 4.6.5).")] = None,
    pan: Annotated[int | None, Field(ge=0, le=127, description="Stereo position, 64 = centre.")] = None,
    midi_program: Annotated[int | None, Field(ge=0, le=127, description="General MIDI program number of the sound (0 piano, 40 violin, 73 flute ...).")] = None,
) -> dict[str, Any]:
    """Show/hide a part and set its playback volume, pan and sound (MIDI program) (live, applies to all its sound channels). One undo step. Does not start playback. A real mute/solo switch is not available through the plugin API: volume 0 silences a part."""
    return _guard(live.set_part, part, show, volume, pan, midi_program)


class FingeringItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    beat: float = Field(ge=0, lt=64, description="Quarter notes from the measure start; must hit a note or chord.")
    text: str = Field(min_length=1, max_length=8, description="Fingering text, e.g. 1..5, 1-2, p, i, m, a.")
    note: int = Field(default=1, ge=1, le=16, description="Which note of a chord (1 = lowest).")


@mcp.tool()
def live_add_fingering(
    measure: Annotated[int, Field(ge=1, le=100000)],
    items: Annotated[list[FingeringItem], Field(min_length=1, max_length=32)],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
) -> dict[str, Any]:
    """Add fingerings to notes of a measure (live); `live_read` lists them as `fingering`. One undo step; rejected as a whole if a beat has no note."""
    return _guard(live.add_fingering, measure, [i.model_dump() for i in items], staff, voice)


@mcp.tool()
def live_set_measure(
    measure: Annotated[int, Field(ge=1, le=100000)],
    number_offset: Annotated[int | None, Field(ge=-1000, le=1000, description="Added to the displayed measure number from this measure on.")] = None,
    exclude_from_count: Annotated[bool | None, Field(description="True excludes the measure from the measure count (pickup / anacrusis, ending measures).")] = None,
) -> dict[str, Any]:
    """Change measure numbering for a measure (live): number offset and exclusion from the count (pickup measure). One undo step."""
    return _guard(live.set_measure, measure, number_offset, exclude_from_count)


@mcp.tool()
def live_set_staff(
    staff: Annotated[int, Field(ge=1, le=64)],
    small: Annotated[bool | None, Field(description="Show the staff in small size (cue / ossia).")] = None,
    color: Annotated[str | None, Field(pattern=r"^#[0-9a-fA-F]{6}$", description="Staff line color, e.g. #336699.")] = None,
    visible: Annotated[bool | None, Field(description="Show or hide this staff in the score (not the whole part: see live_set_part).")] = None,
) -> dict[str, Any]:
    """Change staff properties (small size, line color, visibility) in the open score (live). One undo step. Line count and tablature are not available through the plugin API (see docs/LIMITS.md); multi-measure rests and hiding empty staves are style settings (live_set_style)."""
    return _guard(live.set_staff, staff, small, color, visible)


@mcp.tool()
def live_set_repeats(
    measure: Annotated[int, Field(ge=1, le=100000)],
    repeat_start: Annotated[bool | None, Field(description="Start repeat barline at the beginning of this measure.")] = None,
    repeat_end: Annotated[bool | None, Field(description="End repeat barline at the end of this measure.")] = None,
    count: Annotated[int | None, Field(ge=2, le=99, description="Total number of plays for an end repeat (default 2).")] = None,
) -> dict[str, Any]:
    """Set repeat barlines on a measure of the open score (live). One undo step. Voltas (endings) are not supported: the plugin API cannot create them in 4.6.5."""
    return _guard(live.set_repeats, measure, repeat_start, repeat_end, count)


@mcp.tool()
def live_add_instrument(instrument_id: Annotated[str, Field(description="MuseScore instrument id, e.g. piano, violin, flute, voice, bass-guitar; an unknown id returns an error.")]) -> dict[str, Any]:
    """Add an instrument (a new part with its staves) at the end of the open score (live). One undo step. Returns the part list."""
    return _guard(live.add_instrument, instrument_id)


@mcp.tool()
def live_delete_measures(
    measure_from: Annotated[int, Field(ge=1, le=100000)],
    measure_to: Annotated[int, Field(ge=1, le=100000)],
) -> dict[str, Any]:
    """Remove whole measures (all staves) from the open score (live; later measures move up). One undo step. MuseScore only runs this while its own window is the active window: otherwise the call fails with an error and nothing changes. Keeps at least one measure."""
    return _guard(live.delete_measures, measure_from, measure_to)


@mcp.tool()
def live_add_spanners(
    hairpins: Annotated[list[LiveHairpin], Field(max_length=32)] = [],
    voltas: Annotated[list[LiveVolta], Field(max_length=32)] = [],
) -> dict[str, Any]:
    """Add hairpins (crescendo/diminuendo, beat-precise, may cross measures) and voltas (1st/2nd endings over whole measures, staff 1) to the open score (live). One undo step. The file tool add_spanners does the same on a copy without MuseScore running."""
    return _guard(live.add_spanners, [h.model_dump(exclude_none=True) for h in hairpins], [v.model_dump(exclude_none=True) for v in voltas])


@mcp.tool()
def live_set_barlines(items: Annotated[list[LiveBarline], Field(min_length=1, max_length=64)]) -> dict[str, Any]:
    """Set the barline at the end of measures (all staves) in the open score (live): normal, double, dashed, final, dotted, reverse_final, heavy, double_heavy. One undo step."""
    return _guard(live.set_barlines, [i.model_dump(exclude_none=True) for i in items])


@mcp.tool()
def live_set_ghost_notes(items: Annotated[list[LiveGhostNote], Field(min_length=1, max_length=64)]) -> dict[str, Any]:
    """Put notes in parentheses (ghost notes) or take them out again (live). A note must start at the given beat. One undo step."""
    return _guard(live.set_ghost_notes, [i.model_dump(exclude_none=True) for i in items])


@mcp.tool()
def live_remove_instrument(
    part: Annotated[int, Field(ge=1, le=64, description="1-based part number from live_info.")],
    backup: Annotated[bool, Field(strict=True, description="Write the full score as MusicXML (.mxl) to the temp folder first; the path is returned.")] = False,
) -> dict[str, Any]:
    """Remove an instrument (part with its staves) from the open score (live). One undo step. The last remaining instrument cannot be removed."""
    return _guard(live.edit_part, "remove", part, None, None, None, backup)


@mcp.tool()
def live_rename_instrument(
    part: Annotated[int, Field(ge=1, le=64)],
    name: Annotated[str | None, Field(max_length=120, description="New long instrument name.")] = None,
    abbreviation: Annotated[str | None, Field(max_length=60, description="New short name.")] = None,
) -> dict[str, Any]:
    """Rename an instrument (long and/or short name) in the open score (live). One undo step."""
    return _guard(live.edit_part, "rename", part, name, abbreviation)


@mcp.tool()
def live_move_instrument(
    part: Annotated[int, Field(ge=1, le=64)],
    to_part: Annotated[int, Field(ge=1, le=64, description="Part number whose position the instrument takes.")],
) -> dict[str, Any]:
    """Move an instrument to another position in the score order (live). One undo step."""
    return _guard(live.edit_part, "move", part, None, None, to_part)


@mcp.tool()
def live_color_range(
    measure_from: Annotated[int, Field(ge=1, le=100000)],
    measure_to: Annotated[int | None, Field(ge=1, le=100000, description="Default: same measure.")] = None,
    color: Annotated[str | None, Field(pattern=r"^#[0-9a-fA-F]{6}$", description="Color such as #ff0000; omit to reset to the default (black).")] = None,
    what: Annotated[list[Literal["notes", "rests", "barlines", "annotations"]], Field(description="Which elements to color; annotations = dynamics, texts, chord symbols.")] = ["notes", "rests", "barlines"],
    staff_from: Annotated[int, Field(ge=1, le=64)] = 1,
    staff_to: Annotated[int | None, Field(ge=1, le=64, description="Default: all staves.")] = None,
) -> dict[str, Any]:
    """Color (highlight) elements in a measure range of the open score (live), or reset them to black. One undo step. Returns how many elements were colored."""
    return _guard(live.color_range, measure_from, measure_to, staff_from, staff_to, color, list(what))


@mcp.tool()
def live_set_measures_per_system(
    measure_from: Annotated[int, Field(ge=1, le=100000)],
    measure_to: Annotated[int, Field(ge=1, le=100000)],
    per_system: Annotated[int, Field(ge=0, le=32, description="Measures per line; 0 removes the system locks in the range.")],
) -> dict[str, Any]:
    """Lock a fixed number of measures per system (line) in a measure range (live; uses MuseScore's system locks). One undo step."""
    return _guard(live.set_measures_per_system, measure_from, measure_to, per_system)


@mcp.tool()
def live_select_measures(
    measure_from: Annotated[int | None, Field(ge=1, le=100000)] = None,
    measure_to: Annotated[int | None, Field(ge=1, le=100000, description="Default: same measure.")] = None,
    staff_from: Annotated[int, Field(ge=1, le=64)] = 1,
    staff_to: Annotated[int | None, Field(ge=1, le=64)] = None,
    clear: Annotated[bool, Field(description="Clear the selection instead.")] = False,
) -> dict[str, Any]:
    """Select a measure range in the open score (live), so the user sees it highlighted in MuseScore, or clear the selection. live_read_selection reads it back."""
    return _guard(live.select_measures, measure_from, measure_to, staff_from, staff_to, clear)


@mcp.tool()
def live_collapse_repeat(
    first_from: Annotated[int, Field(ge=1, le=100000)],
    first_to: Annotated[int, Field(ge=1, le=100000)],
    repeat_from: Annotated[int, Field(ge=2, le=100000, description="First measure of the repetition; must directly follow first_to.")],
    times: Annotated[int, Field(ge=2, le=99, description="Total number of plays.")] = 2,
    staffs: Annotated[int, Field(ge=1, le=64, description="Number of staves to compare for equality.")] = 1,
    force: Annotated[bool, Field(description="Collapse even if the two passages differ.")] = False,
) -> dict[str, Any]:
    """Replace a passage that is played twice in a row by one passage between repeat signs (live): sets start/end repeat around first_from..first_to and deletes the identical following measures. Checks that both passages are equal (notes, rests, durations) unless force=true. Needs the MuseScore window to be active (it deletes measures)."""
    return _guard(live.collapse_repeat, first_from, first_to, repeat_from, times, staffs, force)


@mcp.tool()
def live_beam_over_rests(
    measure_from: Annotated[int, Field(ge=1, le=100000)],
    measure_to: Annotated[int | None, Field(ge=1, le=100000, description="Default: same measure.")] = None,
    staff_from: Annotated[int, Field(ge=1, le=64)] = 1,
    staff_to: Annotated[int | None, Field(ge=1, le=64)] = None,
    clear: Annotated[bool, Field(description="Reset the rests to automatic beaming instead.")] = False,
) -> dict[str, Any]:
    """Let beams run across rests inside a beat (e.g. eighth, eighth rest, eighth stays one beam group), in a measure range (live). One undo step."""
    return _guard(live.beam_over_rests, measure_from, measure_to, staff_from, staff_to, clear)


@mcp.tool()
def live_apply_notation_rules(
    measure_from: Annotated[int, Field(ge=1, le=100000)],
    measure_to: Annotated[int | None, Field(ge=1, le=100000, description="Default: same measure.")] = None,
    staff_from: Annotated[int, Field(ge=1, le=64)] = 1,
    staff_to: Annotated[int | None, Field(ge=1, le=64, description="Default: all staves.")] = None,
    beams: Annotated[bool, Field(description="Break beams at every metric beat (compound meters: dotted quarters).")] = True,
    stems: Annotated[bool, Field(description="Two voices on a staff: stems up for voice 1, down for voice 2; a single voice goes back to automatic stems.")] = True,
    reset: Annotated[bool, Field(description="Also set every other chord to automatic beaming (erases beam changes made by hand).")] = False,
) -> dict[str, Any]:
    """Apply the notation rules of beams and stems to a measure range of the open score (live), e.g. after hand edits or for existing music. Beams start at every beat so groups follow the beat (a lone eighth after a rest keeps its flag); two voices per staff get stems up and down. One undo step. Returns how many chords changed.

    Errors: invalid_arguments, plugin_not_connected, live_command_failed, timeout.
    """
    return _guard(live.apply_notation_rules, measure_from, measure_to, staff_from, staff_to, beams, stems, reset)


@mcp.tool()
def live_remove_articulations(
    measure_from: Annotated[int, Field(ge=1, le=100000)],
    measure_to: Annotated[int | None, Field(ge=1, le=100000, description="Default: same measure.")] = None,
    kinds: Annotated[list[Literal["staccato", "accent", "tenuto", "marcato", "staccatissimo", "fermata", "up_bow", "down_bow", "harmonic"]], Field(max_length=9, description="Which kinds to remove; empty = all.")] = [],
    staff_from: Annotated[int, Field(ge=1, le=64)] = 1,
    staff_to: Annotated[int | None, Field(ge=1, le=64, description="Default: all staves.")] = None,
) -> dict[str, Any]:
    """Remove articulations and fermatas in a measure range (live). One undo step. Returns how many were removed."""
    return _guard(live.remove_articulations, measure_from, measure_to, staff_from, staff_to, list(kinds))


@mcp.tool()
def live_add_label(
    measure: Annotated[int, Field(ge=1, le=100000)],
    text: Annotated[str, Field(min_length=1, max_length=80, description="Label text.")],
    beat: Annotated[float, Field(ge=0, lt=64, description="Quarter notes from the measure start; must hit a note or rest.")] = 0,
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    background: Annotated[str | None, Field(pattern=r"^#[0-9a-fA-F]{6}$", description="Box colour, default #fff2a8.")] = None,
    border: Annotated[str | None, Field(pattern=r"^#[0-9a-fA-F]{6}$", description="Border colour, default black.")] = None,
) -> dict[str, Any]:
    """Add a boxed text (label with coloured frame) above a staff at a beat (live). One undo step."""
    return _guard(live.add_label, measure, beat, text, staff, background, border)


@mcp.tool()
def live_delete_range(
    measure_from: Annotated[int, Field(ge=1, le=100000)],
    measure_to: Annotated[int, Field(ge=1, le=100000)],
    staff_from: Annotated[int, Field(ge=1, le=64)] = 1,
    staff_to: Annotated[int | None, Field(ge=1, le=64, description="Default: all staves.")] = None,
) -> dict[str, Any]:
    """Clear the notes in a measure range (they become rests; measures stay). One undo step."""
    return _guard(live.delete_range, measure_from, measure_to, staff_from, staff_to)


@mcp.tool()
def live_add_markings(
    measure: Annotated[int, Field(ge=1, le=100000)],
    items: Annotated[list[Marking], Field(min_length=1, max_length=32)],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
) -> dict[str, Any]:
    """Add tempo, dynamics, staff/system text or rehearsal marks at beats of a measure (live). One undo step; the whole call is rejected if a beat has no note or rest."""
    return _guard(live.add_markings, measure, [m.model_dump(exclude_none=True) for m in items], staff)


@mcp.tool()
def live_set_metadata(tags: Annotated[dict[str, str], Field(description="Meta tags such as title, composer, lyricist, copyright, subtitle.")]) -> dict[str, Any]:
    """Set score meta tags (live) and return their values. One undo step."""
    return _guard(live.set_metadata, tags)


@mcp.tool()
def live_set_time_signature(
    measure: Annotated[int, Field(ge=1, le=100000)],
    numerator: Annotated[int, Field(ge=1, le=32)],
    denominator: Annotated[int, Field(description="1, 2, 4, 8, 16 or 32.")],
) -> dict[str, Any]:
    """Insert a time signature at a measure (live). One undo step."""
    return _guard(live.set_time_signature, measure, numerator, denominator)


@mcp.tool()
def live_set_pitch(
    measure: Annotated[int, Field(ge=1, le=100000)],
    beat: Annotated[float, Field(ge=0, lt=64)],
    pitches: Annotated[list[int], Field(min_length=1, max_length=16, description="New MIDI pitches, one per existing note of the chord.")],
    staff: Annotated[int, Field(ge=1, le=64)] = 1,
    voice: Annotated[int, Field(ge=1, le=4)] = 1,
) -> dict[str, Any]:
    """Change the pitches of the existing note/chord at a position, keeping its duration (live). One undo step."""
    return _guard(live.set_pitch, measure, beat, pitches, staff, voice)


@mcp.tool()
def live_read_selection() -> dict[str, Any]:
    """Read what the user has selected in MuseScore: a range (measures/staves) or single elements. Read-only."""
    return _guard(live.read_selection)


@mcp.tool()
def live_redo() -> dict[str, Any]:
    """Redo the last undone change in the open MuseScore score."""
    return _guard(live.BRIDGE.call, "redo")


if "script" in toolsets.enabled():

    @mcp.tool()
    def live_run_script(
        code: Annotated[str, Field(min_length=1, max_length=20000, description="Body of a JavaScript function run inside the 'MuseScore MCP Live' plugin. Available: curScore, cmd(), Element, mscoreVersion. "
                                   "Wrap changes in curScore.startCmd() ... curScore.endCmd(); end with `return <JSON value>` to get data back.")],
        timeout_seconds: Annotated[float, Field(ge=1, le=120)] = 15,
    ) -> dict[str, Any]:
        """FREE-FORM CODE (opt-in toolset 'script', no sandbox): run JavaScript with full access to the open score through the MuseScore plugin API.

        Only for cases the structured live_* tools cannot do. A script that changes the score must open/close its own undo step. Not undoable by this server on error.
        Errors: toolset_disabled, plugin_not_connected, live_command_failed (script exception text), timeout, result_too_large.
        """
        return _guard(live.run_script, code, timeout_seconds)

    @mcp.tool()
    def run_musescore_cli(
        args: Annotated[list[str], Field(min_length=1, max_length=64, description="Arguments for the MuseScore command line, e.g. ['--score-meta', 'C:/a.mscz'] or ['-o', 'C:/out.pdf', 'C:/a.mscz'] (no shell; one list item per argument).")],
        timeout_seconds: Annotated[float, Field(ge=1, le=600)] = 120,
    ) -> dict[str, Any]:
        """FREE-FORM COMMAND (opt-in toolset 'script', no sandbox): run MuseScore headless with arbitrary arguments; it can read and write any file the user can.

        Returns exit code and the last 4000 characters of stdout/stderr. Errors: toolset_disabled, invalid_arguments, musescore_not_found, timeout.
        """
        return _guard(scripting.run_cli, args, timeout_seconds)


def main():
    """Run the MCP server (stdio)."""
    mcp.run()


if __name__ == "__main__":
    main()
