# MuseScore MCP Server

<p align="center">
  <a href="https://x.com/JakobThiessen"><img src="https://img.shields.io/badge/X-Follow-000000?style=for-the-badge&logo=x&logoColor=white" alt="X"></a>
  <a href="https://www.linkedin.com/in/jakob-thie%C3%9Fen-06369038a"><img src="https://img.shields.io/badge/LinkedIn-Profile-blue?style=for-the-badge" alt="LinkedIn"></a>
  <a href="#umsetzungsstand"><img src="https://img.shields.io/badge/status-beta-yellow?style=for-the-badge" alt="Status: beta"></a>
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
  <a href="#umsetzungsstand"><img src="https://img.shields.io/badge/Windows-getestet-0078D6?style=for-the-badge&logo=windows&logoColor=white" alt="Windows"></a>
  <a href="https://github.com/JakobThiessen/MuseScore_MCP_Server/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/JakobThiessen/MuseScore_MCP_Server/ci.yml?branch=main&style=for-the-badge&label=CI%20(Win%20%7C%20Linux%20%7C%20macOS)" alt="CI"></a>
  <a href="#installation"><img src="https://img.shields.io/badge/Linux-tested%20(WSL2)-FCC624?style=for-the-badge&logo=linux&logoColor=black" alt="Linux"></a>
</p>

[English](README.md) | **Deutsch**

