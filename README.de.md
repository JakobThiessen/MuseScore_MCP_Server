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
  <a href="#status"><img src="https://img.shields.io/badge/Windows-getestet-0078D6?style=for-the-badge&logo=windows&logoColor=white" alt="Windows"></a>
  <a href="#installation"><img src="https://img.shields.io/badge/Linux-package%20tested%20(WSL2)-FCC624?style=for-the-badge&logo=linux&logoColor=black" alt="Linux"></a>
</p>

[English](README.md) | **Deutsch**

Ein MCP-Server, der KI-Assistenten (z. B. Claude) strukturierten Zugriff auf [MuseScore Studio](https://musescore.org) gibt: Partituren lesen, analysieren, konvertieren **und** bearbeiten, mit getesteten Werkzeugen statt freiem Code.

## Status

**Phasen 1-4 umgesetzt (2026-12-09, Version 0.19.0):** neu: ein optionales Entwicklungs-Ladeplugin (`plugin_dev/`, Hot-Reload des Live-Plugins ohne MuseScore-Neustart, Server-Variable `MUSESCORE_MCP_DEV_RELOAD=1`, nur zur Entwicklung); Live-Tools setzen Haltebogen, Bindebogen und Vorschlagsnoten und fuegen Rahmen ein (nur MuseScore 4.7.8; die anderen aelteren Grenzen wurden neu geprueft, siehe docs/LIMITS.md); Live-Tools markieren Songsektionen, blenden Notenzeilen aus/ein, bilden Krebs/Umkehrung/Augmentation/Diminution und fuehren Stimmen zusammen/trennen; Datei-Tools `score_structure` (Wiederholungen, Voltas, Segno/Coda, Tempo, Tonart/Taktart je Takt) und `find_repeated_measures` (gleiche Takte, wiederholte Bloecke); Live-Tools setzen Segno/Coda/To Coda/Fine/D.C./D.S., entfernen oder verschieben Akkordsymbole, Dynamik und Texte und setzen Auf-/Abstrich und Flageolett (53 Tools; 55 mit Skript-Toolset). Hairpins und Takte loeschen gehen ueber die Plugin-API nicht (siehe docs/LIMITS.md). Ab hier mit MuseScore 4.7.8 entwickelt und geprueft. Davor: das Live-Backend haengt jetzt auch Takte an, leert Takte, fuegt Takte ein, setzt Wiederholungszeichen, fuegt Instrumente hinzu, schreibt Triolen, Artikulationen/Fermaten und Schluesselwechsel, aendert Vorzeichen-Schreibweisen, schreibt Stimmen 2-4, liest/setzt Stil und Seitenlayout, formatiert Noten (Farbe, Kopf, Hals), setzt Tremolo und Arpeggio, kopiert Takte, setzt Zeilen-/Seitenumbrueche, Taktbreite sowie Part-Lautstaerke/Sichtbarkeit, Fingersaetze und Taktnummerierung, setzt Tempo, Dynamik, Text, Probenziffern, Taktarten, Metadaten und Tonhoehen (keine Halte-/Bindebogen: die Plugin-API kann sie nicht zuverlaessig erzeugen), liest die Auswahl und stellt wieder her (42 Tools; 44 mit Skript-Toolset). Frueherer Hinweis: das Live-Backend setzt jetzt auch Liedtext, Akkordsymbole und Tonart (17 Tools; 19 mit Skript-Toolset). Frueherer Hinweis: ein opt-in Toolset `script` (`MUSESCORE_MCP_TOOLSETS=core,script`) ergaenzt zwei freie Werkzeuge, `live_run_script` und `run_musescore_cli` (dann 19 Tools; **keine Sandbox**, standardmaessig aus und ohne Aktivierung nicht einmal gelistet).

**Phasen 1-3 (Version 0.3.0):** das Live-Backend (Plugin in der geoeffneten MuseScore-GUI: `live_status`, `live_info`, `live_read`, `live_write_measure`, `live_undo`; insgesamt 14 Tools) wurde auf MuseScore 4.6.5 durchgaengig getestet.

**Phasen 1-2 (Version 0.2.0, Tag v0.2.0):** Das Datei-Backend liest Score-Info und Elemente, exportiert und importiert Partituren, transponiert (Tonart, Intervall, diatonisch), extrahiert Parts, konvertiert im Stapel und erzeugt Partituren aus einer strukturierten Beschreibung (9 Tools: `get_capabilities`, `score_info`, `list_elements`, `export_score`, `list_scores`, `transpose_score`, `extract_parts`, `batch_export`, `create_score`). Einzelne Noten einer vorhandenen Partitur aendern braucht das Live-Backend (ungeprueft). Architekturentscheidungen E1-E7 sind bestaetigt (siehe unten).
Referenzsystem: MuseScore Studio 4.7.8 unter Windows 11. Alles, was in den Dokumenten als *ungeprueft* markiert ist, wurde noch nicht ausgefuehrt.

## Ziel

"Allumfassend" statt nur Grundfunktionen: Die vier bestehenden MuseScore-MCP-Server bieten zwischen 5 und 73 Werkzeuge und nutzen jeweils nur einen Ansatz (Datei/CLI **oder** Live-Plugin).
Dieses Projekt plant beides in einer Tool-Schicht, mit einer Funktionsmatrix von etwa 105 Eintraegen (geschaetzt 110-140 gebuendelte Tools, fein aufgeteilt bis ca. 170-200) und schrittweiser Abnahme.

## Architektur (beschlossen)

- **Hybrid, zwei Backends hinter einer Tool-Schicht:** zuerst ein *Datei-Backend* (MuseScore-Kommandozeile, headless, reproduzierbar: Info, Export, Transponieren, Parts, Konvertierung), danach ein *Live-Backend* (Plugin im laufenden MuseScore: offene Partitur lesen und bearbeiten, Undo) nach einem Machbarkeits-Spike.
- **Strukturierte Tools sind der Normalbetrieb** (typisierte Argumente, eindeutige Referenzen Takt/Beat/Staff/Voice, strukturierte Fehler). Skriptausfuehrung gibt es nur als opt-in Toolset `script`, sie gehoert nicht zum Normalbetrieb oder zur Abnahme und behauptet keine Sandbox.
- **Toolsets von Anfang an** (`core`, lesen, bearbeiten, Layout, konvertieren, ...), damit die Toolliste den Kontext des Assistenten nicht ueberlastet. `get_capabilities` meldet, welche Backends verfuegbar sind.
- Zielversionen MuseScore **4.6.5 und 4.7.x**; MuseScore 3 ist ausgeschlossen. Tools und Schemas sind englisch, Projektdokumente deutsch, READMEs zweisprachig.
- Benutzerdateien werden nie direkt veraendert: Arbeit auf Kopien, atomare Ausgabe.

## Phasen

| Phase | Inhalt |
|---|---|
| P0 | Machbarkeits-Spikes S1-S5 (CLI-Batch, Plugin-WebSocket, Noten schreiben, Plugin-Start, MusicXML-Rundlauf) |
| P1 | Datei-Backend lesend: Faehigkeiten, Score-Info, Elemente, Export (**erledigt**, siehe docs/CONTRACTS.md) |
| P2 | Datei-Backend aendernd: Transponieren, Parts, Import, Batch, Generierung (**erledigt** fuer ganze Dateien, siehe docs/CONTRACTS.md) |
| P3 | Live-Backend (wenn die Spikes bestehen): Verbinden, Lesen, Noten/Takte/Text mit Undo schreiben |
| P4 | Opt-in Skript-Toolset |

## Installation

Voraussetzung: Python 3.10+ und MuseScore Studio 4.x (getestet mit 4.7.8 unter Windows 11; `MUSESCORE_EXE` setzen, wenn es nicht im Standardordner liegt).

1. Das Wheel aus dem [neuesten Release](https://github.com/JakobThiessen/MuseScore_MCP_Server/releases/latest) laden und installieren: `pip install musescore_mcp_server-<version>-py3-none-any.whl`
2. Den Server im MCP-Client eintragen, z. B. Claude Desktop (`claude_desktop_config.json`): `{"mcpServers": {"musescore": {"command": "musescore-mcp"}}}`
3. Optional, zum Bearbeiten der offenen Partitur: `musescore_mcp_live.qml` (im Plugin-Zip des Releases) nach `Documents\MuseScore4\Plugins\musescore_mcp_live\` kopieren, unter Plug-ins > Plug-ins verwalten aktivieren, eine Partitur oeffnen und einmal je MuseScore-Sitzung starten (Plug-ins > Kompositions-/Arrangierwerkzeuge > MuseScore MCP Live). MuseScore-Befehle wie Haltebogen brauchen das Hauptfenster im Vordergrund: nach dem Start den Reiter Partitur und eine Note anklicken.

Linux: das Python-Paket (Installation, Tools ueber stdio, Unit-Tests) wurde in WSL2 / Ubuntu 24.04 ohne MuseScore geprueft; MuseScore-Funktionen selbst sind nur unter Windows getestet.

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
- [docs/COVERAGE.md](docs/COVERAGE.md): Funktionsmatrix (105 Zeilen) mit Konkurrenzvergleich und Abschaetzung der Toolzahl
- [docs/CONTRACTS.md](docs/CONTRACTS.md), [docs/SPIKES.md](docs/SPIKES.md): Tool-Vertraege und Spike-Ergebnisse
- [docs/PUBLISHING.md](docs/PUBLISHING.md): Veroeffentlichung und Reichweite (Entwurf, nichts veroeffentlicht)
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

**Stand: 87 von 105 Funktionen umgesetzt, 13 teilweise, 5 nicht moeglich oder bewusst nicht** (56 Tools, 58 mit dem Skript-Toolset). Einzelne umgesetzte Eintraege sind in der Matrix als *ungeprueft* markiert.

| Bereich | Umgesetzt | Nicht moeglich (Plugin-API) | Offen / ungeprueft |
|---|---|---|---|
| Lesen und Auswerten | Score-Info, Elemente, Parts, Struktur, Statistik, Harmonien/Liedtext, Stil, Auswahl | - | - |
| Noten und Rhythmus | Noten, Akkorde, Pausen, Triolen, Stimmen, Tonhoehe/Dauer aendern, Loeschen, Schreibweise, Artikulationen, Tremolo, Arpeggio, Fermate, Notenkoepfe, Halte-/Bindebogen, Vorschlagsnoten, Kopieren, Transformation (Krebs, Umkehrung, Augmentation, Diminution), Stimmen zusammenfuehren/trennen | Glissando, Klammern um Noten (Ghost Notes) | Ghost Notes (nur Kreuz-Notenkopf), Balkung nicht im Bild geprueft, Kopieren nur Noten |
| Takte und Form | Takte anhaengen/einfuegen, Taktart, Tonart, Wiederholungen, Probenziffern, Segno/Coda/D.C./D.S., Umbrueche, Stretch, Auftakt, Mehrtaktpausen, Sektionen, Rahmen | Takte loeschen, Voltas, Doppel-/Schlussstrich | Tempo bestehender Dateien nur live |
| Instrumente und Parts | Instrument hinzufuegen, Schluessel, Staff ausblenden, Lautstaerke/Pan, Konzertton und notierte Schreibweise, Parts exportieren | Instrument entfernen, Stafflinien/Tab, Mute/Solo, Reihenfolge und Klammern, Parts umbenennen | - |
| Text und Zeichen | Akkordsymbole, Liedtext, Staff-/Systemtext, Dynamik, Fingersatz, Bogenstriche, Metadaten, Anmerkungen entfernen | Hairpins, Gitarrengriffbilder | - |
| Layout und Stil | Stil lesen/schreiben (Seite, Raender, Schriften, Abstaende) | - | - |
| Dateien und Export | PDF, PNG, SVG, MusicXML, MIDI, Audio, Import, Stapel, Transponieren, neue Partitur aus MuseScore-Vorlagen, Schlagzeug-Charts, Undo/Redo | MSCZ ohne MuseScore schreiben (bewusst nicht) | Guitar-Pro-Import |
| Sonstiges | Skriptausfuehrung (opt-in), Hot-Reload fuer die Entwicklung | Wiedergabe (bewusst nicht) | Plugin-Installation manuell; Linux/macOS und MuseScore 4.6.5 ungeprueft |

## Beispiele

Alle Bilder erzeugt der Server selbst (Datei-Backend, Export mit MuseScore); das Skript ist [docs/images/make_images.py](docs/images/make_images.py).

| `create_score`: Melodie, Akkordsymbole, Liedtext, Tempo- und Tonartwechsel | `transpose_score`: dieselbe Partitur eine grosse Sekunde hoeher |
|---|---|
| ![create_score](docs/images/create_score.png) | ![transpose](docs/images/transpose.png) |

| `create_drum_chart`: Rock-Groove aus einem Step-Muster | `create_score_from_template`: Vorlage Streichquartett |
|---|---|
| ![Schlagzeug-Chart](docs/images/drum_chart.png) | ![Vorlage](docs/images/template.png) |

## Bekannte Grenzen

Entwickelt und geprueft mit MuseScore 4.7.8. Ueber die Plugin-API (4.7.8) nicht moeglich: Glissando, Voltas, Hairpins, Takte loeschen, Instrumentenreihenfolge/Klammern, Punkte in Griffbildern, Stafflinienzahl, Part-Namen aendern; siehe [docs/LIMITS.md](docs/LIMITS.md). Halte-/Bindebogen, Vorschlagsnoten und Rahmen gehen ab 4.7.8 (nicht in 4.6.5).
