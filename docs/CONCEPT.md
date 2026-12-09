# Konzept (Entwurf, zur Entscheidung)

Stand: 2026-12-09. Grundlage: [RESEARCH.md](RESEARCH.md). Status: **Entscheidungen E1-E6 am 2026-12-09 vom Benutzer bestaetigt** (jeweils wie empfohlen, E6 = (c) beides gleich wichtig); Details am Ende.

## 1. Frage: Welche Art MCP-Server?

Der Wunsch: sowohl **skriptbasiert** als auch **einzelne strukturierte Funktionen** anbieten, flexibel, nichts verbauen.

### Varianten

| | A: Nur Dateien/CLI | B: Nur Live-Plugin-Bruecke | C: Hybrid, zwei Backends hinter einer Tool-Schicht |
|---|---|---|---|
| Prinzip | Server ruft `MuseScore4.exe` headless auf, liest/schreibt MusicXML/Dateien | Plugin in laufendem MuseScore, WebSocket zum Server | Beides; Tools sagen, welches Backend sie brauchen |
| Starke Seite | robust, testbar ohne GUI, reproduzierbar, Stapel | Echtzeit auf offener Partitur, Undo, Benutzer sieht Aenderungen | deckt beide Faelle ab; Backends einzeln ausbaubar |
| Schwache Seite | kaum Noten-Edits (CLI nur Konvertieren/Auslesen/Transponieren), MusicXML verlustbehaftet | GUI muss laufen, Plugin aktiv, ein Client, Start nicht sicher automatisierbar | mehr Aufwand, saubere Abstraktion noetig |
| Risiko | gering | mittel bis hoch (Spike S2/S3/S4) | mittel, aber in Phasen beherrschbar |

### Skript vs. Funktion

- **Strukturierte Tools (Standard):** typisierte Argumente, explizite Referenzen (Takt, Beat, Staff, Voice), strukturierte Fehler, gezielte Ergebnisse. Das ist der Normalbetrieb und die Abnahmegrundlage.
- **Skript-Toolset (opt-in `script`):** fuehrt Code im Backend aus (Plugin-JS/QML im Live-Backend; optional Python-Hilfe fuer Dateien). Es ist **freier Code**: ausdruecklich per Umgebungsvariable zu aktivieren, kein Sandbox-Versprechen, nicht Teil der Abnahme-Workflows.
  Gleiche Linie wie beim FreeCAD-Projekt (dort `execute_python` im Normalmodus aus). Damit bleibt "flexibel, nichts verbaut" erfuellt, ohne dass der Normalbetrieb von Freitext-Code abhaengt.

## 2. Empfehlung: Variante C in Phasen, Skripte als opt-in

**Entscheidung, wie ich sie treffen wuerde:** Hybrid mit **Datei-Backend zuerst**, Live-Backend danach, Skript-Toolset zuletzt und nur opt-in.

Begruendung:
1. Das Datei-Backend liefert sofort belegten Nutzen (lesen, analysieren, exportieren, transponieren, Parts, Metadaten) und ist ohne GUI voll testbar; es traegt das Fundament (Referenzmodell, Fehlerformat, Tests).
2. Das Live-Backend ist der einzige Weg zu echtem Bearbeiten und hat die groessten Unbekannten (S2-S4). Es sollte erst nach einem Spike entschieden werden, nicht vorab versprochen.
3. Die Tool-Schicht kennt **Capabilities** (`get_capabilities`: welche Backends verfuegbar, MuseScore-Version, Plugin verbunden). Tools deklarieren ihr Backend; so lassen sich Backends spaeter ergaenzen, ohne Tool-Vertraege zu brechen. Das ist das "nichts verbauen".
4. Skripte erst, wenn das Live-Backend steht; vorher gibt es nichts, was sie sinnvoll ausfuehren koennten.

## 3. Architektur (Entwurf)

