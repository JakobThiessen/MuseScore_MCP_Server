# MuseScore MCP Server

<p align="center">
  <a href="https://paypal.me/jthiessen80"><img src="https://img.shields.io/badge/PayPal-Donate-blue?style=for-the-badge&logo=paypal" alt="PayPal"></a>
  <a href="https://x.com/JakobThiessen"><img src="https://img.shields.io/badge/X-Follow-000000?style=for-the-badge&logo=x&logoColor=white" alt="X"></a>
  <a href="https://www.linkedin.com/in/jakob-thie%C3%9Fen-06369038a"><img src="https://img.shields.io/badge/LinkedIn-Profile-blue?style=for-the-badge" alt="LinkedIn"></a>
  <a href="#status"><img src="https://img.shields.io/badge/status-beta-yellow?style=for-the-badge" alt="Status: beta"></a>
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
  <a href="#status"><img src="https://img.shields.io/badge/Windows-tested-0078D6?style=for-the-badge&logo=windows&logoColor=white" alt="Windows"></a>
  <a href="#install"><img src="https://img.shields.io/badge/Linux-package%20tested%20(WSL2)-FCC624?style=for-the-badge&logo=linux&logoColor=black" alt="Linux"></a>
</p>

**English** | [Deutsch](README.de.md)

