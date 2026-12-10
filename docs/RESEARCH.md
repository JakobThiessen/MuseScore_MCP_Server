# Recherche MuseScore-Schnittstellen und bestehende MCP-Server

Stand: 2026-12-09. Quellen: Web-Recherche (Links unten) und Probelaeufe auf dem lokalen Rechner (MuseScore 4.6.5, Windows).
Alles, was nicht lokal ausprobiert wurde, ist als **ungeprueft** markiert.

## 1. Lokale Umgebung (geprueft)

- Installiert: MuseScore Studio **4.6.5** (`C:\Program Files\MuseScore 4\bin\MuseScore4.exe`), Benutzerordner `Documents\MuseScore4` (Scores, Plugins, ...).
  Aktuell veroeffentlicht ist laut musescore.org 4.7.7 (2026-11-12): die lokale Version ist eine Minor-Version zurueck, Ziel sollte "4.6.5 und 4.7.x" sein.
- Mitgeliefert: `plugins/` (u. a. `dev_test_websocket.qml_disabled`), `extensions/` (u. a. `batch_example` mit `manifest.json`, `processing.js`), `autobotscripts/`.
- Beispielscores des Benutzers (`.mscz`, teils noch Version 3.6.2) liegen vor; fuer Tests nur Kopien in Temp-Ordnern verwenden.

## 2. Kommandozeile (geprueft, headless)

Konvertermodus ohne GUI. Beim Start erscheint eine harmlose MuseSampler-Meldung auf stderr (`Instrument folder environment variable not defined`).

| Faehigkeit | Aufruf | Probe auf 4.6.5 |
|---|---|---|
| Metadaten als JSON | `--score-meta a.mscz` | ok, ca. 6 s, JSON auf stdout (Komponist, Takte, Teile, Tonart, Dauer, Quellversion, ...) |
| Elemente als JSON | `--score-elements '{"types":[]}' a.mscz` | ok, Noten/Taktstriche mit `measureIdx`, `beat`, `staffIdx`, `voiceIdx`, `name` (die Ausgabe ist ein JSON-String im JSON) |
| Export (Format per Endung) | `-o a.musicxml a.mscz` | ok, ca. 1,5 s (MusicXML); laut Hilfe auch PDF, PNG, SVG, MIDI, MP3, MSCZ, ... |
| Transponieren | `--score-transpose <options>`, `--transpose <options>` | laut Hilfe vorhanden, **ungeprueft** |
| Stimmen/Parts | `--score-parts`, `--score-parts-pdf`, `-P` | laut Hilfe vorhanden, **ungeprueft** |
| Medien/Highlight | `--score-media`, `--highlight-config` | laut Hilfe vorhanden, **ungeprueft** |
| Stapelauftrag | `-j job.json`, `--extension <uri>` | laut Hilfe/Handbuch; Job-JSON mit Eingabedatei und `out` bzw. `plugin`; **ungeprueft** |
| Import | MusicXML, MIDI, Guitar Pro, ... als Eingabedatei | ueber `-o` nach MSCZ: **ungeprueft** |

Grenzen (laut Handbuch/Forum, ungeprueft auf 4.6.5): Die Handbuchseite ist teilweise von MuseScore 3 uebernommen; die Option `-p/--plugin` war in 4.0 defekt (Forum, 2023) und
bei Plugins fuehrt `Qt.quit()` zu Abstuerzen. Die CLI kann **keine einzelnen Noten einfuegen** (nur Konvertieren, Auslesen, Transponieren, Parts).

## 3. Plugin-API und Extensions (nur teilweise geprueft)

- MuseScore 4 hat **Plugins** (QML, API wie in 3.x mit `Score`, `Cursor`, `Element`, ...) und seit 4.4 **Extensions** (Manifest `manifest.json`, Typen `macros`, `form`, `composite`, JS/QML, Module `MuseApi.*`). Beides laeuft **innerhalb des GUI-Prozesses**.
- Plugins koennen Noten schreiben (`cursor.addNote`, `Score.startCmd/endCmd`): aus der 3.x-Dokumentation bekannt, **auf 4.6.5 ungeprueft**. Plugin-Referenz: `musescore.github.io/MuseScore_PluginAPI_Docs` (Stand 3.5) und `musescore.github.io/snapshots/4.7` (Extensions).
- Plugins muessen seit 4.4 auf Qt 6 portiert sein. Eine Kopplung nach aussen laeuft ueber WebSocket-Server im Plugin (`QtWebSockets`); es gibt ein Forum-Thema zu Inkompatibilitaeten in 4.4 (Node 367851), und MuseScore liefert selbst ein deaktiviertes `dev_test_websocket`-Plugin mit. **Ungeprueft: ob QtWebSockets auf 4.6.5 funktioniert.**
- Der Zustand lebt im laufenden GUI-Prozess: Das Plugin muss gestartet und sein Fenster offen sein; der Benutzer sieht und kann gleichzeitig eingreifen.

## 4. Dateiformate

- **MusicXML** (`.musicxml`/`.mxl`): offen, gut dokumentiert, bidirektional ueber die CLI (Import/Export). Verlustbehaftet gegenueber dem MuseScore-Format (Layout, Spezialelemente).
- **MSCZ** = ZIP-Container mit **MSCX** (XML, MuseScore-eigen). Direkt lesbar/schreibbar ohne MuseScore, aber das Format ist nicht stabil dokumentiert und aendert sich zwischen Hauptversionen (Benutzerdateien liegen teils noch in 3.6.2 vor); Schreiben bleibt riskant.
- MIDI, PDF, PNG, SVG, MP3: Ausgabeformate ueber `-o`.

## 5. Bestehende MuseScore-MCP-Server (Websuche, nicht gebaut oder getestet)

