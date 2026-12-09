# Vertraege Phasen 1 und 2 (Datei-Backend: lesen, exportieren, bearbeiten)

Stand: 2026-12-09, Paket `musescore-mcp-server` 0.2.0, getestet mit MuseScore 4.6.5 (Windows). Tools und Schemas sind englisch (E4).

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
| `transpose_score` | Ganze Partitur transponieren und in eine **neue** Datei schreiben. Modus `key` (`target_key` -7..7, Richtung up/down/closest), `interval` (`P1`..`P8`, z. B. `M2`, `m3`, `P5`; up/down), `diatonic` (`steps` 1..8); Optionen Tonart/Akkordnamen mittransponieren, Doppelvorzeichen | `--score-transpose` (JSON, Base64-MSCZ) |
| `extract_parts` | Jeden Part als eigene Datei (`<score> - <part>.<format>`) in ein Verzeichnis schreiben; vorher auf Namenskonflikte geprueft | `--score-parts` |
| `batch_export` | Mehrere Konvertierungen nacheinander (auch Import: `.musicxml`/`.mid`/`.gp*` nach `.mscz`); Ergebnis je Eintrag, Abbruch beim ersten Fehler oder `continue_on_error` | `-o` je Eintrag |
| `create_score` | Neue Partitur aus strukturierter Beschreibung (Titel, Komponist, Tonart, Taktart, Tempo, Parts mit Takten aus Noten/Akkorden/Pausen/Liedtext/Akkordsymbolen); jede Taktlaenge wird gegen die Taktart geprueft | erzeugt MusicXML, dann `-o` |

## Fehler

Fehler kommen als MCP-Tool-Fehler (`isError`) mit Text `code: Nachricht {Details}`:
`invalid_arguments` (bei `create_score` mit Position, z. B. `parts[0].measures[2][1]`), `measure_length_mismatch`, `file_not_found`, `unsupported_format`, `file_exists`, `musescore_not_found`, `musescore_failed` (Exit-Code und stderr-Ende), `elements_parse_failed`, `timeout`.
Schemaverletzungen (z. B. `limit=0`) lehnt das MCP-SDK vor dem Aufruf ab.

## Schreibregeln (Export)

Ausgabe in einem Temp-Ordner erzeugen, dann verschieben; bestehende Ziele nur mit `overwrite=true`; Quelle und Ausgabe muessen verschieden sein; bei Fehler bleiben keine Teildateien zurueck (getestet).
Nach `timeout` kann der Export fertig sein: nicht blind wiederholen. Mehrseitiges PNG/SVG: `<name>-<seite>.<ext>`.

## Umgebung

`MUSESCORE_EXE` (Pfad zur Programmdatei), `MUSESCORE_MCP_TIMEOUT_SECONDS` (Standard 120). Ohne Konfiguration sucht der Server `Program Files\MuseScore 4`, macOS-App und `PATH`.

## Intervalltabelle (`transpose_score`, Modus `interval`)

MuseScore erwartet einen Index der eigenen Intervallliste; der Server uebersetzt die Namen (`P1, A1, d2, m2, M2, A2, d3, m3, M3, A3, d4, P4, A4, d5, P5, A5, d6, m6, M6, A6, d7, m7, M7, A7, d8, P8` = 0..25).
Per Test gegen echte Transpositionen belegt: M2, m3, M3, P5 (auf und ab) und P8; die uebrigen Namen folgen der Reihenfolge, sind **einzeln nicht getestet**.

## Bekannte Grenzen

- Bearbeiten betrifft nur ganze Dateien (Transponieren, Parts, Erzeugen); einzelne Noten in einer vorhandenen Partitur zu aendern ist nicht moeglich (Live-Backend, S2-S4 offen).
- **Akkorde:** `--score-elements` meldet die Noten eines mehrstimmigen Akkords nur als ein `Chord`-Element ohne Tonhoehen (`name` null); die einzelnen Noten erscheinen nicht als `Note`. (Befund MuseScore 4.6.5, im Test belegt.)
- `create_score`: eine Stimme pro Part und ein System von Noten (keine Bindebogen, Vorschlagsnoten, Mehrstimmigkeit, Dynamik); Akkordsymbole nur mit den Endungen m, 7, maj7, m7, dim, aug, sus4, sus2.
- `list_elements`: Enthaelt ein Elementtext ein doppeltes Anfuehrungszeichen, schlaegt das Parsen fehl (`elements_parse_failed`), weil MuseScore ungueltiges JSON liefert.
- Nur unter Windows mit 4.6.5 getestet; Linux/macOS-Suche der Programmdatei ungeprueft.