An MCP server that gives AI assistants (e.g. Claude) structured access to [MuseScore Studio](https://musescore.org): reading, analysing, converting **and** editing scores, with tested tools instead of free-form code.

## Status

**Phases 1-4 implemented (2026-12-09, version 0.19.0):** new: an optional development loader plugin (`plugin_dev/`, hot reload of the live plugin without restarting MuseScore, server env `MUSESCORE_MCP_DEV_RELOAD=1`, development only); live tools add ties, slurs and grace notes and insert frames (MuseScore 4.7.8 only; the other earlier limits were re-checked, see docs/LIMITS.md); live tools mark song sections, hide/show staves, reverse/invert/augment/diminish passages and merge/split voices; file tools `score_structure` (repeats, voltas, segno/coda, tempo, key/time per measure) and `find_repeated_measures` (identical measures, repeated blocks); live tools add segno/coda/To Coda/Fine/D.C./D.S. marks, remove or move chord symbols, dynamics and texts, and add up/down bow and harmonic marks (53 tools; 55 with the script toolset). Hairpins and deleting measures are not possible in the plugin API (see docs/LIMITS.md). Developed and checked against MuseScore 4.7.8 from here on. Before that: the live backend now also appends/clears measures, inserts measures, sets repeat barlines, adds instruments, writes tuplets, articulations/fermatas and clef changes, respells accidentals, writes voices 2-4, reads/sets style and page layout, formats notes (color, head, stem), adds tremolos and arpeggios, copies measures, sets line/page breaks, measure width and part volume/visibility, fingerings and measure numbering, sets tempo, dynamics, text, rehearsal marks, time signatures, metadata and pitches (no ties/slurs: the plugin API cannot create them reliably), reads the selection and redoes (42 tools; 44 with the script toolset). Earlier note: the live backend also sets lyrics, chord symbols and key signatures (17 tools; 19 with the script toolset). Earlier note: an opt-in `script` toolset (`MUSESCORE_MCP_TOOLSETS=core,script`) adds two free-form tools, `live_run_script` and `run_musescore_cli` (19 tools then; **no sandbox**, off by default and not even listed unless enabled).

**Phases 1-3 (version 0.3.0):** the live backend (plugin in the open MuseScore: `live_status`, `live_info`, `live_read`, `live_write_measure`, `live_undo`; 14 tools in total) was tested end to end on MuseScore 4.6.5.

**Phases 1-2 (version 0.2.0, tag v0.2.0):** the file backend reads score info and elements, exports and imports scores, transposes (key, interval, diatonic), extracts parts, converts in batches and creates scores from a structured specification (9 tools: `get_capabilities`, `score_info`, `list_elements`, `export_score`, `list_scores`, `transpose_score`, `extract_parts`, `batch_export`, `create_score`). Editing single notes of an existing score needs the live backend, which is unverified. Architecture decisions E1-E7 are confirmed (see below).
Reference system: MuseScore Studio 4.7.8 on Windows 11. Everything marked *unverified* in the documents has not been run yet.

## Goal

"All-encompassing" instead of basics only: the four existing MuseScore MCP servers offer between 5 and 73 tools and each uses a single approach (file/CLI **or** live plugin).
This project plans both in one tool layer, with a function matrix of about 105 entries (an estimated 110-140 bundled tools, up to roughly 170-200 when split finely), verified step by step.

## Architecture (decided)

- **Hybrid, two backends behind one tool layer:** a *file backend* (MuseScore command line, headless, reproducible: info, export, transpose, parts, conversion) first, then a *live backend* (plugin in the running MuseScore: read and edit the open score, undo) after a feasibility spike.
- **Structured tools are the normal mode** (typed arguments, explicit references measure/beat/staff/voice, structured errors). Script execution exists only as an opt-in toolset `script`, is not part of normal operation or acceptance, and claims no sandbox.
- **Toolsets from the start** (`core`, read, edit, layout, convert, ...) so the tool list does not overload the assistant's context. `get_capabilities` reports which backends are available.
- Targets MuseScore **4.6.5 and 4.7.x**; MuseScore 3 is out of scope. Tools and schemas are English, project documents are German, READMEs are bilingual.
- User files are never modified in place: work happens on copies, output is atomic.

## Phases

| Phase | Content |
|---|---|
| P0 | Feasibility spikes S1-S5 (CLI batch, plugin WebSocket, writing notes, plugin start, MusicXML round trip) |
| P1 | File backend, read-only: capabilities, score info, elements, export (**done**, see docs/CONTRACTS.md) |
| P2 | File backend, editing: transpose, parts, import, batch, generation (**done** for whole files, see docs/CONTRACTS.md) |
| P3 | Live backend (if the spikes pass): connect, read, write notes/measures/text with undo |
| P4 | Opt-in script toolset |

## Install

Needs Python 3.10+ and MuseScore Studio 4.x (tested with 4.7.8 on Windows 11; set `MUSESCORE_EXE` if it is not in the default folder).

1. Download the wheel from the [latest release](https://github.com/JakobThiessen/MuseScore_MCP_Server/releases/latest) and install it: `pip install musescore_mcp_server-<version>-py3-none-any.whl`
2. Register the server with your MCP client, e.g. Claude Desktop (`claude_desktop_config.json`): `{"mcpServers": {"musescore": {"command": "musescore-mcp"}}}`
3. Optional, for editing the open score: copy `musescore_mcp_live.qml` (in the release's plugin zip) to `Documents\MuseScore4\Plugins\musescore_mcp_live\`, enable it under Plug-ins > Manage plug-ins, open a score and start it once per MuseScore session (Plug-ins > Composing/arranging tools > MuseScore MCP Live). MuseScore commands such as ties need the main window in front: click the Score tab and a note after starting the plugin.

Linux: the Python package (install, tool list over stdio, unit tests) was checked in WSL2 / Ubuntu 24.04 without MuseScore; MuseScore functions themselves are only tested on Windows.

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
- [docs/COVERAGE.md](docs/COVERAGE.md): function matrix (105 rows) with competitor comparison and tool-count estimate
- [docs/CONTRACTS.md](docs/CONTRACTS.md), [docs/SPIKES.md](docs/SPIKES.md): tool contracts and spike results
- [docs/PUBLISHING.md](docs/PUBLISHING.md): publication and reach (draft, nothing published)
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

**Progress: 87 of 105 functions implemented, 13 partly, 5 not possible or deliberately not done** (56 tools, 58 with the opt-in script toolset). Some implemented entries are marked *unverified* in the matrix.

| Area | Implemented | Not possible (plugin API) | Open / unverified |
|---|---|---|---|
| Read and analyse | score info, elements, parts, structure, statistics, harmony/lyrics, style, selection | - | - |
| Notes and rhythm | notes, chords, rests, tuplets, voices, pitch/duration changes, delete, spelling, articulations, tremolo, arpeggio, fermata, note heads, ties, slurs, grace notes, copy, transform (retrograde, invert, augment, diminish), merge/split voices | glissando, ghost-note parentheses | ghost notes (cross note head only), beaming not checked visually, copy handles notes only |
| Measures and form | append/insert measures, time/key signature, repeats, rehearsal marks, segno/coda/D.C./D.S., breaks, stretch, pickup, multi-measure rests, sections, frames | delete measures, voltas, double/final barlines | tempo of existing files only live |
| Instruments and parts | add instrument, clef, hide staff, volume/pan, concert pitch and written spelling, export parts | remove instrument, staff lines/tab, mute/solo, order and brackets, rename parts | - |
| Text and markings | chord symbols, lyrics, staff/system text, dynamics, fingering, bowing, metadata, remove annotations | hairpins, guitar fret diagrams | - |
| Layout and style | read/write style (page, margins, fonts, spacing) | - | - |
| Files and export | PDF, PNG, SVG, MusicXML, MIDI, audio export, import, batch, transpose, new score from MuseScore templates, drum charts, undo/redo | write MSCZ without MuseScore (deliberately not done) | Guitar Pro import |
| Other | opt-in script execution, development hot reload | playback (deliberately not done) | installing the plugin is manual; Linux/macOS and MuseScore 4.6.5 untested |

## Examples

All images are produced by the server itself (file backend, exported with MuseScore); the script is [docs/images/make_images.py](docs/images/make_images.py).

| `create_score`: melody, chord symbols, lyrics, tempo and key change | `transpose_score`: the same score a major second up |
|---|---|
| ![create_score](docs/images/create_score.png) | ![transpose](docs/images/transpose.png) |

| `create_drum_chart`: rock groove from a step pattern | `create_score_from_template`: String Quartet template |
|---|---|
| ![drum chart](docs/images/drum_chart.png) | ![template](docs/images/template.png) |

## Known limits

Developed and checked against MuseScore 4.7.8. Not possible through the plugin API (4.7.8): glissandi, voltas, hairpins, deleting measures, instrument order/brackets, guitar fret-diagram dots, staff line count, renaming parts; see [docs/LIMITS.md](docs/LIMITS.md) (German). Ties, slurs, grace notes and frames work from 4.7.8 on (not in 4.6.5).
