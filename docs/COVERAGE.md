# Funktionsmatrix (Entwurf)

Stand: 2026-12-09. Zweck: Umfang festlegen, bevor Code entsteht. Quellen: [RESEARCH.md](RESEARCH.md), Tool-Listen der vier bestehenden Server (aus deren Docs gezaehlt, nicht aus dem Code) und die MuseScore-Schnittstellen (CLI, Plugin-API 3.x/4.x).
**Status (2026-12-09, Version 0.18.0):** die Statusspalte (letzte Spalte) beschreibt den Ist-Zustand; Einzelheiten zu Grenzen in [LIMITS.md](LIMITS.md).

Spalten: **Bk** = Backend (F Datei/CLI, L Live-Plugin, F+L beide); **Konk.** = bei bestehenden Servern vorhanden (G ghchen99, T tskovlund, S strongbeen04, J JordanSucher); **P** = Zielphase aus [CONCEPT.md](CONCEPT.md) (P1 Datei lesend, P2 Datei aendernd, P3 Live, P4 Skript);
**Machb.** = Machbarkeit nach heutigem Wissen: ok (belegt oder sehr wahrscheinlich), ? (Spike noetig), x (voraussichtlich nicht moeglich).

## A. Verbindung, Faehigkeiten, Sicherheit

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| A01 | `get_capabilities`: MuseScore-Version/Pfad, Backends, Plugin verbunden, Toolsets | F+L | - | P1 | ok |
| A02 | Live-Verbindung herstellen/trennen/pruefen (ping) | L | G T J | P3 | ok (live, 4.6.5, GUI) (`live_status`) |
| A03 | Plugin installieren/aktualisieren/Status pruefen | L | - | P3 | ok (`install_live_plugin`: Status, Installieren/Aktualisieren; Aktivieren und Starten in MuseScore bleibt manuell) |
| A04 | Konfiguration (Pfade, Timeouts, Temp-Ordner) anzeigen | F | S | P1 | ok |
| A05 | Arbeitskopie-Verwaltung (Original nie veraendern, atomare Ausgabe) | F | - | P1 | ok |
| A06 | Fehler-/Warnformat vereinheitlicht | F+L | - | P1 | ok |

## B. Lesen und Auswerten

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| B01 | Score-Metadaten (Titel, Komponist, Takte, Dauer, Quellversion, Seiten) | F | S | P1 | ok (`--score-meta`) |
| B02 | Teile/Instrumente/Staves auflisten | F | S | P1 | ok |
| B03 | Elemente auflisten (Noten, Taktstriche, ...) mit Takt/Beat/Staff/Voice | F | - | P1 | ok (`--score-elements`) |
| B04 | Passage/Taktbereich strukturiert lesen | F+L | T G J | P1/P3 | ok |
| B05 | Einzelnen Takt lesen | F+L | T | P1 | ok |
| B06 | Aktuelle Auswahl lesen | L | T G | P3 | ok (`live_read_selection`) |
| B07 | Tonart-/Taktart-/Tempoverlauf lesen | F | - | P1 | ok (Datei: `score_structure` liest Taktart, Tonart, Tempo je Takt, im Rundlauf mit Wechseln geprueft; live `live_read`) |
| B08 | Texte, Dynamik, Artikulation, Liedtext lesen | F+L | - | P1 | ok (Datei: `list_elements` Lyrics/Harmony, `score_info` Zaehler; live: `live_read`) |
| B09 | Akkordsymbole lesen | F+L | - | P1 | ok (Datei: `list_elements` Harmony; live: `live_read`) |
| B10 | Stilparameter lesen | F+L | G | P1 | ok live (`live_get_style`) |
| B11 | Partitur-Struktur (Wiederholungen, Voltas, Marken, Songform) | F | G | P1 | ok (Datei: `score_structure`, geprueft an MuseScore-Rundlauf 4.7.8; live: `live_read` `structure`) |
| B12 | Elemente suchen (Filter: Typ, Tonhoehe, Takt, Staff, Stimme) | F | G | P1 | ok |
| B13 | Tonumfang, Statistik, Notenwerte-Verteilung | F | - | P1 | ok (aus B03) |
| B14 | Validierung (Taktlaenge, fehlende Pausen, Doppelungen) | F | - | P2 | ok |