```
MCP-Client (Claude)
   | stdio / MCP SDK 2.x (Python)
MCP-Server (Host)
   |- Tool-Schicht: Schemas, Validierung, Fehlercodes, Toolsets (core, edit, script, ...)
   |- Referenzmodell: Dokument/Partitur, Takt, Beat, Staff, Voice
   |- Backend "file": MuseScore-CLI (headless), MusicXML/MSCX-Parser, Temp-Arbeitskopien
   '- Backend "live": WebSocket zu MuseScore-Plugin (Phase 2, nach Spike)
```

Regeln (aus dem FreeCAD-Projekt uebernommen und angepasst):
- Benutzerdateien werden **nie direkt veraendert**: Schreiboperationen arbeiten auf Kopien, Ausgabe atomar, nie ueberschreiben ohne `overwrite`.
- Ein Prozess pro Aufruf, Timeouts, kein blindes Wiederholen nach Timeout.
- Fehler strukturiert (`code`, `message`, Ursache); Toolzahl und Schemas per Test abgesichert.
- Opt-in-Toolsets ueber `MUSESCORE_MCP_TOOLSETS`.

## 4. Phasen und Abnahme (Vorschlag)

| Phase | Inhalt | Abnahmekriterium (messbar) |
|---|---|---|
| P0 | Spikes S1-S5 | je Spike ein dokumentiertes Ergebnis in `memory.md`; Entscheidung Live-Backend ja/nein |
| P1 | Datei-Backend lesend: `get_capabilities`, `score_info` (`--score-meta`), `list_elements`, `export_score` (MusicXML/PDF/MIDI/PNG), Temp-Kopien | Beispielscores (inkl. 3.6.2-Dateien): Takte/Teile stimmen mit `--score-meta`, Export-Dateien vorhanden und lesbar, Originale unveraendert (Hash) |
| P2 | Datei-Backend aendernd: Transponieren, Parts, MusicXML-Import nach MSCZ | Transposition: Tonhoehen gegen bekannte Referenz; Rundlauf MusicXML ohne Notenverlust (Anzahl Noten/Takte gleich) |
| P3 | Live-Backend (falls S2-S4 positiv): Verbinden, Partitur lesen, Noten/Takte/Text setzen mit Undo | Aenderung sichtbar in der GUI, Undo stellt Zustand her, Fehlerfaelle (kein Plugin, getrennt) strukturiert |
| P4 | Skript-Toolset (opt-in) | Standardlauf ohne Skripte besteht; mit Flag nur ausdruecklich erreichbar; dokumentiert, keine Sandbox behauptet |

## 5. Entscheidungen (bestaetigt am 2026-12-09)

- **E1** Variante C (Hybrid, Datei zuerst) so beschliessen? (Empfehlung: ja)
- **E2** Reihenfolge: erst Spikes P0, dann P1? (Empfehlung: ja)
- **E3** Zielversionen: MuseScore 4.6.5 (lokal) und 4.7.x, 3.x ausgeschlossen? (Empfehlung: ja)
- **E4** Sprache der Tools/Doku: Tools und Schemas englisch (wie FreeCAD), Projektdoku deutsch, README zweisprachig? (Empfehlung: ja)
- **E5** Skript-Toolset: nur opt-in, Umfang spaeter? (Empfehlung: ja)
- **E6** Hauptnutzen: **(c) beides gleich wichtig** (Analysieren/Konvertieren und Komponieren/Editieren). Folge: Phasen wie vorgeschlagen, Live-Spikes S2-S4 mit hoher Prioritaet.

- **E7** (am 2026-12-09 ergaenzt und bestaetigt): Lizenz **MIT** (wie FreeCAD-Projekt, Konkurrenz ueberwiegend MIT); Umsetzungssprache **Python** (MCP SDK 2.x, wie FreeCAD-Projekt) fuer den Server, QML/JavaScript nur fuer das optionale Live-Plugin (von MuseScore vorgegeben). Alternative TypeScript verworfen (kein Vorteil, Erfahrung aus FreeCAD nicht nutzbar).

Alle Empfehlungen E1-E5 wurden uebernommen; zusaetzlich: README zweisprachig (EN/DE) mit Badges wie im FreeCAD-Projekt.
