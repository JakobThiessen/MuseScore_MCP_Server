# Vertraege Phase 1 (Datei-Backend, lesend und Export)

Stand: 2026-12-09, Paket `musescore-mcp-server` 0.1.0, getestet mit MuseScore 4.6.5 (Windows). Tools und Schemas sind englisch (E4).

## Referenzmodell

`measure`, `staff`, `voice` sind **1-basiert**; `beat` ist die 0-basierte Position im Takt, wie MuseScore sie meldet. Pfade muessen absolut sein. Quelldateien werden nie veraendert (per Test mit Hash geprueft).

## Tools

| Tool | Zweck | MuseScore-Aufruf |
|---|---|---|
| `get_capabilities` | Serverversion, MuseScore-Pfad/Version, Backends (`file` true/false, `live` false), Formate, Limits | `--long-version` |
| `score_info` | Metadaten: Titel, Komponist, Takte, Seiten, Teile, Tonart, Taktart, Tempo, Dauer, Quellversion | `--score-meta` |
| `list_elements` | Elemente (`Note`, `Rest`, `Harmony`, `Lyrics`, `KeySig`, ...) mit Position; Filter Typ, Part, Taktbereich, Staff, Voice; Paging (max. 2000), Zaehler je Typ | `--score-elements` (JSON wird repariert, siehe SPIKES.md) |
| `export_score` | Export nach pdf, png, svg, musicxml, mxl, mid, mp3, wav, flac, ogg, mscz, mscx; Aufloesung/Trim (png/svg), Bitrate (mp3), Parts (pdf) | `-o` |
| `list_scores` | `.mscz`/`.mscx` in einem Ordner (liest die Dateien nicht) | - |

## Fehler

Fehler kommen als MCP-Tool-Fehler (`isError`) mit Text `code: Nachricht {Details}`:
`invalid_arguments`, `file_not_found`, `unsupported_format`, `file_exists`, `musescore_not_found`, `musescore_failed` (Exit-Code und stderr-Ende), `elements_parse_failed`, `timeout`.
Schemaverletzungen (z. B. `limit=0`) lehnt das MCP-SDK vor dem Aufruf ab.

## Schreibregeln (Export)

Ausgabe in einem Temp-Ordner erzeugen, dann verschieben; bestehende Ziele nur mit `overwrite=true`; Quelle und Ausgabe muessen verschieden sein; bei Fehler bleiben keine Teildateien zurueck (getestet).
Nach `timeout` kann der Export fertig sein: nicht blind wiederholen. Mehrseitiges PNG/SVG: `<name>-<seite>.<ext>`.

## Umgebung

`MUSESCORE_EXE` (Pfad zur Programmdatei), `MUSESCORE_MCP_TIMEOUT_SECONDS` (Standard 120). Ohne Konfiguration sucht der Server `Program Files\MuseScore 4`, macOS-App und `PATH`.

## Bekannte Grenzen

- Nur lesend und Export; kein Bearbeiten (kommt mit Live-Backend/Phase 2).
- `list_elements`: Enthaelt ein Elementtext ein doppeltes Anfuehrungszeichen, schlaegt das Parsen fehl (`elements_parse_failed`), weil MuseScore ungueltiges JSON liefert.
- Nur unter Windows mit 4.6.5 getestet; Linux/macOS-Suche der Programmdatei ungeprueft.