## C. Noten, Pausen, Akkorde

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| C01 | Note einfuegen (Takt/Beat/Staff/Voice, Tonhoehe, Dauer) | L | G T J | P3 | ok (live, 4.6.5, GUI) (`live_write_measure`) |
| C02 | Akkord einfuegen | L | G | P3 | ok (live, 4.6.5, GUI) (Akkorde in `live_write_measure`) |
| C03 | Pause einfuegen | L | G J | P3 | ok (live, 4.6.5, GUI) (Pausen) |
| C04 | Triole/N-Tole | L | G J | P3 | ok (live, 4.6.5, GUI) (`live_write_tuplet`) |
| C05 | Haltebogen (Tie) | L | G | P3 | ok (live, 4.7.8, GUI) (`live_add_connection` kind `tie`; in 4.6.5 nicht moeglich) |
| C06 | Bindebogen (Slur), Phrasierung | L | - | P3 | ok (live, 4.7.8, GUI) (`live_add_connection` kind `slur`; nicht zurueck lesbar; in 4.6.5 nicht moeglich) |
| C07 | Vorschlag/Nachschlag (Grace Notes) | L | - | P3 | ok (live, 4.7.8, GUI) (`live_add_connection` kind `acciaccatura`/`appoggiatura`; in 4.6.5 nicht moeglich) |
| C08 | Tonhoehe/Dauer einer vorhandenen Note aendern | L | - | P3 | ok (live, 4.6.5, GUI) (`live_set_pitch`, Dauer ueber `live_write_measure`) |
| C09 | Noten/Bereich loeschen | L | G T J | P3 | ok (live, 4.6.5, GUI) (`live_delete_range`) |
| C10 | Stimmen (Voices) setzen/verschieben | L | - | P3 | ok (live, 4.6.5, GUI) (`voice` 1-4) |
| C11 | Balkung, Notenhaelse-Richtung | L | G | P3 | ok 4.7.8 (`live_format_notes` Hals/Balkung; Balkung im Bild geprueft, `middle` unzuverlaessig) |
| C12 | Vorzeichen/Enharmonik | L | - | P3 | ok (live, 4.6.5, GUI) (`live_respell_notes`) |
| C13 | Artikulationen, Ornamente, Fermate | L | G | P3 | ok (live, 4.6.5, GUI) (`live_add_articulations`, Fermate) |
| C14 | Tremolo, Arpeggio, Glissando | L | - | P3 | ok (Tremolo/Arpeggio live; Glissando als Datei-Tool `add_spanners`, geprueft 4.7.8) |
| C15 | Notenkopf-Typ, Farbe, Sichtbarkeit | L | G | P3 | ok (live, 4.6.5, GUI) (`live_format_notes`) |
| C16 | Ghost Notes (Schlagzeug) | L | G | P3 | ok (Notenkopf `cross` live ueber `live_format_notes`; Klammern als Datei-Tool `add_ghost_notes`, MuseScore-4.7-Format, geprueft 4.7.8) |
| C17 | Bereich kopieren/einfuegen/duplizieren | L | - | P3 | teilweise (`live_copy_measures`: Noten, Akkorde, Pausen, Akkordsymbole, Liedtext, Dynamik, Text- und Probenziffern live geprueft; Triolen, Artikulationen, Tempo seit 2026-12-15 nur per Unit-Test, live **ungeprueft**; ohne Formatierung, Boegen) |
| C18 | Rhythmus-/Pitch-Muster einfuegen (Mehrfach-Noten in einem Aufruf) | L | G | P3 | ok (live, 4.6.5, GUI) (mehrere Events je Aufruf) |

