# MuseScore MCP Server

<p align="center">
  <a href="https://x.com/JakobThiessen"><img src="https://img.shields.io/badge/X-Follow-000000?style=for-the-badge&logo=x&logoColor=white" alt="X"></a>
  <a href="https://www.linkedin.com/in/jakob-thie%C3%9Fen-06369038a"><img src="https://img.shields.io/badge/LinkedIn-Profile-blue?style=for-the-badge" alt="LinkedIn"></a>
  <a href="#implementation-status"><img src="https://img.shields.io/badge/status-beta-yellow?style=for-the-badge" alt="Status: beta"></a>
  <img src="https://img.shields.io/badge/MuseScore-4.7.8-1A70B8?style=for-the-badge" alt="MuseScore 4.7.8">
  <a href="https://github.com/JakobThiessen/MuseScore_MCP_Server/releases/latest"><img src="https://img.shields.io/github/v/release/JakobThiessen/MuseScore_MCP_Server?sort=semver&label=release&style=for-the-badge" alt="Release"></a>
  <a href="https://github.com/JakobThiessen/MuseScore_MCP_Server/releases"><img src="https://img.shields.io/github/downloads/JakobThiessen/MuseScore_MCP_Server/total?style=for-the-badge" alt="Downloads"></a>
  <a href="https://github.com/JakobThiessen/MuseScore_MCP_Server"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FJakobThiessen%2FMuseScore_MCP_Server%2Ftraffic-data%2Fbadge-clones.json&style=for-the-badge" alt="Clones"></a>
  <a href="https://github.com/JakobThiessen/MuseScore_MCP_Server/commits/main"><img src="https://img.shields.io/github/last-commit/JakobThiessen/MuseScore_MCP_Server?style=for-the-badge" alt="Last commit"></a>
  <a href="https://github.com/JakobThiessen/MuseScore_MCP_Server/stargazers"><img src="https://img.shields.io/github/stars/JakobThiessen/MuseScore_MCP_Server?style=for-the-badge" alt="Stars"></a>
  <a href="https://github.com/JakobThiessen/MuseScore_MCP_Server/issues"><img src="https://img.shields.io/github/issues/JakobThiessen/MuseScore_MCP_Server?style=for-the-badge" alt="Issues"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/MCP-server-6E56CF?style=for-the-badge" alt="MCP server">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/JakobThiessen/MuseScore_MCP_Server?style=for-the-badge" alt="MIT license"></a>
  <a href="#implementation-status"><img src="https://img.shields.io/badge/Windows-tested-0078D6?style=for-the-badge&logo=windows&logoColor=white" alt="Windows"></a>
  <a href="https://github.com/JakobThiessen/MuseScore_MCP_Server/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/JakobThiessen/MuseScore_MCP_Server/ci.yml?branch=main&style=for-the-badge&label=CI%20(Win%20%7C%20Linux%20%7C%20macOS)" alt="CI"></a>
  <a href="#install"><img src="https://img.shields.io/badge/Linux-tested%20(WSL2)-FCC624?style=for-the-badge&logo=linux&logoColor=black" alt="Linux"></a>
</p>

**English** | [Deutsch](README.de.md)