| Projekt | Tools | Ansatz | MuseScore | Lizenz / Sterne |
|---|---|---|---|---|
| [ghchen99/mcp-musescore](https://github.com/ghchen99/mcp-musescore) | **73** (aus den Docs gezaehlt: Navigation, Noten/Pausen/Triolen/Bindebogen, Takte/Tempo, Instrumente, Akkordsymbole, Stil, Layout, Wiederholungen, Schlagzeug-Charts, Hervorhebung, Batch `processSequence`) | WebSocket-Plugin (QML) | 4.7+ (3 nicht unterstuetzt) | MIT / 165 |
| [tskovlund/mcp-score](https://github.com/tskovlund/mcp-score) | **23** + 1 Prompt (Verbinden, Passage lesen, Noten/Dynamik/Tempo/Vorzeichen setzen, Transponieren, Score generieren, Render) | WebSocket-Plugin, Dorico experimentell, CLI fuer Render | 4.4.2+ (Alpha) | MIT / 36 |
| [strongbeen04/MUSESCORE-MCP](https://github.com/strongbeen04/musescore-mcp) | **20** (Konvertieren, Stapel, Parts, Transponieren, Tempo/Taktart, Analyse, Stil, `run_plugin`, MusicXML/MIDI-Import, Ordnerueberwachung) | reine CLI, Dateiarbeit | 4 (3) | MIT / 1 |
| [JordanSucher/musescore-mcp](https://github.com/JordanSucher/musescore-mcp) | **5 aktiv** (13 weitere im Code auskommentiert) | WebSocket-Plugin | 3 oder 4 | keine Lizenz sichtbar / 32 |

Zaehlung durch eine Web-Abfrage der READMEs/Docs am 2026-12-09, **nicht aus dem Quellcode** und nicht selbst gebaut oder getestet. Commit-Daten waren nicht sichtbar.
Hinweis zu JordanSucher: das README verspricht mehr (Noten, Undo) als im aktiven Code als Tool registriert ist.

Schluss: Beide Grundmuster (Dateien/CLI **und** Live-Plugin) existieren bereits. Der groesste Umfang (ghchen99, ca. 73 Tools) liegt beim Live-Plugin und braucht MuseScore 4.7+; das Datei-Backend (strongbeen04, 20 Tools) ist klein. Ein eigener Server lohnt sich nur mit klarem Mehrwert:
belegte Tests, eindeutige Referenzen (Takt/Beat/Staff/Voice statt Indizes), strukturierte Fehler, Transaktionen/Undo, saubere Trennung von Backends und Toolsets.
Vor dem Bau lohnt ein Blick in zwei dieser Projekte (Lizenz, Protokoll, Lernpunkte); Code wird nicht ungeprueft uebernommen.

## 6. Offene Pruefpunkte (Spikes vor der Umsetzung)

1. S1: CLI-Batch (`-j`, `--extension`, `--score-transpose`, Import MusicXML->MSCZ) auf 4.6.5 ausprobieren.
2. S2: Laeuft ein Plugin mit `QtWebSockets`-Server auf 4.6.5 (und 4.7.x)? Latenz, Mehrfachverbindung, Neustart, Fenster-/Fokusbedingungen.
3. S3: Kann ein Plugin/eine Extension per API Noten, Takte, Texte, Dynamik schreiben, mit Undo (`startCmd/endCmd`)? Was fehlt?
4. S4: Kann der Server das Plugin selbst (nach-)starten oder braucht der Benutzer immer einen Klick? Gibt es einen automatischen Start (Extension-Autostart)?
5. S5: Rundlauf MusicXML (Import/Export) und MSCZ-Lesen als Verlust-/Treuetest mit den Benutzerscores.

6. L1 (Lizenz): MuseScore steht unter GPL. Der Python-Server laeuft als eigener Prozess (CLI/WebSocket) und ist MIT; **vor einer Veroeffentlichung die Lizenzhinweise von MuseScore zu Plugins/Extensions nachlesen**, weil das QML-Plugin im MuseScore-Prozess laeuft (**ungeprueft**). *Recherche 2026-12-10:* In den gefundenen Quellen steht keine allgemeine GPL-Pflicht fuer Drittanbieter-Plugins unter MuseScore 4. Das 1.x-Handbuch (veraltet) nennt eine scheinbare GPL-Pflicht bei Nutzung der Qt-Bindings; das 3.x-Handbuch halt GPL-Einbindung durch reine QML-Plugins fuer unwahrscheinlich; die GPLv3-Umstellung betrifft laut Ankuendigung die mitgelieferten Plugins. Das Plugin dieser Repo ist eigener Code ohne uebernommenen MuseScore-Code und steht unter MIT; **keine Rechtsberatung, offiziell nicht bestaetigt** (Forumsfrage an MuseScore waere der naechste Schritt).

## Quellen

- [Command line usage (MuseScore 4 Handbuch)](https://handbook.musescore.org/appendix/command-line-usage)
- [Plugins for 4.x](https://musescore.org/en/node/337468), [Plugin changes for version 4.4](https://musescore.org/en/node/369424), [QtWebSockets in 4.4](https://musescore.org/en/node/367851)
- [MuseScore 4.7 Entwickler-Snapshot (Extensions)](https://musescore.github.io/snapshots/4.7/tutorial-1_getting_started.html), [Plugin API Docs (3.5)](https://musescore.github.io/MuseScore_PluginAPI_Docs/plugins/html/class_ms_1_1_plugin_a_p_i_1_1_plugin_a_p_i.html)
- [MuseScore Studio 4.7.7](https://musescore.org/en/4.7.7)
- [Plugin works in GUI, but not on command line](https://musescore.org/en/node/350015)