## D. Takte und Struktur

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| D01 | Takt(e) einfuegen/anhaengen/loeschen | L | G T J | P3 | ok (`live_append_measures`, `live_insert_measures`; Takte loeschen als Datei-Tool `delete_measures`, geprueft 4.7.8) |
| D02 | Taktart setzen | L | G S T | P2/P3 | ok (live, 4.6.5, GUI) (`live_set_time_signature`) |
| D03 | Tonart setzen | L | T | P3 | ok (live, 4.6.5, GUI) (`live_set_key_signature`) |
| D04 | Tempo setzen/aendern | F+L | G T S | P2/P3 | ok (live: `live_add_markings`; Datei: `create_score` `tempo_bpm` und `changes` mit Tempo-, Taktart- und Tonartwechseln, Rundlauf geprueft; bestehende Dateien aendern nur live) |
| D05 | Wiederholungen, Voltas | L | G | P3 | ok (Wiederholungszeichen live; Voltas als Datei-Tool `add_spanners`, geprueft 4.7.8 und 4.6.5) |
| D06 | Probenziffern, Marken (Segno/Coda), Dal Segno | L | G T | P3 | ok (live, 4.7.8, GUI) (Probenziffern `live_add_markings`; Segno/Coda/Fine/D.C./D.S. `live_add_navigation`) |
| D07 | Zeilen-/Seitenumbruch, Systeme je Seite | L | G | P3 | ok (live, 4.6.5, GUI) (`live_set_layout`) |
| D08 | Taktnummern, Auftakt | L | G | P3 | ok (live, 4.6.5, GUI) (`live_set_measure`) |
| D09 | Mehrtaktpausen, Takt-Wiederholungszeichen | L | G | P3 | ok (live, 4.6.5, GUI) (Stil `createMultiMeasureRests`) |
| D10 | Taktbreite (Stretch) | L | G | P3 | ok (live, 4.6.5, GUI) (`live_set_layout` stretch) |
| D11 | Doppel-/Schlussstrich, Barlinie setzen | L | T G | P3 | ok (Wiederholungsstriche live; Doppel-/Schlussstrich u. a. als Datei-Tool `set_barlines`, geprueft 4.7.8) |
| D12 | Songform/Sektionen markieren | L | G | P3 | `live_mark_sections` (Probenziffer + optional Sektionsumbruch), `live_set_layout` `section` (4.7.8 live geprueft) |