An MCP server that gives AI assistants (e.g. Claude) structured access to [MuseScore Studio](https://musescore.org): reading, analysing, converting **and** editing scores, with tested tools instead of free-form code.

## Goal

"All-encompassing" instead of basics only: the four other MuseScore MCP servers we looked at offer between 5 and 73 tools and each uses a single approach (file/CLI **or** live plugin). This project combines both in one tool layer: 108 tools (110 with the opt-in script toolset; 58 of them work on the open score, 50 on files, plus 6 ready-made prompts), checked step by step against a function matrix of 105 entries ([progress](#implementation-status)).

## What you can do with it

Typical requests to an assistant that uses this server:

- **Read and check:** "What is in this score?", proofreading report, instruments outside their range, difficulty per part, chord list, lyrics as text, what changed between two versions.
- **Write and arrange:** new scores from ABC notation or templates, notes, chords, lyrics with automatic syllable splitting, transpose, easier version, lead sheet, piano reduction of a choir.
- **Rehearse and teach:** rehearsal mixes per voice, click track, music theory worksheets with solution sheet (intervals, triads, scales, modes, rhythm, transposition).
- **Edit the open score:** with the optional live plugin, notes, markings, layout and instruments change in the running MuseScore (undo works).

### Prompts

Six ready-made prompts (MCP prompts, shown by clients as slash commands or a prompt menu). Each one hands the assistant a fixed order of tools, works on copies and ends with a report of what was not checked.

| Prompt | Arguments | What it does |
|---|---|---|
| `prepare_rehearsal` | `path`, optional `voices` | proofread and range check, difficulty per part, rehearsal mixes per voice, lyric sheet, chord list, click track |
| `review_score` | `path` | proofreading, ranges, voice leading, functional harmony and difficulty as one report by measure |
| `simplify_and_reduce` | `path`, optional `goal` | easier or reduced version in a new file, with a comparison to the original |
| `lead_sheet_workflow` | `path` | chord symbols (found or analysed), lead sheet, optional chord notation conversion (e.g. German H/B) |
| `compose_from_idea` | `idea` | new score from a description via ABC, then checks and optional lyrics |
| `edit_live` | `task` | change the open score step by step: status, read, write, read back, undo if needed |

The prompts are texts that tell the assistant which tools to use; their registration is tested, how well a given assistant follows them depends on the assistant.

### Example requests

Phrases that work well in a chat with the server connected (paths are examples):

- "Check `D:\Scores\Mass.mscz`: lyrics, ranges, parallel fifths. Report by measure." (`review_score`)
- "Make rehearsal tracks for the tenors of this choir piece and a click track at the written tempo." (`prepare_rehearsal` with `voices`)
- "Write a four-bar melody in D minor in 3/4 and add chord symbols." (`compose_from_idea`)
- "Make a piano reduction of the choir score and tell me what you left out." (`simplify_and_reduce`)
- "In the open score, copy measures 1-4 to 9-12 and transpose them a fourth up." (`edit_live`)
- "Print the score as ABC so I can paste it into an editor." (`export_notation`)
- "Which chords and cadences does this hymn use?" (`analyze_functions`)

## Architecture

- **Hybrid, two backends behind one tool layer:** a *file backend* (MuseScore command line, headless, reproducible: info, export, transpose, parts, conversion, generation) and a *live backend* (plugin in the running MuseScore: read and edit the open score, undo).
- **Structured tools are the normal mode** (typed arguments, explicit references measure/beat/staff/voice, structured errors). Script execution exists only as an opt-in toolset `script`, is not part of normal operation, and claims no sandbox.
- **Toolsets** (`core`, `script`) keep the tool list small; `get_capabilities` reports which backends are available.
- Developed and tested with MuseScore **4.7.8**; 4.6.5 is untested (some live functions need 4.7.x); MuseScore 3 is out of scope. Tools and schemas are English, project documents are German, READMEs are bilingual.
- User files are never modified in place: work happens on copies, output is atomic.

## Phases

| Phase | Content | State |
|---|---|---|
| P0 | Feasibility spikes S1-S5 (CLI batch, plugin bridge, writing notes, plugin start, MusicXML round trip) | done ([docs/SPIKES.md](docs/SPIKES.md)) |
| P1 | File backend, read-only: capabilities, score info, elements, export | done |
| P2 | File backend, editing: transpose, parts, import, batch, generation, templates, drum charts | done |
| P3 | Live backend: connect, read, write notes/measures/text with undo, layout, style | done (beta) |
| P4 | Opt-in script toolset | done |

## Install

Needs Python 3.10+ and MuseScore Studio 4.x (tested with 4.7.8 on Windows 11; set `MUSESCORE_EXE` if it is not in the default folder).

1. Download the wheel from the [latest release](https://github.com/JakobThiessen/MuseScore_MCP_Server/releases/latest) and install it: `pip install musescore_mcp_server-<version>-py3-none-any.whl`
2. Register the server with your MCP client, e.g. Claude Desktop (`claude_desktop_config.json`): `{"mcpServers": {"musescore": {"command": "musescore-mcp"}}}`
3. Optional, for editing the open score: copy `musescore_mcp_live.qml` (in the release's plugin zip) to `Documents\MuseScore4\Plugins\musescore_mcp_live\`, enable it under Plug-ins > Manage plug-ins, open a score and start it once per MuseScore session (Plug-ins > Composing/arranging tools > MuseScore MCP Live). MuseScore commands such as ties need the main window in front: click the Score tab and a note after starting the plugin.

Linux: the Python package and the file backend (integration, editing, drum and template tests with the official MuseScore 4.7.8 AppImage, headless with `QT_QPA_PLATFORM=offscreen`, set `MUSESCORE_EXE`) were checked in WSL2 / Ubuntu 24.04. The live plugin was also verified on Linux (same AppImage under Xvfb: plugin enabled via the plugin manager, started with a keyboard shortcut; read, write, chord symbol and key signature worked). macOS: the file backend runs in GitHub Actions (CI on every code change: Windows, Linux and macOS with MuseScore 4.7.8, all tests); the live plugin on macOS is untested.

The live backend is **beta**: see [docs/LIMITS.md](docs/LIMITS.md) (German) for what the plugin API cannot do.

## Run from source (development)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\python.exe -m musescore_mcp.server   # stdio MCP server; needs MuseScore Studio 4.x (or set MUSESCORE_EXE)
.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_*.py"
.venv\Scripts\python.exe -B tests\mcp_smoke.py
```

## Documents

- [docs/RESEARCH.md](docs/RESEARCH.md): interfaces (CLI, plugin API, extensions, file formats), existing MCP servers, open checks
- [docs/CONCEPT.md](docs/CONCEPT.md): architecture options, recommendation, phases, decisions E1-E7
- [docs/COVERAGE.md](docs/COVERAGE.md): function matrix (105 rows) with competitor comparison and status per entry
- [docs/CONTRACTS.md](docs/CONTRACTS.md), [docs/SPIKES.md](docs/SPIKES.md): tool contracts and spike results
- [docs/PUBLISHING.md](docs/PUBLISHING.md): publication and reach (draft; GitHub release done, PyPI and registries not)
- [memory.md](memory.md), [AGENTS.md](AGENTS.md), [CHANGELOG.md](CHANGELOG.md): progress, project rules, history

## Related projects

Existing MuseScore MCP servers were only evaluated from their public descriptions (not built or tested here): [ghchen99/mcp-musescore](https://github.com/ghchen99/mcp-musescore),
[tskovlund/mcp-score](https://github.com/tskovlund/mcp-score), [strongbeen04/musescore-mcp](https://github.com/strongbeen04/musescore-mcp), [JordanSucher/musescore-mcp](https://github.com/JordanSucher/musescore-mcp).
The sister project is the [FreeCAD MCP Server](https://github.com/JakobThiessen/FreeCad_MCP_Server), whose working method (staged acceptance, tests over the real MCP transport) this project follows.

## License

[MIT](LICENSE). Implementation language: Python (MCP SDK 2.x) for the server; the optional live plugin inside MuseScore is QML/JavaScript, as MuseScore requires.

## Trademarks

This is an unofficial, community project. It is not affiliated with, endorsed by or connected to MuseScore or Muse Group; "MuseScore" is a trademark of its owner. MuseScore itself (GPL-3.0) is used as a separate program and is not distributed here. Details: [docs/LICENSES.md](docs/LICENSES.md) (German).

## Implementation status

Based on the function matrix [docs/COVERAGE.md](docs/COVERAGE.md) (105 entries, MuseScore 4.7.8, Windows 11). Details per entry there.

**Progress: 96 of 105 functions implemented, 5 partly, 4 not possible or deliberately not done** (108 tools, 110 with the opt-in script toolset; the tools added after the matrix was fixed, such as lead sheets, worksheets, click track or piano reduction, are listed in the table below and in [CHANGELOG.md](CHANGELOG.md)). Some implemented entries are marked *unverified* in the matrix.

| Area | Implemented | Not possible (plugin API) | Open / unverified |
|---|---|---|---|
| Read and analyse | score info, elements, parts, structure, statistics, harmony/lyrics, style, selection, instrument list, chord analysis from pitches (`analyze_harmony`), instrument range check with coloured copy (`check_instrument_ranges`), proofreading report (`proofread_score`: metadata, measure lengths, ranges, dynamics, articulation in parallel parts, voice leading, leaps, spelling, empty parts) | - | - |
| Notes and rhythm | notes, chords, rests, tuplets, voices, pitch/duration changes, delete, spelling, articulations (add and remove), beams over rests, tremolo, arpeggio, fermata, note heads, ties, slurs, grace notes, copy, transform (retrograde, invert, augment, diminish), merge/split voices, glissando and ghost-note parentheses (file tools `add_spanners`, `add_ghost_notes`), easier version of a score (`simplify_score`: rhythm grid, no ornaments, top note of chords, octaves into the instrument range) | - | copy skips formatting, slurs and ties; copying tuplets, articulations and tempo is *unverified* live |
| Measures and form | append/insert measures, time/key signature, repeats, rehearsal marks, segno/coda/D.C./D.S., breaks, stretch, pickup, multi-measure rests, sections, frames, voltas (file tool `add_spanners`), delete measures and barlines (file tools `delete_measures`, `set_barlines`), tempo mark (file tool `set_tempo`), measures per system, select measures, collapse repeated passages into repeat signs (live), bar-repeat signs (`add_measure_repeats`, also found automatically), bar numbers in playing order incl. repeats, voltas and D.C./D.S. (`number_bars_as_played`), closing notes and section lists in text frames (`add_text_frame`) | - | - |
| Instruments and parts | add, remove, rename and reorder instruments (live, MuseScore 4.7), clef, hide staff, volume/pan/sound (MIDI program), keep only chosen parts (file tool `keep_parts`), concert pitch and written spelling, export parts, single instruments as their own sheet (`export_instruments`) | staff lines/tab, mute switch, brackets | order/rename/remove verified on 4.7.8 only |
| Text and markings | chord symbols, lyrics (also as text with automatic syllable splitting, German/English: `add_lyrics`), chord symbols from recognised harmony (`live_apply_harmony`), chord symbols for capo, transposed, as Nashville numbers or roman numerals (`convert_chord_symbols`), staff/system text, dynamics, hairpins (file tool `add_spanners`), fingering, bowing, metadata (also in files: `set_metadata`), colour/highlight elements (live), boxed labels (`live_add_label`), remove annotations | guitar fret diagrams | - |
| Layout and style | read/write style (page, margins, fonts, spacing) | - | - |
| Files and export | PDF, PNG, SVG, MusicXML, MIDI, audio export, rehearsal mixes for choirs and ensembles (`export_rehearsal_tracks`: each part louder, left out or alone, optionally panned), import, batch, transpose (by interval, key, or for a transposing instrument: `transpose_for_instrument`), backups of removed instruments (`list_backups`, `restore_backup`), new score from MuseScore templates or ABC notation (`create_score_from_abc`), drum charts, lead sheet from a full score (`create_lead_sheet`), songbook PDF with contents and page numbers (`create_songbook`), music theory worksheets with solution sheet (`create_exercise_sheet`: note names, intervals, triads and inversions, key signatures, scales up and down, modes, rhythm, triplets, transposition), lyrics as text (`export_lyrics`), chord list (`list_chords`), difficulty estimate (`analyze_difficulty`), comparison of two versions (`compare_scores`), click track as WAV (`export_click_track`), piano reduction of a choir (`create_piano_reduction`), functional harmony with roman numerals and cadences (`analyze_functions`), voice-leading check (`check_voice_leading`), export as ABC or LilyPond text (`export_notation`; LilyPond not compiled in the tests), six ready-made MCP prompts for typical workflows, Guitar Pro import (gp5/gp/gpx checked), undo/redo | write MSCZ without MuseScore (deliberately not done) | Guitar Pro bends are lost on import |
| Other | opt-in script execution, development hot reload | playback (deliberately not done) | enabling the plugin in MuseScore is manual (`install_live_plugin` copies the file); live plugin on macOS (the file backend runs in CI); the file backend was also run with MuseScore 4.6.5 on Linux (42 tests, 4.6 lists chord notes without pitches) live tools and MuseScore 4.6.5 otherwise untested |

## Examples

All images are produced by the server itself (file backend, exported with MuseScore); the script is [docs/images/make_images.py](docs/images/make_images.py).

| `create_score`: melody, chord symbols, lyrics, tempo and key change | `transpose_score`: the same score a major second up |
|---|---|
| ![create_score](docs/images/create_score.png) | ![transpose](docs/images/transpose.png) |

| `create_drum_chart`: rock groove from a step pattern | `create_score_from_template`: String Quartet template |
|---|---|
| ![drum chart](docs/images/drum_chart.png) | ![template](docs/images/template.png) |

| `add_spanners`: hairpins (crescendo, diminuendo) and 1st/2nd endings written into a copy of the score |
|---|
| ![add_spanners](docs/images/add_spanners.png) |

| `add_spanners` (glissandi), `add_ghost_notes`, `set_barlines` (double, dashed, final) and `delete_measures` (measure 4 removed) |
|---|
| ![file edits](docs/images/file_edits.png) |

### Live backend (screenshots of the open score in MuseScore 4.7.8)

The same scene each time: an AI assistant writes into the open score through the plugin. Source: [tests/live_*_gui_check.py](tests).

| `live_write_measure`, `live_set_chord_symbols`, `live_set_lyrics`, `live_add_markings`, `live_add_articulations` | `live_transform_measures`: retrograde of measures 1-4 written to measures 5-8 |
|---|---|
| ![live edit](docs/images/live_edit.jpg) | ![live transform](docs/images/live_transform.jpg) |

| `live_add_instrument` + `live_write_measure`: B-flat clarinet, written pitch (concert pitch C E G E shows as D F# A F#) |
|---|
| ![transposing instrument](docs/images/live_transposing.jpg) |

## Known limits

Developed and checked against MuseScore 4.7.8. Glissandi: not possible on the open score (plugin API), but the file tool `add_spanners` writes them into a copy (since 0.22.0, checked on 4.7.8 incl. chord notes and triplets). The file tools `add_spanners`, `add_ghost_notes`, `set_barlines` and `delete_measures` write them (and voltas, hairpins, ghost-note parentheses, barlines, deleting measures) into a copy of the score without MuseScore running. With MuseScore 4.7.8 the live tools `live_add_spanners`, `live_set_barlines`, `live_set_ghost_notes`, `live_delete_measures` (needs MuseScore's window to be active) and `live_remove_instrument`/`live_rename_instrument`/`live_move_instrument` do the same on the open score. Further live tools: `live_color_range`, `live_set_measures_per_system`, `live_select_measures`, `live_collapse_repeat`, and `live_set_part` also sets the sound (MIDI program); file tools `set_metadata`, `set_tempo`, `keep_parts`, `list_instruments`, `analyze_harmony` (chord names from pitches), `export_instruments` (single instruments as their own sheet), `add_text_frame` (closing notes, section list), `number_bars_as_played`, `add_measure_repeats` (bar-repeat signs); live `live_remove_articulations`, `live_add_label`; live `live_beam_over_rests`; live `live_apply_notation_rules` (beams per beat group by time signature, stems up/down for two voices; `live_write_measure` does this by default, `notation_rules: false` switches it off). Not possible through the plugin API (4.7.8): brackets, guitar fret-diagram dots, staff line count (unclear); see [docs/LIMITS.md](docs/LIMITS.md) (German). Ties, slurs, grace notes and frames work from 4.7.8 on (not in 4.6.5).

## Star history

<a href="https://star-history.com/#JakobThiessen/MuseScore_MCP_Server&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=JakobThiessen/MuseScore_MCP_Server&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=JakobThiessen/MuseScore_MCP_Server&type=Date" />
    <img alt="Star history chart" src="https://api.star-history.com/svg?repos=JakobThiessen/MuseScore_MCP_Server&type=Date" />
  </picture>
</a>