Ein MCP-Server, der KI-Assistenten (z. B. Claude) strukturierten Zugriff auf [MuseScore Studio](https://musescore.org) gibt: Partituren lesen, analysieren, konvertieren **und** bearbeiten, mit getesteten Werkzeugen statt freiem Code.

## Ziel

"Allumfassend" statt nur Grundfunktionen: Die vier anderen betrachteten MuseScore-MCP-Server bieten zwischen 5 und 73 Werkzeuge und nutzen jeweils nur einen Ansatz (Datei/CLI **oder** Live-Plugin). Dieses Projekt verbindet beides in einer Tool-Schicht: 108 Tools (110 mit dem opt-in Skript-Toolset; 58 davon arbeiten an der offenen Partitur, 50 an Dateien, dazu 6 fertige Prompts), schrittweise geprueft gegen eine Funktionsmatrix mit 105 Eintraegen ([Stand](#umsetzungsstand)).

## Was man damit machen kann

Typische Auftraege an einen Assistenten mit diesem Server:

- **Lesen und pruefen:** "Was steht in dieser Partitur?", Lektorats-Bericht, Instrumente ausserhalb ihres Tonumfangs, Schwierigkeit je Stimme, Akkordliste, Liedtext als Text, was sich zwischen zwei Fassungen geaendert hat.
- **Schreiben und arrangieren:** neue Partituren aus ABC-Notation oder Vorlagen, Noten, Akkorde, Liedtext mit automatischer Silbentrennung, Transponieren, einfachere Fassung, Lead-Sheet, Klavierauszug eines Chors.
- **Ueben und unterrichten:** Uebe-Mixe je Stimme, Klickspur, Uebungsblaetter Musiktheorie mit Loesungsblatt (Intervalle, Dreiklaenge, Tonleitern, Kirchentonarten, Rhythmus, Transposition).
- **Offene Partitur bearbeiten:** mit dem optionalen Live-Plugin aendern sich Noten, Zeichen, Layout und Instrumente im laufenden MuseScore (Undo funktioniert).

### Prompts

Sechs fertige Prompts (MCP-Prompts, in Clients als Slash-Befehle oder Prompt-Menue sichtbar). Jeder gibt dem Assistenten eine feste Reihenfolge von Werkzeugen vor, arbeitet an Kopien und endet mit einem Bericht, was nicht geprueft wurde.

| Prompt | Argumente | Was er macht |
|---|---|---|
| `prepare_rehearsal` | `path`, optional `voices` | Korrekturlauf und Ambitus-Pruefung, Schwierigkeit je Stimme, Uebe-Mixe je Stimme, Liedtext, Akkordliste, Klickspur |
| `review_score` | `path` | Korrekturlauf, Ambitus, Stimmfuehrung, Funktionsanalyse und Schwierigkeit als ein Bericht nach Takten |
| `simplify_and_reduce` | `path`, optional `goal` | leichtere oder reduzierte Fassung in neuer Datei, mit Vergleich zum Original |
| `lead_sheet_workflow` | `path` | Akkordsymbole (vorhanden oder analysiert), Leadsheet, optional Umschreibung der Akkordschreibweise (z. B. H/B) |
| `compose_from_idea` | `idea` | neue Partitur aus einer Beschreibung ueber ABC, danach Pruefungen und ggf. Liedtext |
| `edit_live` | `task` | offene Partitur schrittweise aendern: Status, lesen, schreiben, zurueckkontrollieren, bei Bedarf Rueckgaengig |

Die Prompts sind Texte, die dem Assistenten sagen, welche Werkzeuge er nutzen soll; getestet ist ihre Registrierung, wie gut ein Assistent ihnen folgt, haengt vom Assistenten ab.

### Beispielanfragen

Formulierungen, die in einem Chat mit angebundenem Server gut funktionieren (Pfade sind Beispiele):

- "Pruefe `D:\Noten\Messe.mscz`: Liedtext, Ambitus, Quint- und Oktavparallelen. Bericht nach Takten." (`review_score`)
- "Mach Uebe-Mixe fuer die Tenoere dieses Chorsatzes und eine Klickspur im notierten Tempo." (`prepare_rehearsal` mit `voices`)
- "Schreib eine viertaktige Melodie in d-Moll im 3/4-Takt und setze Akkordsymbole dazu." (`compose_from_idea`)
- "Mach einen Klavierauszug des Chorsatzes und sag mir, was du weggelassen hast." (`simplify_and_reduce`)
- "Kopiere in der offenen Partitur die Takte 1-4 nach 9-12 und transponiere sie eine Quarte hoch." (`edit_live`)
- "Gib die Partitur als ABC aus, damit ich sie in einen Editor einfuegen kann." (`export_notation`)
- "Welche Akkorde und Kadenzen kommen in diesem Choral vor?" (`analyze_functions`)

## Architektur

- **Hybrid, zwei Backends hinter einer Tool-Schicht:** ein *Datei-Backend* (MuseScore-Kommandozeile, headless, reproduzierbar: Info, Export, Transponieren, Parts, Konvertierung, Generierung) und ein *Live-Backend* (Plugin im laufenden MuseScore: offene Partitur lesen und bearbeiten, Undo).
- **Strukturierte Tools sind der Normalbetrieb** (typisierte Argumente, eindeutige Referenzen Takt/Beat/Staff/Voice, strukturierte Fehler). Skriptausfuehrung gibt es nur als opt-in Toolset `script`, sie gehoert nicht zum Normalbetrieb und behauptet keine Sandbox.
- **Toolsets** (`core`, `script`) halten die Toolliste klein; `get_capabilities` meldet, welche Backends verfuegbar sind.
- Entwickelt und getestet mit MuseScore **4.7.8**; 4.6.5 ist ungeprueft (einige Live-Funktionen brauchen 4.7.x); MuseScore 3 ist ausgeschlossen. Tools und Schemas sind englisch, Projektdokumente deutsch, READMEs zweisprachig.
- Benutzerdateien werden nie direkt veraendert: Arbeit auf Kopien, atomare Ausgabe.

## Phasen

| Phase | Inhalt | Stand |
|---|---|---|
| P0 | Machbarkeits-Spikes S1-S5 (CLI-Batch, Plugin-Bruecke, Noten schreiben, Plugin-Start, MusicXML-Rundlauf) | erledigt ([docs/SPIKES.md](docs/SPIKES.md)) |
| P1 | Datei-Backend lesend: Faehigkeiten, Score-Info, Elemente, Export | erledigt |
| P2 | Datei-Backend aendernd: Transponieren, Parts, Import, Batch, Generierung, Vorlagen, Schlagzeug-Charts | erledigt |
| P3 | Live-Backend: Verbinden, Lesen, Noten/Takte/Text mit Undo schreiben, Layout, Stil | erledigt (Beta) |
| P4 | Opt-in Skript-Toolset | erledigt |

## Installation

Voraussetzung: Python 3.10+ und MuseScore Studio 4.x (getestet mit 4.7.8 unter Windows 11; `MUSESCORE_EXE` setzen, wenn es nicht im Standardordner liegt).

1. Das Wheel aus dem [neuesten Release](https://github.com/JakobThiessen/MuseScore_MCP_Server/releases/latest) laden und installieren: `pip install musescore_mcp_server-<version>-py3-none-any.whl`
2. Den Server im MCP-Client eintragen, z. B. Claude Desktop (`claude_desktop_config.json`): `{"mcpServers": {"musescore": {"command": "musescore-mcp"}}}`
3. Optional, zum Bearbeiten der offenen Partitur: `musescore_mcp_live.qml` (im Plugin-Zip des Releases) nach `Documents\MuseScore4\Plugins\musescore_mcp_live\` kopieren, unter Plug-ins > Plug-ins verwalten aktivieren, eine Partitur oeffnen und einmal je MuseScore-Sitzung starten (Plug-ins > Kompositions-/Arrangierwerkzeuge > MuseScore MCP Live). MuseScore-Befehle wie Haltebogen brauchen das Hauptfenster im Vordergrund: nach dem Start den Reiter Partitur und eine Note anklicken.

Linux: das Python-Paket und das Datei-Backend (Integrations-, Editier-, Schlagzeug- und Vorlagentests mit dem offiziellen MuseScore-4.7.8-AppImage, headless mit `QT_QPA_PLATFORM=offscreen`, `MUSESCORE_EXE` setzen) wurden in WSL2 / Ubuntu 24.04 geprueft. Das Live-Plugin wurde ebenfalls unter Linux geprueft (gleiches AppImage unter Xvfb: Plugin im Plugin-Manager aktiviert, per Tastenkuerzel gestartet; Lesen, Schreiben, Akkordsymbol und Tonart funktionierten). macOS: das Datei-Backend laeuft in GitHub Actions (CI bei jeder Code-Aenderung: Windows, Linux und macOS mit MuseScore 4.7.8, alle Tests); das Live-Plugin unter macOS ist ungeprueft.

Das Live-Backend ist **Beta**: was die Plugin-API nicht kann, steht in [docs/LIMITS.md](docs/LIMITS.md).

## Start aus dem Quellcode (Entwicklung)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\python.exe -m musescore_mcp.server   # stdio-MCP-Server; braucht MuseScore Studio 4.x (oder MUSESCORE_EXE setzen)
.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_*.py"
.venv\Scripts\python.exe -B tests\mcp_smoke.py
```

## Dokumente

- [docs/RESEARCH.md](docs/RESEARCH.md): Schnittstellen (CLI, Plugin-API, Extensions, Dateiformate), bestehende MCP-Server, offene Pruefpunkte
- [docs/CONCEPT.md](docs/CONCEPT.md): Architekturvarianten, Empfehlung, Phasen, Entscheidungen E1-E7
- [docs/COVERAGE.md](docs/COVERAGE.md): Funktionsmatrix (105 Zeilen) mit Konkurrenzvergleich und Status je Eintrag
- [docs/CONTRACTS.md](docs/CONTRACTS.md), [docs/SPIKES.md](docs/SPIKES.md): Tool-Vertraege und Spike-Ergebnisse
- [docs/PUBLISHING.md](docs/PUBLISHING.md): Veroeffentlichung und Reichweite (Entwurf; GitHub-Release erledigt, PyPI und Registries nicht)
- [memory.md](memory.md), [AGENTS.md](AGENTS.md), [CHANGELOG.md](CHANGELOG.md): Fortschritt, Projektregeln, Verlauf

## Verwandte Projekte

Bestehende MuseScore-MCP-Server wurden nur anhand ihrer oeffentlichen Beschreibungen bewertet (hier nicht gebaut oder getestet): [ghchen99/mcp-musescore](https://github.com/ghchen99/mcp-musescore),
[tskovlund/mcp-score](https://github.com/tskovlund/mcp-score), [strongbeen04/musescore-mcp](https://github.com/strongbeen04/musescore-mcp), [JordanSucher/musescore-mcp](https://github.com/JordanSucher/musescore-mcp).
Das Schwesterprojekt ist der [FreeCAD MCP Server](https://github.com/JakobThiessen/FreeCad_MCP_Server); dessen Arbeitsweise (stufenweise Abnahme, Tests ueber den echten MCP-Transport) uebernimmt dieses Projekt.

## Lizenz

[MIT](LICENSE). Umsetzungssprache: Python (MCP-SDK 2.x) fuer den Server; das optionale Live-Plugin in MuseScore ist QML/JavaScript, wie von MuseScore vorgegeben.

## Marken

Inoffizielles Community-Projekt, nicht mit MuseScore oder Muse Group verbunden oder von ihnen unterstuetzt; "MuseScore" ist eine Marke des Inhabers. MuseScore (GPL-3.0) wird als eigenstaendiges Programm benutzt und hier nicht mitgeliefert. Details: [docs/LICENSES.md](docs/LICENSES.md).

## Umsetzungsstand

Nach der Funktionsmatrix [docs/COVERAGE.md](docs/COVERAGE.md) (105 Eintraege, MuseScore 4.7.8, Windows 11). Einzelheiten je Eintrag dort.

**Stand: 96 von 105 Funktionen umgesetzt, 5 teilweise, 4 nicht moeglich oder bewusst nicht** (108 Tools, 110 mit dem Skript-Toolset; die nach der Festlegung der Matrix hinzugekommenen Tools wie Lead-Sheet, Uebungsblaetter, Klickspur oder Klavierauszug stehen in der Tabelle unten und im [CHANGELOG.md](CHANGELOG.md)). Einzelne umgesetzte Eintraege sind in der Matrix als *ungeprueft* markiert.

| Bereich | Umgesetzt | Nicht moeglich (Plugin-API) | Offen / ungeprueft |
|---|---|---|---|
| Lesen und Auswerten | Score-Info, Elemente, Parts, Struktur, Statistik, Harmonien/Liedtext, Stil, Auswahl, Instrumentenliste, Akkordanalyse aus Tonhoehen (`analyze_harmony`), Tonumfang je Instrument mit eingefaerbter Kopie (`check_instrument_ranges`), Lektorats-Bericht (`proofread_score`: Metadaten, Taktlaengen, Tonumfang, Dynamik, Artikulation in parallelen Stimmen, Stimmfuehrung, Spruenge, Schreibweise, leere Parts) | - | - |
| Noten und Rhythmus | Noten, Akkorde, Pausen, Triolen, Stimmen, Tonhoehe/Dauer aendern, Loeschen, Schreibweise, Artikulationen (setzen und entfernen), Balken ueber Pausen, Tremolo, Arpeggio, Fermate, Notenkoepfe, Halte-/Bindebogen, Vorschlagsnoten, Kopieren, Transformation (Krebs, Umkehrung, Augmentation, Diminution), Stimmen zusammenfuehren/trennen, Glissando und Klammern um Noten (Datei-Tools `add_spanners`, `add_ghost_notes`), vereinfachte Fassung (`simplify_score`: Rhythmusraster, ohne Verzierungen, oberster Akkordton, Oktaven in den Instrumentenumfang) | - | Kopieren ohne Formatierung, Binde- und Haltebogen; Kopieren von Triolen, Artikulationen und Tempo live *ungeprueft* |
| Takte und Form | Takte anhaengen/einfuegen, Taktart, Tonart, Wiederholungen, Probenziffern, Segno/Coda/D.C./D.S., Umbrueche, Stretch, Auftakt, Mehrtaktpausen, Sektionen, Rahmen, Voltas (Datei-Tool `add_spanners`), Takte loeschen und Taktstriche (Datei-Tools `delete_measures`, `set_barlines`), Tempozeichen (Datei-Tool `set_tempo`), Takte pro System, Takte markieren, gleiche Passagen zu Wiederholungszeichen zusammenfassen (live), Taktwiederholungszeichen (`add_measure_repeats`, auch automatisch gefunden), Taktnummern in Spielreihenfolge mit Wiederholungen, Voltas und D.C./D.S. (`number_bars_as_played`), Schlussnotiz und Abschnittsliste im Textrahmen (`add_text_frame`) | - | - |
| Instrumente und Parts | Instrument hinzufuegen, entfernen, umbenennen und umordnen (live, MuseScore 4.7), Schluessel, Staff ausblenden, Lautstaerke/Pan/Klang (MIDI-Programm), nur gewaehlte Parts behalten (Datei-Tool `keep_parts`), Konzertton und notierte Schreibweise, Parts exportieren, einzelne Instrumente als eigenes Notenblatt (`export_instruments`) | Stafflinien/Tab, Mute-Schalter, Klammern | Reihenfolge/Umbenennen/Entfernen nur auf 4.7.8 geprueft |
| Text und Zeichen | Akkordsymbole, Liedtext (auch als Text mit automatischer Silbentrennung, Deutsch/Englisch: `add_lyrics`), Akkordsymbole aus erkannten Harmonien (`live_apply_harmony`), Akkordsymbole fuer Kapo, transponiert, als Nashville-Zahlen oder roemische Stufen (`convert_chord_symbols`), Staff-/Systemtext, Dynamik, Hairpins (Datei-Tool `add_spanners`), Fingersatz, Bogenstriche, Metadaten (auch in Dateien: `set_metadata`), Elemente faerben/hervorheben (live), Beschriftungsfelder (`live_add_label`), Anmerkungen entfernen | Gitarrengriffbilder | - |
| Layout und Stil | Stil lesen/schreiben (Seite, Raender, Schriften, Abstaende) | - | - |
| Dateien und Export | PDF, PNG, SVG, MusicXML, MIDI, Audio, Uebe-Mixe fuer Choere und Ensembles (`export_rehearsal_tracks`: jede Stimme lauter, ohne sie oder allein, wahlweise im Panorama getrennt), Import, Stapel, Transponieren (auch fuer transponierende Instrumente: `transpose_for_instrument`), Sicherungen entfernter Instrumente (`list_backups`, `restore_backup`), neue Partitur aus MuseScore-Vorlagen oder ABC-Notation (`create_score_from_abc`), Schlagzeug-Charts, Lead-Sheet aus voller Partitur (`create_lead_sheet`), Songbook-PDF mit Inhaltsverzeichnis und Seitenzahlen (`create_songbook`), Uebungsblaetter Musiktheorie mit Loesungsblatt (`create_exercise_sheet`: Notennamen, Intervalle, Dreiklaenge und Umkehrungen, Tonarten, Tonleitern auf- und abwaerts, Kirchentonarten, Rhythmus, Triolen, Transposition), Liedtext als Text (`export_lyrics`), Akkordliste (`list_chords`), Schwierigkeitsschaetzung (`analyze_difficulty`), Vergleich zweier Fassungen (`compare_scores`), Klickspur als WAV (`export_click_track`), Klavierauszug eines Chors (`create_piano_reduction`), Funktionsharmonik mit Stufen und Kadenzen (`analyze_functions`), Stimmfuehrungspruefung (`check_voice_leading`), Export als ABC- oder LilyPond-Text (`export_notation`; LilyPond in den Tests nicht kompiliert), sechs fertige MCP-Prompts fuer typische Ablaeufe, Guitar-Pro-Import (gp5/gp/gpx geprueft), Undo/Redo | MSCZ ohne MuseScore schreiben (bewusst nicht) | Bends gehen beim Guitar-Pro-Import verloren |
| Sonstiges | Skriptausfuehrung (opt-in), Hot-Reload fuer die Entwicklung | Wiedergabe (bewusst nicht) | Aktivieren des Plugins in MuseScore manuell (`install_live_plugin` kopiert die Datei); Live-Plugin unter macOS (das Datei-Backend laeuft in der CI); das Datei-Backend lief zusaetzlich mit MuseScore 4.6.5 unter Linux (42 Tests, 4.6 listet Akkordnoten ohne Tonhoehe) Live-Tools und MuseScore 4.6.5 sonst ungeprueft |

## Beispiele

Alle Bilder erzeugt der Server selbst (Datei-Backend, Export mit MuseScore); das Skript ist [docs/images/make_images.py](docs/images/make_images.py).

| `create_score`: Melodie, Akkordsymbole, Liedtext, Tempo- und Tonartwechsel | `transpose_score`: dieselbe Partitur eine grosse Sekunde hoeher |
|---|---|
| ![create_score](docs/images/create_score.png) | ![transpose](docs/images/transpose.png) |

| `create_drum_chart`: Rock-Groove aus einem Step-Muster | `create_score_from_template`: Vorlage Streichquartett |
|---|---|
| ![Schlagzeug-Chart](docs/images/drum_chart.png) | ![Vorlage](docs/images/template.png) |

| `add_spanners`: Hairpins (Crescendo, Diminuendo) und 1./2. Volta in eine Kopie der Partitur geschrieben |
|---|
| ![add_spanners](docs/images/add_spanners.png) |

| `add_spanners` (Glissandi), `add_ghost_notes`, `set_barlines` (doppelt, gestrichelt, Schluss) und `delete_measures` (Takt 4 entfernt) |
|---|
| ![Dateibearbeitung](docs/images/file_edits.png) |

### Live-Backend (Screenshots der offenen Partitur in MuseScore 4.7.8)

Jeweils dieselbe Szene: ein KI-Assistent schreibt ueber das Plugin in die offene Partitur. Quelle: [tests/live_*_gui_check.py](tests).

| `live_write_measure`, `live_set_chord_symbols`, `live_set_lyrics`, `live_add_markings`, `live_add_articulations` | `live_transform_measures`: Krebs der Takte 1-4, geschrieben in die Takte 5-8 |
|---|---|
| ![Live-Bearbeitung](docs/images/live_edit.jpg) | ![Live-Transformation](docs/images/live_transform.jpg) |

| `live_add_instrument` + `live_write_measure`: Klarinette in B, notierte Tonhoehe (klingend C E G E steht als D Fis A Fis) |
|---|
| ![Transponierendes Instrument](docs/images/live_transposing.jpg) |

## Bekannte Grenzen

Entwickelt und geprueft mit MuseScore 4.7.8. Glissandi: an der offenen Partitur nicht moeglich (Plugin-API), das Datei-Tool `add_spanners` schreibt sie aber in eine Kopie (seit 0.22.0, auf 4.7.8 geprueft, auch Akkordnoten und Triolen). Die Datei-Tools `add_spanners`, `add_ghost_notes`, `set_barlines` und `delete_measures` schreiben sie (und Voltas, Hairpins, Klammern um Noten, Taktstriche, Takte loeschen) ohne laufendes MuseScore in eine Kopie der Partitur. Mit MuseScore 4.7.8 erledigen die Live-Tools `live_add_spanners`, `live_set_barlines`, `live_set_ghost_notes`, `live_delete_measures` (MuseScore-Fenster muss aktiv sein) und `live_remove_instrument`/`live_rename_instrument`/`live_move_instrument` dasselbe an der offenen Partitur. Weitere Live-Tools: `live_color_range`, `live_set_measures_per_system`, `live_select_measures`, `live_collapse_repeat`; `live_set_part` setzt auch den Klang (MIDI-Programm); Datei-Tools `set_metadata`, `set_tempo`, `keep_parts`, `list_instruments`, `analyze_harmony` (Akkordnamen aus Tonhoehen), `export_instruments` (einzelne Instrumente als eigenes Notenblatt), `add_text_frame` (Schlussnotiz, Abschnittsliste), `number_bars_as_played`, `add_measure_repeats` (Taktwiederholungszeichen); live `live_remove_articulations`, `live_add_label`; live `live_beam_over_rests`. Ueber die Plugin-API (4.7.8) nicht moeglich: Klammern, Punkte in Griffbildern, Stafflinienzahl (unklar); frueher hier genannt: Instrumentenreihenfolge/Klammern, Punkte in Griffbildern, Stafflinienzahl, Part-Namen aendern; siehe [docs/LIMITS.md](docs/LIMITS.md). Halte-/Bindebogen, Vorschlagsnoten und Rahmen gehen ab 4.7.8 (nicht in 4.6.5).

## Star-Verlauf

<a href="https://star-history.com/#JakobThiessen/MuseScore_MCP_Server&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=JakobThiessen/MuseScore_MCP_Server&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=JakobThiessen/MuseScore_MCP_Server&type=Date" />
    <img alt="Star-Verlaufsdiagramm" src="https://api.star-history.com/svg?repos=JakobThiessen/MuseScore_MCP_Server&type=Date" />
  </picture>
</a>