## E. Instrumente, Staves, Parts

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| E01 | Instrument hinzufuegen/entfernen | L | G | P3 | ok (`live_add_instrument`, `live_remove_instrument`, `live_rename_instrument`; 4.7.8 geprueft) |
| E02 | Staff-Eigenschaften (Schluessel, Linien, Tab, Schlagzeug) | L | - | P3 | teilweise (Schluessel ok; Linien/Tab nicht moeglich) |
| E03 | Stimme stumm/Solo, Instrumentenklang | L | G | P3 | teilweise (`live_set_part` volume/pan; Mute/Solo nicht moeglich) |
| E04 | Parts (Einzelstimmen) erzeugen/exportieren | F | S G | P2 | ok (`--score-parts`) |
| E05 | Transponierende Instrumente (Klingend/Notiert) | F+L | G | P2 | Live: Stil `concertPitch` (`live_set_style`), `live_info.concert_pitch`, `live_read.written_spelling`; Datei: `score_structure.transposition`. live und im Bild geprueft (Klarinette in B: klingend C D E F#, geschrieben D E F# G#) |
| E06 | Instrumentenreihenfolge, Klammern | L | - | P3 | teilweise (Reihenfolge: `live_move_instrument`, 4.7.8 geprueft; Klammern nicht moeglich: `newElement(BRACKET_ITEM)` liefert null), siehe LIMITS.md |
| E07 | Kopf-Info: Titel, Komponist, Text, Fussnote | F+L | G S | P2/P3 | ok live (`live_set_metadata`) |

## F. Text und Beschriftung

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| F01 | Akkordsymbole setzen/verschieben | L | G T | P3 | ok (live, 4.7.8, GUI) (`live_set_chord_symbols`, `live_move_annotation`, `live_remove_annotations`) |
| F02 | Dynamik, Crescendo/Decrescendo | L | T | P3 | ok (Dynamik live; Hairpins als Datei-Tool `add_spanners`, geprueft 4.7.8 und 4.6.5) |
| F03 | Liedtext (mehrere Strophen) | L | G | P3 | ok (live, 4.6.5, GUI) (`live_set_lyrics`) |
| F04 | Staff-/System-Text, Spieltechnik, Expression | L | G | P3 | ok (live, 4.6.5, GUI) (`live_add_markings`) |
| F05 | Gitarrengriffbilder (Fretboard Diagrams) | L | - | P3 | nicht moeglich in 4.6.5 (LIMITS.md) |
| F06 | Text-Marken/Labels, Anmerkungen entfernen | L | G | P3 | ok (live, 4.7.8, GUI) (`live_remove_annotations`) |
| F07 | Fingersatz, Bogenstriche | L | - | P3 | ok (live, 4.7.8, GUI) (Fingersatz; Auf-/Abstrich `live_add_articulations`) |

## G. Layout und Stil

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| G01 | Stil lesen/setzen | F+L | G S | P2/P3 | ok (live, 4.6.5, GUI) (`live_get_style`/`live_set_style`) |
| G02 | Stildatei laden (`-S`) | F | S | P2 | ok |
| G03 | Seitenformat, Raender, Skalierung | L | - | P3 | ok (live, 4.6.5, GUI) (Stil `pageWidth` u. a.) |
| G04 | Abstaende, Zeilenhoehen, Schriftarten | L | - | P3 | ok (live, 4.6.5, GUI) (Stil-Schluessel) |
| G05 | Rahmen (Frames) und Textblocks | L | - | P3 | ok (live, 4.7.8, GUI) (`live_insert_frame` vbox/hbox/textframe; in 4.6.5 nicht moeglich) |
| G06 | Notenzeilen verbergen/anzeigen | L | G | P3 | `live_set_staff` `visible` (4.7.8 live und im Bild geprueft) |

## H. Wiedergabe und Klang

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| H01 | Klangprofil (Sound Profile), Instrumentklang | F+L | G | P2/P3 | ok (`--sound-profile`) |
| H02 | Lautstaerke/Velocity, Pan | L | - | P3 | teilweise (`live_set_part`) |
| H03 | Wiedergabe starten/stoppen | L | - | P3 | bewusst nicht (kein Ton) |
| H04 | MIDI-Export mit Optionen | F | - | P1 | ok |
| H05 | MP3/WAV-Audioexport (Bitrate) | F | - | P1 | ok (`-b`) |

## I. Import, Export, Konvertierung

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| I01 | Export PDF/PNG/SVG (Seitenbereich, Aufloesung, Trim) | F | S T | P1 | ok |
| I02 | Export MusicXML/MXL | F | S | P1 | ok (geprueft) |
| I03 | Export MIDI, MP3, MSCZ/MSCX | F | S | P1 | ok |
| I04 | Import MusicXML, MIDI, Guitar Pro, ... nach MSCZ | F | S | P2 | ok (MusicXML, MIDI geprueft: MIDI -> MSCZ; Guitar Pro gp5/gp/gpx geprueft 2026-12-10 mit basic-bend, Bends gehen verloren; ABC ueber `create_score_from_abc`) |
| I05 | Stapelkonvertierung (`-j`, Ordner) | F | S G | P2 | ok (`batch_export`, Tests in `tests/test_editing.py`) |
| I06 | Parts als PDF/MSCZ, Score-Media (JSON) | F | S | P2 | ok (`extract_parts`, Tests in `tests/test_editing.py`) |
| I07 | Ordnerueberwachung/automatisches Konvertieren | F | S | P2 | ok |
| I08 | MSCZ lesen/schreiben ohne MuseScore (MSCX-Parser) | F | - | P2 | bewusst nicht umgesetzt (riskant; MuseScore-CLI und Live-Backend genuegen) |
| I09 | MusicXML-Rundlauf mit Verlustbericht | F | - | P2 | ok |
| I10 | Vorschau-Rendering (Bild der Seite/Passage) | F+L | G T S | P1 | ok |

## J. Transformation und Analyse

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| J01 | Transponieren (Tonart, Intervall, Instrument, Passage) | F+L | S T | P2 | ok (`--score-transpose`, ungeprueft) |
| J02 | Rhythmus verdoppeln/halbieren, Quantisieren | L | G | P3 | `live_transform_measures` augment/diminish (live geprueft); Quantisieren nicht anwendbar (Notation ist bereits quantisiert) |
| J03 | Umkehrung, Krebs, Retrograde | L | G | P3 | `live_transform_measures` retrograde/invert (live geprueft) |
| J04 | Stimmen zusammenfuehren/trennen | L | G | P3 | `live_rearrange_voices` merge/split, `live_clear_voice` (live geprueft) |
| J05 | Harmonie-/Akkordanalyse | F | S | P2 | ok (aus B03) |
| J06 | Tonart-/Tonleiter-Erkennung | F | S | P2 | ok |
| J07 | Intervall- und Stimmfuehrungs-Check | F | - | P2 | ok |
| J08 | Wiederholte Takte erkennen, Wiederholungszeichen anwenden | F+L | G | P2/P3 | ok (Datei, 4.7.8) (`find_repeated_measures`: Vorschlaege; Anwenden mit `live_set_repeats`) |
| J09 | Vergleich zweier Partituren (Diff) | F | - | P2 | ok |

## K. Generierung

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| K01 | Neue Partitur aus strukturierter Beschreibung (JSON/MusicXML) | F | T S | P2 | ok |
| K02 | Neue Partitur aus Vorlage (Template) | F+L | - | P2/P3 | ok (`list_templates`, `create_score_from_template`: MuseScore-Vorlagen wie Jazz_Combo/SATB/String_Quartet, im Rundlauf geprueft; ohne Titel/Komponist: dafuer `live_set_metadata`) |
| K03 | Lead-Sheet aus Akkordfolge | F | - | P2 | ok |
| K04 | Schlagzeug-Chart/Grooves | F | G | P3 | ok (`create_drum_chart`: Step-Raster, 15 Instrumente, Haende Stimme 1 / Fuesse Stimme 2; Rundlauf und Bild geprueft) |
| K05 | Anleitung/Prompt fuer Partitur-Erzeugung (MCP-Prompt) | - | T | P1 | ok |

## L. Sitzung, Undo, Stapel, Skript

| ID | Funktion | Bk | Konk. | P | Machb. |
|---|---|---|---|---|---|
| L01 | Undo/Redo | L | G T J | P3 | ok (live, 4.6.5, GUI) (`live_undo`, `live_redo`) |
| L02 | Stapelauftrag mit Ergebnisreferenzen und Rollback | F+L | G J | P2/P3 | ok |
| L03 | Backup/Wiederherstellung vor Aenderungen | F | G | P2 | ok |
| L04 | Lange Auftraege (Jobs) mit Status | F | - | P2 | ok |
| L05 | Skript ausfuehren (Plugin-JS im Live-Backend), opt-in | L | S (`run_plugin`) | P4 | ok (live, 4.6.5, GUI) (`live_run_script`, opt-in) |
| L06 | Dateien/Plugins aus eigenem Ordner starten (`-p`), opt-in | F | S | P4 | nicht moeglich in 4.7.8 (die Kommandozeile kennt keine Plugin-Option: `MuseScore4.exe -p plugin.qml` -> 'Unknown option p'; Plugin-JS laeuft nur im Live-Backend: `live_run_script`) |

## Umsetzungsstand (Phase 1, 2026-12-09, MuseScore 4.6.5/Windows)

Umgesetzt und getestet (Unit-, Integrations- und MCP-Transport-Test): A01 (`get_capabilities`, teilweise: nur Datei-Backend), A04 (Pfad/Timeout per Umgebung, teilweise), A05 (Quelle bleibt unveraendert, Export atomar), A06 (Fehlercodes, siehe [CONTRACTS.md](CONTRACTS.md)),
B01 (`score_info`), B02 (Teile in `score_info`, teilweise), B03 (`list_elements`), B12 (Filter in `list_elements`), B13 (Zaehler je Typ, teilweise), H04/H05/I01/I02/I03 (`export_score`: pdf, png, svg, musicxml, mxl, mid, mp3, wav, flac, ogg, mscz, mscx; mp3/wav/flac/ogg nur als Format freigegeben, **nicht einzeln getestet**; Getestet: musicxml, pdf, mid, mxl, png).
Phase 2 (2026-12-09, Datei-Backend, getestet): D02/D03 nur indirekt, J01 (`transpose_score`: key, interval, diatonic; ganze Partitur), E04 (`extract_parts`), I04/I05 (Import und Stapel ueber `batch_export`; Guitar-Pro/MIDI-Import nicht einzeln getestet, MusicXML ja), K01 (`create_score`, eine Stimme pro Part, ohne Bindebogen/Dynamik/Mehrstimmigkeit), K03 teilweise (Akkordsymbole + Melodie).
Phase 3-4 (2026-12-09, Live per GUI getestet): Teile von D/E (`live_read`, `live_write_measure`), L02 Undo (`live_undo`), L05 (`live_run_script`, opt-in; zusaetzlich `run_musescore_cli`, opt-in).
Alle anderen Zeilen: nicht umgesetzt.

## Zusammenfassung und Abschaetzung

| Gruppe | Zeilen |
|---|---|
| A Verbindung/Sicherheit | 6 |
| B Lesen/Auswerten | 14 |
| C Noten/Pausen/Akkorde | 18 |
| D Takte/Struktur | 12 |
| E Instrumente/Staves/Parts | 7 |
| F Text/Beschriftung | 7 |
| G Layout/Stil | 6 |
| H Wiedergabe/Klang | 5 |
| I Import/Export | 10 |
| J Transformation/Analyse | 9 |
| K Generierung | 5 |
| L Sitzung/Undo/Skript | 6 |
| **Summe Matrixzeilen** | **105** |

**Abschaetzung (Schaetzung, nicht belegt):**
- Jede Zeile wird je nach Zuschnitt zu 1 bis 3 Tools (z. B. Noten setzen/aendern/loeschen getrennt oder als ein Tool mit `action`). Mit sinnvoller Bündelung: **ca. 110-140 Tools** fuer die gesamte Matrix.
- Theoretische Obergrenze mit feiner Aufteilung (wie bei ghchen99, das 73 Tools fuer weniger Matrixzeilen nutzt) und weiteren Spezialfeldern (Schlagzeug, Tabulatur, Gitarre, Orgel, Chor): **ca. 170-200 Tools**.
- Realistisch pro Phase: P1 ca. 15-20, P2 ca. 30-40 weitere, P3 ca. 50-60 weitere, P4 2-3. Damit liegt die Marke von 73 (ghchen99) nach P2/P3 ueberschritten.
- Zu viele Tools belasten den Kontext der KI (siehe FreeCAD: Toolsets `core`/opt-in). Empfehlung: Toolsets von Anfang an (`core`, `read`, `edit`, `layout`, `drums`, `convert`, `script`), nicht alles auf einmal anbieten.
- Alle Live-Zeilen (Bk = L) haengen an Spike S2/S3: Ohne belegte Plugin-Schreibfaehigkeit auf 4.6.5/4.7 bleibt nur der Datei-Teil (ca. 40 Zeilen) sicher.

## Nachtrag 2026-12-10 (Luecken zur Konkurrenz)

Neue Tools, geprueft mit MuseScore 4.7.8 (Windows, Temp-Kopie) bzw. Unit-Tests; 4.6.5/Linux/macOS **ungeprueft**:

| Funktion | Tool | Stand |
|---|---|---|
| Elemente faerben/zuruecksetzen | `live_color_range` | ok (4.7.8) |
| Takte pro System | `live_set_measures_per_system` | ok (4.7.8) |
| Taktbereich markieren | `live_select_measures` | ok (4.7.8) |
| Gleiche Passagen zu Wiederholung | `live_collapse_repeat` | ok (4.7.8, braucht aktives Fenster) |
| Klang (MIDI-Programm) | `live_set_part` `midi_program` | ok (4.7.8) |
| Metadaten/Titelrahmen in Datei | `set_metadata` | ok (Unit-Test, Bild) |
| Tempozeichen in Datei | `set_tempo` | ok (Unit-Test, Bild); Mehrstimmen ungeprueft |
| Nur gewaehlte Parts behalten | `keep_parts` | ok (Unit-Test, Bild) |
| Mute-Schalter | - | nicht moeglich (`Channel.mute` nicht setzbar) |
| Balken ueber Pausen | `live_beam_over_rests` | ok (4.7.8, Notenbild) |
| Instrumentenliste | `list_instruments` | ok (Windows); Linux-AppImage ohne Datei, `MUSESCORE_INSTRUMENTS` |
| Akkordanalyse | `analyze_harmony` | ok (Unit-Test), Schablonenvergleich, keine Funktionsanalyse |
| Einzelne Instrumente als Notenblatt | `export_instruments`, `keep_parts` (staves) | ok (Unit-Test, Notenbild); Voltas/Triolen ungeprueft |
| Part-Partitur (MuseScore-Auszuege) | - | nicht moeglich per Plugin-API (Probe 4.7.8) |

## Nachtrag 2026-12-15 (Uebe-Mixe)

| Funktion | Tool | Stand |
|---|---|---|
| Uebe-Mixe fuer Choere/Ensembles (Stimme lauter, ohne Stimme, Stimme allein, Panorama, Gesamtmix) | `export_rehearsal_tracks` | ok (MuseScore 4.7.8 Windows, `tests/test_rehearsal.py` misst die Pegel je Stimme im WAV; MP3 mit Bitrate einmal ausgefuehrt). Weg: `audiosettings.json` der Kopie (`out.volumeDb`, `out.balance`); `muted` und MIDI-Lautstaerke im MSCX wirken im CLI-Export nicht. Ungeprueft: 4.6.5, Linux/macOS, Muse Sounds, Parts mit Instrumentenwechsel |

## Nachtrag 2026-12-15 (Plan `docs/PLAN.md`)

Geprueft mit MuseScore 4.7.8 unter Windows (Temp-Dateien, Unit-Tests, Notenbilder angesehen); 4.6.5/Linux/macOS **ungeprueft**:

| Funktion | Tool | Stand |
|---|---|---|
| Import aus ABC-Notation | `create_score_from_abc` | ok (`tests/test_abc.py`, Notenbild: Auftakt, Wiederholung, Voltas, Akkordsymbole, Liedtext, Titelrahmen) |
| Tonumfang je Instrument | `check_instrument_ranges` | ok (`tests/test_ranges.py`, Chorstimmen und Klarinette in B) |
| Lektorats-Bericht | `proofread_score` | ok (`tests/test_proofread.py`, alle eingebauten Fehler gefunden) |
| Songbook/Setliste als PDF | `create_songbook` | ok (`tests/test_songbook.py`, Seitenzahlen und Inhaltsverzeichnis im Bild geprueft) |
| Lead-Sheet | `create_lead_sheet` | ok (`tests/test_leadsheet.py`, Notenbild) |
| Harmonien live eintragen | `live_apply_harmony` | Python-Seite per FakePlugin-Test; live **ungeprueft** |
| Akkordsymbole umrechnen (Kapo, Nashville, roemisch) | `convert_chord_symbols` | ok (`tests/test_chords.py`, Darstellung in MuseScore per Bild) |
| Vereinfachte Fassung | `simplify_score` | ok (`tests/test_simplify.py`, Notenbild) |
| Liedtext mit Silbentrennung | `add_lyrics` | ok mit eigenen Regeln (`tests/test_lyrics.py`); Englisch nur ungefaehr; `pyphen` **ungeprueft** (nicht installiert) |
| Uebungsblaetter mit Loesung (Notennamen, Intervalle, Dreiklaenge, Tonarten, Tonleitern, Rhythmus) | `create_exercise_sheet` | ok (`tests/test_exercises.py`, Notenbilder angesehen); Rhythmus ohne Triolen/Synkopen ueber Taktgrenzen, Tonleitern nur aufwaerts |

## Funktionen der anderen Server und unsere Loesung (2026-12-10)

| Funktion bei anderen | Unsere Loesung |
|---|---|
| `set_end_notes` (ghchen99) | `add_text_frame` (position end) |
| `set_song_structure` (ghchen99) | `live_mark_sections` (Probenziffern) + `add_text_frame` mit `structure=true` |
| `number_bars_as_played`/`renumber` | `number_bars_as_played` (Datei-Tool, folgt Wiederholungen, Voltas, D.C./D.S., Fine/Coda); einzelne Taktnummern mit `live_set_measure` |
| `find_groove_sections`, `apply_measure_repeats` | `find_repeated_measures` (gleiche Takte finden) + `add_measure_repeats` (Taktwiederholungszeichen, Datei-Tool) bzw. `live_collapse_repeat` (Wiederholungsklammern) |
| `remove_articulations` | `live_remove_articulations` |
| `add_label` | `live_add_label` |
| `get_cursor_info`, `next_element`, `go_to_measure` u. a. (Cursor-Navigation) | bewusst nicht: jedes Tool adressiert Takt/Schlag/Zeile direkt, ein Cursor ist unnoetig |
| `render` von Taktausschnitten | bewusst nicht: `export_score` (PNG/SVG/PDF) der ganzen Seite genuegt; Zuschnitt nur mit Seitengeometrie moeglich, Aufwand ohne Nutzen |
| `set_properties` (beliebige Eigenschaften) | nur im opt-in Skript-Toolset (`live_run_script`) |
| `simplify_roll` | `live_add_ornaments` (Tremolo) bzw. `live_transform_measures`; kein eigenes Tool |
| `restore_backup` | `live_remove_instrument` mit `backup=true` schreibt eine MusicXML-Sicherung in den Temp-Ordner; `list_backups` zeigt sie, `restore_backup` schreibt sie als neue Partitur-Datei (die offene Partitur wird nie ersetzt). Datei-Tools aendern nie das Original |
| `midi_to_score` (strongbeen04) | `export_score` nimmt .mid/.midi als Quelle und schreibt .mscz (geprueft: MIDI -> mscz) |
| `watch_folder` | bewusst nicht: ein Dauerprozess passt nicht zu einem MCP-Aufruf; `list_scores` + `batch_export` auf Zuruf |
| `run_plugin` | bewusst nicht; `live_run_script` nur im opt-in Skript-Toolset |
| `make_part_score` | `keep_parts` / `export_instruments` (Kopie mit weniger Instrumenten); echte MuseScore-Auszuege per Plugin-API nicht anlegbar |
| `transpose_for_instrument` (strongbeen04) | `transpose_for_instrument` (18 transponierende Instrumente, beide Richtungen) |
| `generate_score`, Dorico | bewusst nicht |
