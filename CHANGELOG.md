# Changelog

Neueste Eintraege oben; nur gepruefte Aenderungen.

## 2026-12-23 - Praxistest live: Lied analysiert, Akkorde verbessert, Klavierbegleitung

- Test an "Ein Stern strahlt in der dunklen Nacht" (A-Dur, 17 Takte, Melodie mit vorhandenen Akkorden) im offenen MuseScore 4.7.8 ueber das Dev-Plugin. Pro Melodienote geprueft, ob sie Akkordton des gueltigen Symbols ist: nur 2 Treffer ausserhalb (T3 Schlag 1, T4 Schlag 2). Sechs Akkordsymbole live ersetzt (T4 E9, T10 Bm7, T11 Esus4 und C#7, T12 B7, T13 E9; `live_remove_annotations` + `live_set_chord_symbols`).
- Zweiter Part "Klavier" (`live_add_instrument`), Begleitung per `live_write_measure` (Takte 2-17): rechte Hand Achtelarpeggio (Terz-Quinte-Septime bei 7er-Akkorden, naechstliegende Lage), linke Hand Bass je Akkord, Schlussakkord; Dynamik und "dolce"/"rit." per `live_add_markings`. Notenbild in MuseScore angesehen; **Klang nicht angehoert**, musikalische Qualitaet nur nach Augenschein.
- Kopie ueber Datei > Speichern als in `Documents\MuseScore4\Scores\Weihnachten\Ein_Stern_strahlt_in_der_dunklen_Nacht_Klavierbegleitung.mscz`; Originaldateien unveraendert (Aenderungsdatum 2022). Erzeugungsskript nur im Scratchpad, nicht im Repository (kein Server-Tool dafuer).

## 2026-12-23 - README: Prompts und Beispielanfragen

- `README.md` und `README.de.md`: Abschnitt "Prompts" (Tabelle der sechs Prompts mit Argumenten) und "Example requests"/"Beispielanfragen" unter "What you can do with it". Nur Doku; nicht committet, kein Release, keine CI. Registrierung der Prompts ist getestet (`tests/test_prompts.py`), das Verhalten eines Assistenten mit den Prompts und die Beispielsaetze selbst sind **ungeprueft**.

## 2026-12-23 - Release 0.27.0: Funktionsanalyse, Stimmfuehrung, ABC-/LilyPond-Export, MCP-Prompts, Notationsregeln (108 Tools, 110 mit Skript-Toolset)

- Auf Grundlage des Vergleichs mit anderen MCP-Servern (music21-MCP u. a.; Angaben aus Verzeichnisseiten, nicht selbst getestet) drei Luecken geschlossen:
  - `analyze_functions` (`functions.py`): Tonart, Stufen mit Funktion und Kadenzen. Tests: C-Dur I-IV-V-I mit authentischer Kadenz, a-Moll i-iv-V7-i, vorgegebene Tonart, Stufenbezeichnungen.
  - `check_voice_leading` (`voiceleading.py`): Parallelen, verdeckte Intervalle, Kreuzung (Partiturreihenfolge), Abstand, Spruenge. Tests: Quintparallelen, Oktavparallelen, Kreuzung, Filter, Fehlerfaelle.
  - `export_notation` (`textexport.py`): ABC und LilyPond. **ABC im Rundlauf geprueft** (Export, erneuter Import, gleiche Noten/Bindebogen/Triole/Liedtext/Wiederholungen); **LilyPond nicht kompiliert (ungeprueft)**, nur Struktur getestet.
  - Sechs MCP-Prompts (`prepare_rehearsal`, `review_score`, `simplify_and_reduce`, `lead_sheet_workflow`, `compose_from_idea`, `edit_live`); der Test prueft, dass jeder genannte Tool-Name existiert.
- CI (Lauf 51417221677): Linux und Windows gruen, 186 Tests lokal unter Windows OK. macOS: drei Versuche ohne Runner (0 Schritte), der vierte Versuch am 2026-12-25 lief durch, alle drei Jobs gruen (Lauf 51417221677). Das war die Test-Suite auf macOS, nicht das Live-Plugin.
- Notationsregeln live (`live_apply_notation_rules`, plus `live_write_measure` mit `notation_rules`, Standard an): Balkengruppen nach Taktart (4/4 und 2/2 nach Schlaegen, 3/4 nach Schlaegen, 6/8, 9/8, 12/8 zu je 3 Achteln, 5/8 = 3+2, 7/8 = 3+2+2, 16tel-Taktarten) und Haelse bei zwei Stimmen im System (Stimme 1 oben, Stimme 2 unten). **Live in MuseScore 4.7.8 geprueft:** Pause + drei Achtel zeigt erste Note mit Fahne, die folgenden zwei gebalkt; 16tel mit Pause im Schlag werden ueber die Pause gebalkt. Entdeckt: `Chord.beamMode` zaehlt in 4.7 0 = auto, 1 = none, 2 = begin (nicht 1 = begin); `live_format_notes` (begin/middle/end/none) und der Balken-Code entsprechend korrigiert. **Live nachgeprueft (4.7.8, 2026-12-23):** Halsrichtung bei zwei Stimmen (Stimme 1 oben mit Fahne/Balken, Stimme 2 unten), 3/4 (Pause + C, D-E, F-G), 6/8 (3+3), 5/8 (3+2), 7/8 und `live_apply_notation_rules` mit `reset` (7/8 danach 3+2+2). **Grenze:** MuseScore bricht Balken in 7/8 standardmaessig 3+2+2; 2+2+3 laesst sich nicht erzwingen (beamMode 3 und 4 wirken nicht, Standardbrueche lassen sich nicht aufheben), deshalb nutzt die Regel fuer 7/8 3+2+2 (nach der Regel zulaessig). **Ungeprueft:** Balken ueber Taktstriche, 9/8, 12/8, 2/2, Taktarten mit Sechzehnteln.
- `proofread_score`: zwei neue Pruefungen (an einer in MuseScore gespeicherten Live-Kopie geprueft: Melisma ohne Bogen gemeldet, Melisma mit per `live_add_connection` gesetztem Bogen nicht) `melisma_slurs` (mehrere Noten auf einer Silbe ohne Bindebogen ueber alle) und `syncopation` (Note ueber die Taktmitte in 4/4 und 2/2, mit Haltebogen zu teilen). Test `tests/test_proofread.py` (neuer Fall mit Melisma mit/ohne Bogen und Synkope) OK; Zahl der Pruefungen 11.
- Tests: `tests/test_harmony_tools.py` (5), `tests/test_textexport.py` (3), `tests/test_prompts.py` (1), `tests/test_script.py` (Zaehlung 107/109).
- Beobachtung (nicht behoben): `abc.py` uebernimmt den Namen der ersten `V:`-Stimme nicht in den Part-Namen (V:1 name="Upper" ergibt "Part 1").
- Version noch 0.26.1; Release nicht erfolgt.

## 2026-12-16 - Live-Test der Plugin-Aenderungen, Fehler beim Kopieren von Triolen behoben

- Live-Test auf dem Rechner (MuseScore 4.7.8, eigene Instanz, Testkopie im Temp-Verzeichnis, Dev-Lader `musescore_mcp_live_dev`):
  - `live_apply_harmony`: Akkordsymbole (C, Fadd9, F, Gadd9, Em7/G, C) erscheinen im Notenbild. **Geprueft.**
  - `live_add_connection` (tie): Haltebogen zwischen den zwei gleichen Halben in Takt 5 entsteht (bei vorderem MuseScore-Fenster mit gewaehlter Note). **Geprueft.**
  - `live_copy_measures`: Takt 1-5 nach 6-10 kopiert (Triole, Akzent, Staccato, Fermate, Tempo 96/120, Akkordsymbole); im Notenbild sichtbar. **Geprueft** - erst nach der Korrektur unten.
- Fehler gefunden und behoben: Das Plugin meldet bei Triolennoten die geschriebene Laenge (`duration.ticks`), `live._measure_plan` rechnete mit der klingenden Laenge und lehnte echte Triolen mit "only tuplets of 3 equal notes" ab. Der Unit-Test verwendete unrealistische Tickwerte (160 statt 240) und hat das nicht gezeigt. Korrektur in `src/musescore_mcp/live.py`, Test angepasst (`tests/test_live.py`, 13 Tests OK).
- Version 0.26.1 (`pyproject.toml`, `__init__.py`) enthaelt die Korrektur; 0.26.0 enthaelt den Fehler noch.
- Weiterhin ungeprueft: macOS-Live-Plugin, MuseScore 4.6.5, pyphen.

## 2026-12-16 - Release 0.26.0

- Version 0.26.0 (`pyproject.toml`, `__init__.py`): enthaelt die zehn Tools und `live_apply_harmony` aus dem Plan-Lauf vom 2026-12-15 (ABC-Import, Tonumfang, Lektorat, Songbook, Lead-Sheet, Akkorde, Vereinfachen, Liedtext, Uebungsblaetter, Uebe-Mixe) und die sechs Tools vom 2026-12-16 (104 Tools, 106 mit Skript-Toolset).
- CI: Runner-Label wieder `macos-latest` (`macos-14` wird von GitHub nicht unterstuetzt). CI-Lauf 49736234700 zu 923e55d: Ubuntu, Windows und macOS gruen (Datei-Backend, alle Tests).
- Live-Test auf dem Rechner (eigene MuseScore-Instanz, Testkopie) vorbereitet, wegen gesperrtem Bildschirm nicht gelaufen; Skript im Scratchpad.
- Ungeprueft in diesem Release: Plugin-Aenderungen live (`live_apply_harmony`, Kopieren mit Triolen/Artikulationen/Tempo, Tie-Korrektur), macOS, MuseScore 4.6.5.

## 2026-12-16 - Sechs neue Datei-Tools und mehr Uebungsarten (104 Tools, 106 mit Skript-Toolset)

- Neu (alle ohne Live-Plugin): `export_lyrics` (Liedtext als Text je Strophe, optional .txt; `lyrics.py`), `list_chords` (Akkordsymbole mit Haeufigkeit und Taktliste; `chords.py`), `analyze_difficulty` (Stufe 1-5 je Stimme und gesamt, **Heuristik**; `difficulty.py`), `compare_scores` (Unterschiede je Staff/Takt und Kategorie; `compare.py`), `export_click_track` (WAV mit Einzaehler, Tempo-Marken, Wiederholungen; `clicktrack.py`), `create_piano_reduction` (Chor auf zwei Klaviersysteme; `pianoreduction.py`).
- `create_exercise_sheet` neue Arten: `inversions`, `scales_down`, `modes` (dorisch bis lokrisch), `triplets` (Zaehlung `1 trip let`), `transposition` (Motiv plus Intervallanweisung, zwei Takte je Aufgabe).
- Geprueft (Windows, MuseScore 4.7.8): `tests/test_readouts.py`, `test_difficulty.py`, `test_compare.py`, `test_clicktrack.py`, `test_pianoreduction.py`, `test_exercises.py` (9 Tests) je OK; Notenbilder der neuen Uebungsblaetter und des Klavierauszugs angesehen.
- Grenzen: Klavierauszug rundet auf Sechzehntel (Triolen gehen verloren), verteilt nur per Tonhoehe und uebernimmt keinen Text/keine Dynamik; Klickspur folgt keinen Ritardandi; Schwierigkeitsstufen sind eine Schaetzung. Gesamtsuite, Linux/macOS: siehe memory.md.

## 2026-12-15 - Uebungsblaetter: Tonleitern und Rhythmus

- `create_exercise_sheet` (`src/musescore_mcp/exercises.py`) kennt jetzt `kind="scales"` (eine Oktave aufwaerts: Dur sowie natuerliches/harmonisches/melodisches Moll, je nach Schwierigkeit bis 7 Vorzeichen; Namen wie `gis-Moll harmonisch` bzw. `G# harmonic minor`) und `kind="rhythm"` (ein 4/4-Takt aus Vierteln, Halben, Achteln, Punktierten, Sechzehnteln und Pausen; die Antwort ist die Zaehlung, z. B. `1 e + a (2) 3 + 4`, Pausen in Klammern). Bestimmen und Notieren, Loesungsblatt, `seed` wie bei den anderen Arten. Anzahl der Tools unveraendert (98/100).
- Geprueft (Windows, MuseScore 4.7.8): `tests/test_exercises.py` 8 Tests OK (Schreibweise der Tonleitern inkl. Doppelkreuz, Zaehlung, Notenanzahl auf den Blaettern, Reproduzierbarkeit mit `seed`); Notenbilder von Tonleiter- und Rhythmusblaettern angesehen. Nicht committet.
- Ungeprueft: Gesamtsuite nach dieser Aenderung, Linux/macOS. Grenzen: Tonleitern nur aufwaerts, Rhythmus ohne Triolen und ohne Bindebogen ueber Taktgrenzen; die Zaehlung steht als Text unter der ersten Note, nicht unter jeder Note.

## 2026-12-15 - CI: macOS-Runner auf macos-14

- `.github/workflows/ci.yml`: `macos-latest` durch `macos-14` ersetzt. Anlass: der macOS-Job des Laufs zu 500cc73 wurde dreimal nach 15 Minuten in der Warteschlange ohne Schritt abgebrochen (kein Runner zugewiesen), Ubuntu und Windows waren gruen. Ob die feste Version hilft, ist **ungeprueft** (Ursache bei GitHub vermutet, nicht belegt).

## 2026-12-15 - CI: Zeitlimit fuer macOS

- `.github/workflows/ci.yml`: Job-Zeitlimit fuer `macos-latest` von 40 auf 60 Minuten (Linux/Windows bleiben bei 40). Anlass: macOS-Job des Laufs zu 169785d abgebrochen; er hatte keinen Schritt ausgefuehrt (vermutlich kein freier Runner), das Zeitlimit war also nicht die Ursache, die Suite waechst aber (160 Tests). Nicht committet/gepusht; Wirkung auf GitHub **ungeprueft** (CI erst am Schluss, Benutzerwunsch).

## 2026-12-15 - Plan abgearbeitet: ABC, Tonumfang, Lektorat, Songbook, Lead-Sheet, Akkorde, Vereinfachen, Liedtext, Uebungsblaetter (98 Tools, 100 mit Skript-Toolset)

- Neue Datei-Tools: `create_score_from_abc` (eigener ABC->MusicXML-Konverter, `abc.py`), `check_instrument_ranges` (`ranges.py`, Umfaenge aus `instruments.xml`, Liste `instruments_4_7.json` mit Umfaengen neu erzeugt per `scripts/build_instrument_list.py`), `proofread_score` (`proofread.py`), `create_songbook` (`songbook.py`, neue Abhaengigkeit `pypdf`, BSD-3-Clause), `create_lead_sheet` (`leadsheet.py`), `convert_chord_symbols` (`chords.py`: transponieren, Kapo, Nashville, roemisch), `simplify_score` (`simplify.py`), `add_lyrics` (`lyrics.py`, Silbentrennung DE/EN mit eigenen Regeln, `pyphen` optional), `create_exercise_sheet` (`exercises.py`: Notennamen, Intervalle, Dreiklaenge, Tonarten mit Loesungsblatt). Neues Live-Tool `live_apply_harmony`.
- Geaendert: ABC `M:none` schreibt eine unsichtbare Taktangabe; ABC-Akkorde `add9`/`7sus4` mit MusicXML-Stufen (in MuseScore als Cadd9/G7sus4 geprueft); `list_elements` wandelt Namen nur noch bei Noten in Unicode-Vorzeichen (Akkordsymbole wie `Bb7` bleiben); `live_copy_measures` kopiert jetzt Triolen gleicher Noten, Artikulationen, Fermaten und Tempo (Plugin-`read` liefert `articulation_kinds`, `tuplet`, Tempo-`bpm`); `live_add_connection(tie)` schaltet schon gebundene Noten nicht mehr um und nennt bei Fehlschlag die bekannten Ursachen.
- Doku: `docs/PLAN.md` (Status je Punkt), README/README.de, `docs/CONTRACTS.md`, `docs/COVERAGE.md` (Nachtrag, Guitar-Pro-Import als geprueft vom 2026-12-10 nachgetragen), `docs/LICENSES.md` (pypdf, pyphen optional).
- Geprueft (Windows, MuseScore 4.7.8): `.venv/Scripts/python -B -m unittest discover -s tests -p "test_*.py"` -> 160 Tests OK (912 s); Notenbilder von ABC-Import, Lead-Sheet, Vereinfachung, Akkordumrechnung und Uebungsblaettern angesehen, Songbook-Seiten per LibreOffice gerendert.
- Ungeprueft: alle Plugin-Aenderungen live (`live_apply_harmony` nur per FakePlugin, Kopieren von Triolen/Artikulationen/Tempo, Tie-Umschaltung), `pyphen`-Weg, MuseScore 4.6.5, Linux/macOS (CI laeuft erst mit diesem Commit).

## 2026-12-15 - Uebe-Mixe fuer Choere und Ensembles (88 Tools, 90 mit Skript-Toolset)

- Neu: Datei-Tool `export_rehearsal_tracks` (`src/musescore_mcp/rehearsal.py`). Es schreibt je Stimme eine Audiodatei `<Partitur> - <Stimme> - emphasized|without|solo.<mp3|wav|flac|ogg>`, wahlweise mit Gesamtmix, Panorama (Stimme links, Rest rechts), Pegeln `focus_db`/`others_db` (-60..12 dB) und MP3-Bitrate. Weg: In einer Temp-Kopie werden `out.volumeDb` und `out.balance` in `audiosettings.json` gesetzt, danach folgt der CLI-Audioexport. Nicht-MSCZ-Quellen werden zuerst nach MSCZ konvertiert. Die Quelle bleibt unveraendert.
- Geprueft (MuseScore 4.7.8 Windows): Probe mit -30 dB, Panorama und -100 dB per Goertzel-Pegelmessung im WAV. `muted` in `audiosettings.json` und MIDI-CC7 im MSCX wirken im CLI-Export nicht. `tests/test_rehearsal.py` (4 Tests) und die Gesamtsuite: 115 Tests OK. MP3 mit 128 kbps einmal ausgefuehrt (4 Stimmen x 2 Mixe, etwa 3 s je Datei).
- Ungeprueft: MuseScore 4.6.5, Linux/macOS, Muse Sounds statt MS Basic, Parts mit Instrumentenwechsel und Akkordsymbol-Spuren.

## 2026-12-15 - CI nur bei Code-Aenderungen

- `.github/workflows/ci.yml`: Push und Pull Request starten die CI nur noch bei Aenderungen unter `src/`, `tests/`, `plugin/`, an `pyproject.toml` oder an der Workflow-Datei selbst; reine Doku-Commits (README, CHANGELOG, memory.md, docs/) loesen keinen Lauf mehr aus. Manueller Start (`workflow_dispatch`) bleibt. Ungeprueft: Verhalten auf GitHub (erst beim naechsten Doku-Commit sichtbar).

## 2026-12-15 - Sponsoring ueber FUNDING.yml

- Neu: `.github/FUNDING.yml` (GitHub Sponsors `JakobThiessen`, PayPal als eigener Link) fuer den Sponsor-Button auf GitHub. PayPal-Badge aus `README.md` und `README.de.md` entfernt. Ungeprueft: Anzeige des Sponsor-Buttons auf GitHub (erst nach Push; der GitHub-Sponsors-Eintrag wirkt nur mit freigeschaltetem Sponsors-Profil).

## 2026-12-10 - Version 0.25.0

- Release 0.25.0 (87 Tools, 89 mit Skript-Toolset): `transpose_for_instrument`, `list_backups`/`restore_backup`, `add_measure_repeats` (auto), `add_text_frame`, `number_bars_as_played` (Wiederholungen, Voltas, D.C./D.S.), Taktwiederholungszeichen, Artikulationen entfernen, Beschriftungsfelder, `list_instruments` mit eingebauter Fallback-Liste. CI-Lauf fuer d41f0b8 gruen. Ungeprueft: neue Live-Tools mit MuseScore 4.6.5/Linux, Plugin unter macOS, Live-Bindebogen-Befehl in der laufenden Sitzung (siehe memory.md).

## 2026-12-10 - Restpunkte: Transponieren nach Instrument, Backup-Wiederherstellung, Auto-Wiederholungszeichen, Taktnummern mit Voltas/D.C. (87 Tools, 89 mit Skript-Toolset)

- Neu: `transpose_for_instrument` (18 Instrumente, beide Richtungen, geprueft: Klarinette B C4->D4, Tenorsaxofon +M2+Oktave, Horn zurueck), `list_backups` und `restore_backup`, `add_measure_repeats` mit `auto=true` und `sizes` (Triolen und zweite Stimme getestet), `number_bars_as_played` folgt jetzt Wiederholungen mit Zaehlung, Voltas, D.C./D.S., Fine und Coda (Spielreihenfolge `playing_order`, Unit-Tests fuer Wiederholung, Volta, zwei Abschnitte, D.C. al Fine, D.S. al Coda) und setzt Offsets als Differenzen (vorher bei mehreren Abschnitten falsch addiert). `list_instruments` faellt ohne `instruments.xml` auf die mitgelieferte Liste (MuseScore 4.7.8, 589 Instrumente) zurueck. `keep_parts` bewegt jetzt auch Marker/Jumps; getestet mit Voltas, Tempo, Probenziffer, Triolen und Stimme 2 im behaltenen Part.
- Geprueft (MuseScore 4.7.8 Windows, `tests/live_backup_gui_check.py`): `live_remove_instrument(backup=true)` schreibt die .mxl im Temp-Ordner, `list_backups` zeigt sie, `restore_backup` erzeugt eine neue .mscz. Gesamtsuite Windows 111 Tests OK; Datei-Tests auf MuseScore 4.6.5 (WSL) 34 Tests OK.
- Ungeprueft: die neuen Live-Tools auf 4.6.5/Linux, das Plugin auf macOS, Tonart-Besonderheiten bei `transpose_for_instrument` (Vorzeichen werden mit transponiert).

## 2026-12-10 - Taktwiederholungszeichen, Artikulationen entfernen, Labels (84 Tools, 86 mit Skript-Toolset)

- Neu: `add_measure_repeats` (Datei-Tool; Zeichen fuer 1/2/4 Takte, prueft Gleichheit mit den Takten davor, Notenbild: Ein-Takt-Zeichen und Zwei-Takt-Zeichen mit "2" korrekt), `live_remove_articulations` und `live_add_label` (GUI-Check `tests/live_articulation_gui_check.py` an 4.7.8: nach dem Speichern bleibt nur der Akzent, Label mit Rahmen und Hintergrund #ffd0d0 in der Datei; Fehlerfaelle abgelehnt). Gestrichen (siehe `docs/COVERAGE.md`): Cursor-Navigation, Taktausschnitt-Render, `set_properties` ausserhalb des Skript-Toolsets. Ungeprueft: `add_measure_repeats` im MuseScore-Fenster geoeffnet/Wiedergabe, Mehrstimmen/Triolen in den Gruppen, Linux/macOS.

## 2026-12-10 - Rest der Konkurrenzfunktionen (81 Tools, 83 mit Skript-Toolset)

- Neu (Datei-Tools): `add_text_frame` (Schlussnotiz/Notizseite/Abschnittsliste aus Probenziffern), `number_bars_as_played`. Geprueft: `tests.test_filemeta` (Rahmen + Nummerierung), Notenbild (Rahmen mit Text unter dem Notensystem, Taktnummern 1, 2, 5, 6 nach Wiederholung). `midi_to_score` geht schon ueber `export_score` (.mid -> .mscz geprueft). Uebrige Funktionen und unsere Loesung/Begruendung: `docs/COVERAGE.md`, Abschnitt "Funktionen der anderen Server". Ungeprueft: Rahmen mit Mehrzeilentext in MuseScore GUI, Voltas/D.C. bei der Nummerierung (nicht verfolgt).

## 2026-12-10 - Version 0.24.0

- Release 0.24.0 (79 Tools, 81 mit Skript-Toolset): Farbe, Systemsperren, Auswahl, Wiederholung zusammenfassen, Klang, Balken ueber Pausen, Metadaten, Tempo, Instrumentenliste, Akkordanalyse, Instrumentenauszug. CI-Lauf fuer 1be5464 gruen auf Windows/Linux/macOS.

## 2026-12-10 - Instrumentenauszug (79 Tools, 81 mit Skript-Toolset)

- Neu: `export_instruments` (einzelne Instrumente als Notenblatt, Datei-Tool); `keep_parts` nimmt jetzt auch `staves` und darf Part 1 entfernen: Titelrahmen, Wiederholungen, Umbrueche, Tempo, Probenziffern, Voltas wandern auf die erste verbleibende Zeile. Geprueft: `tests.test_filemeta` (5 OK), Notenbild des Auszugs (Titel, Komponist, Tempo, nur Instrument C). `live_remove_instrument` hat `backup` (MusicXML-Export in den Temp-Ordner vor dem Entfernen): **ungeprueft** im laufenden MuseScore. Probe: Part-Partituren (Auszuege) lassen sich per Plugin-API nicht anlegen (`curScore.excerpts` nur lesbar, `cmd("parts")` oeffnet nur den Dialog); `make_part_score` der Konkurrenz ist ebenfalls eine Kopie mit weniger Instrumenten, nicht MuseScores Auszugsfunktion. Ungeprueft: Voltas/Mehrstimmen/Triolen beim Verschieben, Linux/macOS.

## 2026-12-10 - Restliche Konkurrenzfunktionen (78 Tools, 80 mit Skript-Toolset)

- Neu: `live_beam_over_rests` (Balken ueber Pausen; GUI-Check `tests/live_beam_gui_check.py` an 4.7.8: Balken laeuft im Notenbild von der 16tel-Note ueber die Pause zur Achtel), `list_instruments` (liest `instruments.xml` der Installation, 589 Instrumente auf Windows/4.7.8), `analyze_harmony` (Akkordnamen aus MusicXML-Export, Schablonenvergleich; `tests/test_analysis.py` OK: C, Dm, Am, G7, C/E). Bewusst nicht umgesetzt: `restore_backup` (Datei-Tools aendern nie das Original), `watch_folder`, `midi_to_score`, Part-Partitur im Fenster (API ungeprobt), `generate_score`/Dorico. Ungeprueft: Linux/macOS (Pfad zu `instruments.xml` dort nur vermutet; `MUSESCORE_INSTRUMENTS` als Ausweg), 4.6.5.

## 2026-12-10 - Luecken zur Konkurrenz geschlossen (75 Tools, 77 mit Skript-Toolset)

- Neu live: `live_color_range` (faerben/zuruecksetzen), `live_set_measures_per_system` (Systemsperren), `live_select_measures`, `live_collapse_repeat` (setzt Wiederholungszeichen, loescht gleiche Folgetakte, prueft Gleichheit), `live_set_part` mit `midi_program` (Klang). Neu als Datei-Tools (`filemeta.py`): `set_metadata` (Meta-Tags + Titelrahmen), `set_tempo` (Tempozeichen mit Einheit/Text), `keep_parts`. Geprueft: `tests.test_filemeta` (3 OK), Notenbild der Datei-Tools (Titel, Komponist, Largo, nur Parts A+C), GUI-Check `tests/live_more_gui_check.py` an MuseScore 4.7.8 (Windows, Temp-Kopie): Programm 40, Farbe (nur Takt 5 danach rot, Takt 6 zurueckgesetzt), 4 Systemsperren, Auswahl, Collapse 10 -> 8 Takte mit Wiederholungszeichen 2x; Fehlerfaelle abgelehnt. Probe: `channel.mute` laesst sich nicht setzen (bleibt false), `solo` schon (wirkungslos geprueft: ungeprueft). Ungeprueft: 4.6.5/Linux/macOS, Parts-Excerpts, Tempo bei Mehrstimmen.

## 2026-12-10 - Version 0.23.0

- Release 0.23.0 mit den sieben neuen Live-Tools (CI-Lauf 48555019064 gruen auf Windows/Linux/macOS).

## 2026-12-10 - Sieben neue Live-Tools (68 Tools, 70 mit Skript-Toolset)

- Neu: `live_delete_measures`, `live_add_spanners` (Hairpins, Voltas), `live_set_barlines`, `live_set_ghost_notes`, `live_remove_instrument`, `live_rename_instrument`, `live_move_instrument` (Plugin-Ops `delete_measures`, `spanners`, `barlines`, `ghost_notes`, `part_edit`). Geprueft mit MuseScore 4.7.8 (Windows, eigene Instanz, Temp-Kopie) ueber `tests/live_newtools_gui_check.py`: alle Aufrufe OK, Fehlerfaelle (Takt 50, Part 9) als Fehler; Ergebnis nach Speichern per MusicXML-/MSCX-Pruefung und PNG: Taktstriche double/dashed/end/dotted/heavy, Voltas 1./2., Crescendo/Diminuendo (Subtype 0/1), Ghost-Notes mit Klammern, Instrumente umbenannt (Geige), umgeordnet, entfernt, Takte 10 -> 6. `live_delete_measures` braucht das aktive MuseScore-Fenster (sonst Fehler, nichts geaendert). Ungeprueft: 4.6.5 (API-Methoden fehlen dort vermutlich), Linux/macOS, Hairpin in Mehrstimmen, andere Barline-Typen (reverse_final, double_heavy) einzeln, Hairpin ueber Taktgrenzen. Tests: `tests/test_script.py` Zaehlung 68/70, `tests/mcp_smoke.py` erweitert.

## 2026-12-10 - Konkurrenzvergleich und Neupruefung der Plugin-Grenzen

- Konkurrenz aus dem Quellcode: ghchen99/mcp-musescore 73 Tools (hat `delete_measures`, `add_volta`, Ghost-Note-Liste/Entfernen, Dateimodul `src/mscz`), mcp-score ca. 23 (mit `set_live_barline`), strongbeen04 20, JordanSucher 5 aktiv. Meine Vergleichsaussage "Voltas/Takte loeschen nur bei mir" war falsch. Neupruefung mit eigener MuseScore-Instanz (4.7.8, Windows, Temp-Kopie): Takte loeschen, Hairpin, Volta, Doppelstrich (`barlineType`), Ghost Note (`note.ghost`), Instrument entfernen (`removeParts`), Instrument umbenennen (`setInstrumentName`), Reihenfolge (`moveParts`) gehen live; Glissando nicht. Details in `docs/LIMITS.md`. Live-Tools dazu noch nicht gebaut. Ungeprueft: 4.6.5, Linux/macOS, Staff-Linien.

## 2026-12-10 - Live-Plugin unter MuseScore 4.6.5 geprueft

- CI-Lauf 48538722513 (Commit 82735d7) gruen. Live-Plugin unter Linux (WSL, Xvfb, AppImage MuseScore 4.6.5, Plugin-API 40605, Start per Ctrl+Alt+M): Bridge verbunden, `read_measures` (6 Ereignisse), `write_measure` (3 Ereignisse), `set_chord_symbols` (Am), `set_key_signature` (1 Vorzeichen ab Takt 2) und Rueckpruefung per Lesen erfolgreich. Ungeprueft: Darstellung im Bild, uebrige Live-Tools unter 4.6.5, macOS.

## 2026-12-10 - Glissando in Mehrstimmen, Guitar-Pro-Import, CI

- CI-Lauf 48535766663 (Commit 46fd850) gruen auf Windows/Linux/macOS. `tests.test_scoreedit` unter MuseScore 4.6.5 (WSL) OK (5 Tests, Ghost Notes uebersprungen). Neuer Test `test_glissando_two_voices` (Stimme 1 + Stimme 2 mit Triole, Windows 4.7.8 OK). **Guitar-Pro-Import:** `basic-bend` aus den Testdaten des MuseScore-Repositorys (GPL, nur in Temp, nicht im Repo) als `.gp5`, `.gp`, `.gpx` ueber `export_score` nach `.mscz` und MusicXML importiert (MuseScore 4.7.8, Windows): Noten vorhanden (5 bzw. 9), Bendings erscheinen nicht im MusicXML-Export. Ungeprueft: Tabulatur-Darstellung, weitere GP-Dateien, Linux/macOS.

## 2026-12-10 - Glissando bei Akkorden und Triolen geprueft

- `add_spanners` `glissandi` mit `note`/`to_note` (Akkordnoten) und Triolen-Positionen (1/3, 2/3 Schlag) auf Windows, MuseScore 4.7.8: Wiedereinlesen 4 Glissandi, MusicXML-Export zeigt slide start/stop auf E4 -> F4 (zweite Akkordnote) und der Kette C-D-E-F der Triole, Notenbild bestaetigt (auch welliges Glissando ueber den Taktstrich). Neuer Test `test_glissando_chord_and_tuplet`. Ungeprueft: Test unter Linux/4.6.5/CI, Glissando in Mehrstimmen mit Triolen in zweiter Stimme.

## 2026-12-10 - Nachpruefung 0.22.0

- Frisches venv (Windows, `pip install` des 0.22.0-Wheels, `python -I`): Version 0.22.0, 61 Tools, Plugin-QML im Paket. MuseScore 4.6.5 (WSL, AppImage, offscreen): `tests.test_scoreedit`/`tests.test_spanners` OK; gesamte Suite 75 Tests OK (3 uebersprungen); Ghost-Notes-Test wird bei 4.6-Dateiformat bewusst uebersprungen (das Tool lehnt solche Dateien ab). Ungeprueft: Glissando zwischen Akkordnoten/Triolen, Live-Plugin macOS.

## 2026-12-10 - Version 0.22.0

- Release 0.22.0 mit den Datei-Tools Glissando, `set_barlines`, `add_ghost_notes`, `delete_measures` (CI auf Windows/Linux/macOS gruen, Lauf 48514833477).

## 2026-12-10 - Weitere Datei-Tools: Glissando, Ghost Notes, Taktstriche, Takte loeschen

- Neu: `add_spanners` erhaelt `glissandi`; `set_barlines`, `add_ghost_notes`, `delete_measures` (neues Modul `scoreedit.py`). XML-Formate aus von MuseScore 4.7.8 geschriebenen Referenzdateien (MusicXML-Import von Glissando, Taktstrichen, Notenklammern). Geprueft: `tests/test_scoreedit.py` (MusicXML-Export prueft Taktstriche light-light/dashed/dotted/light-heavy, Klammern, Takteanzahl; Schutzpruefungen), Bild `docs/images/file_edits.png` (Glissando gerade/wellig mit Text, Klammer-Noten, Doppel-/gestrichelter/Schlussstrich, Takt 4 geloescht). Ghost Notes brauchen das 4.7-Dateiformat (Dateien von 4.6 werden abgelehnt). **Ungeprueft:** 4.6.5-Dateien (ausser Barlines/Delete/Glissando nicht eigens), Glissando zwischen Akkordnoten, Mehrstimmen/Triolen bei Glissando. Tools: 61 (63 mit Skript-Toolset), 95 von 105 umgesetzt, 5 teilweise.

## 2026-12-10 - Version 0.21.0

- Release mit `add_spanners` (Voltas/Hairpins als Datei-Tool), CI-Workflow (Windows/Linux/macOS), Tests auch fuer MuseScore 4.6.5 (Linux). Versionsnummer 0.21.0.

## 2026-12-10 - CI (GitHub Actions): Windows, Linux, macOS

- `.github/workflows/ci.yml`: bei Push/PR/manuell; Matrix ubuntu-24.04, macos-latest, windows-latest, jeweils echtes MuseScore 4.7.8 (AppImage / dmg / msi von github.com/musescore/MuseScore), `python -m unittest discover -s tests -p "test_*.py"`. Lauf 48508148920 (Commit 32326f4): **alle drei Jobs gruen**, damit ist das Datei-Backend erstmals unter **macOS** geprueft. Linux-Stolpersteine auf dem Runner: Systembibliotheken (libegl1, libjack, libpulse, xcb-*) und Anzeige (`xvfb-run`). Kostenlos fuer oeffentliche Repos. **Ungeprueft:** Live-Plugin unter macOS, Apple-Silicon-Besonderheiten (macos-latest ist arm64, Universal-DMG lief).

## 2026-12-10 - Tool `add_spanners`: Voltas und Hairpins auf Dateiebene

- Die Plugin-API kann beides nicht erzeugen; das neue Datei-Tool bearbeitet das MSCX (Format aus von MuseScore 4.7.8 selbst geschriebenen Referenzdateien, per MusicXML-Import von Wedges/Endings gewonnen) und schreibt eine Kopie. Relative `location`-Eintraege (Takte + Bruchteile), Enden am Taktende werden wie bei MuseScore auf den Beginn des Folgetakts gelegt, optional `repeat_end`. Pruefung: Ergebnis wird von MuseScore neu geoeffnet und gezaehlt, Test exportiert nach MusicXML und prueft die Positionen (Hairpin Beat 2 bis 4, ueber Takte, Volta 1 mit Wiederholung, Volta 2 offen). `tests/test_spanners.py` OK unter Windows 4.7.8 sowie Linux 4.7.8 und 4.6.5. **Ungeprueft:** Anzeige im Notenbild (nur Rundlauf/MusicXML), Mehrstimmen/Triolen-Takte (werden abgelehnt), mehrere Staves mit Voltas (nur Staff 1). Tools: 58 (60 mit Skript-Toolset); 91 von 105 umgesetzt.

## 2026-12-10 - MuseScore 4.6.5 (Linux/WSL, Datei-Backend)

- AppImage 4.6.5 (Build 653f38d) in WSL2: `unittest tests.test_integration tests.test_editing tests.test_drums tests.test_templates tests.test_structure tests.test_transform tests.test_plugin_install` -> 42 Tests OK (2 uebersprungen). Unterschied zu 4.7.x: `--score-elements` liefert Akkorde ohne Tonhoehen, `list_elements` kann sie dort nicht expandieren; zwei Tests entsprechend versionstolerant gemacht. **Ungeprueft:** Live-Plugin unter 4.6.5 (nur frueher unter Windows genutzt, nicht neu).

## 2026-12-10 - Volle Testsuite, Live-Plugin unter Linux, Lizenzrecherche

- `python -m unittest discover -s tests -p "test_*.py"` unter Windows: 69 Tests OK (224 s). Live-Plugin unter Linux (WSL2, AppImage 4.7.8 unter Xvfb, `QT_QUICK_BACKEND=software`): Plugin im Plugin-Manager aktiviert, Tastenkuerzel Ctrl+Alt+M vergeben (Untermenue per xdotool nicht bedienbar), Bridge im WSL-venv: `read_measures` (C D E F), `write_measure`, `set_chord_symbols` (Am), `set_key_signature` -> korrekt gelesen. **Nebenbei:** WSL2 und Windows teilen `127.0.0.1`; beim ersten Versuch hat das Windows-Plugin meiner Demo-Instanz (Temp-Kopie, PID 38292, eigener Prozess) die WSL-Bridge angesprochen und Takt 2/Akkordsymbol/Tonart der Demo-Kopie veraendert; ich habe diese Demo-Instanz beendet und den Test wiederholt. Lehre: Live-Tests unter WSL nur ohne laufende Windows-Plugin-Instanz. Lizenz-Recherche (L1) siehe `docs/RESEARCH.md`: keine allgemeine GPL-Pflicht gefunden, nicht offiziell bestaetigt. macOS weiter ungeprueft.

## 2026-12-10 - Version 0.20.0

- Release mit: `list_elements` Akkord-Expansion, `live_copy_measures` `with_text`, Balkungs-Fix, `install_live_plugin`, Linux-Test mit MuseScore 4.7.8. Versionsnummer 0.20.0.

## 2026-12-10 - Linux mit echtem MuseScore (Datei-Backend)

- Offizielles AppImage 4.7.8 (x86_64, von github.com/musescore/MuseScore) in WSL2 / Ubuntu 24.04 entpackt (`--appimage-extract`), Systembibliothek `libasound2t64` nachinstalliert, `QT_QPA_PLATFORM=offscreen`, `MUSESCORE_EXE=.../squashfs-root/AppRun`. Frische venv aus dem GitHub-Klon: `python -m unittest tests.test_integration tests.test_editing tests.test_drums tests.test_templates tests.test_plugin_install` -> 27 Tests OK (2 uebersprungen). Dabei fand sich nebenbei eine Test-Abweichung (Chord-Namen), behoben. **Ungeprueft:** Live-Plugin unter Linux (GUI), macOS, MuseScore 4.6.5.


## 2026-12-10 - Tool `install_live_plugin` (A03)

- Neues Tool: ohne Argument nur Status (installiert? aktuell per SHA-256?), mit `install=true` Plugin nach `Documents\MuseScore4\Plugins\musescore_mcp_live\` kopieren/aktualisieren (Ueberschreiben per Umgebungsvariable `MUSESCORE_MCP_PLUGIN_DIR` fuer Tests). Das Plugin ist jetzt im Wheel enthalten (`musescore_mcp/plugin/`, hatch force-include; Wheel-Inhalt geprueft). Aktivieren/Starten bleibt manuell (MuseScore-Grenze). Tests `tests/test_plugin_install.py`; Tool-Zahl 57 (59 mit Skript-Toolset); Smoke-Test ok. Zaehlung C11/A03: 89 von 105 umgesetzt, 11 teilweise.

## 2026-12-10 - Balkung (`live_format_notes.beam`) im Bild geprueft und korrigiert

- Befund (4.7.8, Screenshot): `Chord.beamMode` nimmt 3 (end) und 4 (none) still nicht an; ein Ergebnis mit lauter `middle` zeigte gar keine Balken. Fix im Plugin: `none`/`end` = neue Balkengruppe an dieser und der naechsten Note (begin); `auto` unveraendert. Live: Achtel C D E F G A B C mit `none` bei Beat 1.5 -> Balken C-D-E, F und G einzeln, A-B-C (Bild geprueft). `middle` bleibt unzuverlaessig (dokumentiert). Plugin-Aenderung: MuseScore-Neustart noetig (Dev-Loader hat sie geladen).

## 2026-12-10 - `live_copy_measures` kopiert Text mit

- Neuer Parameter `with_text` (Standard an): Akkordsymbole, Liedtext (alle Strophen), Dynamik, Staff-/Systemtext und Probenziffern werden mitkopiert; Marken im Ziel werden vorher entfernt (kein Stapeln bei wiederholtem Kopieren). Nicht kopiert (Antwort `not_copied`): Tempo-Marken (bpm nicht lesbar), Fermate/Artikulationen, Formatierung. Unit-Test `test_copy_text_annotations`; live in 4.7.8: Takte 1-4 nach 9-12, danach gelesen (Akkorde C F G7 C, Liedtext, mf/p/B jeweils genau einmal).

## 2026-12-10 - `list_elements`: Akkorde (gleichzeitige Noten) vollstaendig

- **Ursache der Beobachtung bei Schlagzeug-Charts:** MuseScore 4.7.x meldet gleichzeitige Noten als ein Element `Chord` mit Liste `notes`; die Abfrage `types=["Note"]` sah sie nicht (betraf auch Klavierakkorde). **Fix:** `Note`-Abfragen expandieren Akkorde in einzelne Noten, `Chord`-Zeilen tragen `name` = `D2+F#2`. Test `tests/test_drums.py` (24 statt 16 Noten, Chord-Namen), `tests/test_integration.py` weiter gruen.

## 2026-12-10 - Fix: falsche Schreibweise nach Tonartwechsel (0.19.1)

- **Ursache:** `live_set_key_signature` setzte nur `KeySig.key`; `concertKey` blieb ungueltig (-8). MuseScore leitete die Schreibweise spaeter geschriebener Noten daraus ab: in G-Dur wurde G zu Abb, E zu Fb, A zu Bbb.
- **Fix:** das Plugin setzt zusaetzlich `concertKey`. Belegt in 4.7.8 live (Hot-Reload): G-Dur G E F# A, Es-Dur-Vorzeichen (-3) Bb Eb Ab C, C-Dur C E G B jeweils richtig gelesen (`tests/live_key_gui_check.py`, neu). Vorher reproduziert: derselbe Aufruf lieferte Abb/Fb/Bbb. Bereits geschriebene Noten behalten ihre alte Schreibweise (mit `live_respell_notes` korrigieren). Das installierte normale Plugin braucht einen MuseScore-Neustart.

## 2026-12-10 - README: Screenshots der Live-Funktionen

- Drei Screenshots (MuseScore 4.7.8, Kopie `demo.mscz` im Temp-Ordner, Plugin per Hot-Reload-Lader): Schreiben/Akkorde/Text/Dynamik/Artikulation, Krebs, Klarinette in B. Zugeschnitten auf die Partitur.
- **Beobachtung (ungeklaert):** In dieser frisch aus MusicXML erzeugten Partitur lieferte `live_set_key_signature` (G-Dur und danach C-Dur) fuer danach geschriebene Noten falsche Schreibweisen (E5 als Fb, G5 als Abb); ohne Tonartwechsel waren alle Noten korrekt. In der alten Test-Partitur trat das frueher nicht auf. Muss separat reproduziert werden.

## 2026-12-10 - README: Statusabschnitt entfernt, EN/DE angeglichen

- Abschnitt 'Status' (Versionsverlauf, steht im CHANGELOG) aus README.md und README.de.md entfernt; Badges verlinken auf den Umsetzungsstand. Ziel, Architektur und Phasen auf den heutigen Stand gebracht (Phasen mit Stand-Spalte), beide Sprachen gleich aufgebaut.

## 2026-12-10 - README: Fortschrittszahlen und Beispielbilder

- Fortschritt aus `docs/COVERAGE.md` gezaehlt (105 Eintraege: 87 umgesetzt, 13 teilweise, 3 nicht moeglich, 2 bewusst nicht); 56 Tools. Beispielbilder in `docs/images/` (erzeugt von `docs/images/make_images.py` mit dem Datei-Backend: create_score, transpose, drum_chart, template). Bilder der Live-Funktionen fehlen noch.

## 2026-12-10 - Clones-Badge

- Workflow `traffic.yml` lief mit dem Secret `TRAFFIC_TOKEN` durch (Branch `traffic-data` angelegt); Clones-Badge in beiden READMEs ergaenzt.

## 2026-12-10 - Badges und Traffic-Sammler

- README (EN/DE): Badges Release, Downloads, Last commit, Stars, Issues, Python, MCP, Lizenz (aus GitHub), Linux (nur Paket in WSL2 geprueft). Workflow `.github/workflows/traffic.yml` und `scripts/collect_traffic.py` aus dem FreeCAD-Projekt uebernommen (Verlauf der Clones auf Branch `traffic-data`). Das Clones-Badge fehlt noch: es braucht das Repository-Secret `TRAFFIC_TOKEN` und einen ersten Lauf (**ungeprueft**).

## 2026-12-10 - Release 0.19.0

- Zusammenfassung seit 0.18.0: `create_score` mit `changes`, `list_templates`, `create_score_from_template`, `create_drum_chart` (56 Tools, 58 mit Skript-Toolset); L06, Doppel-/Schlussstrich und Ghost-Noten-Klammern in 4.7.8 geprueft und als nicht moeglich dokumentiert. Guitar-Pro-Import bleibt ungeprueft (keine Testdatei, MuseScore kann keine GP-Dateien schreiben).

## 2026-12-10 - Taktstrichtypen und Ghost-Notes geprueft: in 4.7.8 nicht moeglich

- Live gegen MuseScore 4.7.8 (Probe ueber `live_run_script`, per Undo zurueckgenommen): `BarLine.subtype` schreibgeschuetzt, `cmd()`-Namen ohne Wirkung; `Note.hasParentheses` nicht setzbar. Kein Tool umgesetzt; Dokumentation in `docs/LIMITS.md` und `docs/COVERAGE.md` (D11, C16).

## 2026-12-09 - L06 (Plugin per Kommandozeile starten) geprueft: nicht moeglich

- MuseScore 4.7.8: `MuseScore4.exe -p p.qml score.mscz` -> 'Unknown option p', `--help` listet keine Plugin-Option. Kein Tool umgesetzt; Plugin-JS bleibt im Live-Backend (`live_run_script`, opt-in). Zeile L06 in `docs/COVERAGE.md` entsprechend.

## 2026-12-09 - Schlagzeug-Charts (`create_drum_chart`)

- Neu: Tool `create_drum_chart` (Muster je Instrument als Zeichenkette auf 16tel-Raster, `x` = Schlag; kick, snare, side_stick, clap, hihat, hihat_open, pedal_hihat, crash, ride, ride_bell, tom_*, floor_tom, cowbell; Haende Stimme 1, Fuesse Stimme 2; Takte, Taktzahl, Tempo, Titel). Tests `tests/test_drums.py`; im Bild geprueft (Rock-Beat: Hi-Hat-Achtel, Snare 2/4, Bassdrum 1/3). Beobachtung: `list_elements` liefert bei Schlagzeugakkorden (Hi-Hat + Snare gleichzeitig) nur eine Note je Zeitpunkt (ungeklaert, Zaehlung im Test als Untergrenze). Jetzt 56 Tools (58 mit Skript-Toolset).

## 2026-12-09 - Neue Partitur aus Vorlage

- Neu: Tools `list_templates` (Vorlagen aus der MuseScore-Installation, `Documents\MuseScore4\Templates`, `MUSESCORE_MCP_TEMPLATES`) und `create_score_from_template` (Name oder Pfad; Vorlage bleibt unveraendert). Tests `tests/test_templates.py` (Rundlauf String_Quartet -> 4 Parts, Fehler `template_not_found`/`template_ambiguous`). Jetzt 55 Tools (57 mit Skript-Toolset).

## 2026-12-09 - `create_score`: Tempo-, Taktart- und Tonartwechsel (`changes`)

- Neu: `spec.changes` (Liste mit `measure` >= 2 und `tempo_bpm`, `beats`+`beat_type`, `key_fifths`); spaetere Takte werden gegen die dann gueltige Taktart geprueft. Test `test_create_score_tempo_time_key_changes_roundtrip` (MuseScore-Rundlauf: Tempo 90 -> 140, Tonart 0 -> 2, Taktart 4/4 -> 3/4, per `score_structure` zurueckgelesen). Damit ist auch das Lesen von Tonart/Tempo aus Dateien belegt.

## 2026-12-09 - Umsetzungsstand in den READMEs

- Tabelle 'Implementation status' / 'Umsetzungsstand' (umgesetzt / nicht moeglich / offen) in README.md und README.de.md; veraltete Zeilen C05-C07 und G05 in `docs/COVERAGE.md` auf 4.7.8 korrigiert.

## 2026-12-09 - Repository oeffentlich

- Repo auf oeffentlich gestellt, Beschreibung und Topics gesetzt (ohne 'planning phase'), Remote auf SSH umgestellt (wie im FreeCAD-Projekt).

## 2026-12-09 - Release 0.18.0 (Beta)

- Paketmetadaten (Schlagworte, Klassifizierer, URLs), README-Installationsabschnitt (Wheel + Plugin-Zip), Badges auf Beta/4.7.8, Bekannte Grenzen auf 4.7.8 aktualisiert.
- **Geprueft:** `python -m build` (Wheel + sdist); Wheel in frischer venv (Python 3.10) installiert, `musescore-mcp` startet ueber stdio, 53 Tools, `live_status` antwortet. Nicht geprueft: Installation auf einem anderen Rechner, MuseScore 4.6.5, Linux/macOS, PyPI-Veroeffentlichung.

## 2026-12-09 - Plugin-Haertung: asynchrone HTTP-Abfragen, Fokus-Hinweis (0.17.2)

- **Fix:** Plugin und Lade-Plugin fragen den Server jetzt asynchron ab (`XMLHttpRequest` ohne `false`); bisher fror MuseScore bei fehlendem oder haengendem Server ein ('reagiert nicht', Klicks gingen verloren). Belegt in 4.7.8: ohne Server laesst sich MuseScore bedienen, mit Server verbindet das Plugin; Tie, Vorschlagsnote, Slur, Rahmen und Krebs liefen danach fehlerfrei; Hot-Reload plus Syntaxfehler (alter Kern bleibt) erneut getestet, 29 Befehle ohne Fehler. Ein haengender Poll wird nach 15 s verworfen.
- Fehlermeldungen von `live_add_connection` (kein Tie/keine Vorschlagsnote erzeugt) nennen jetzt den Fokus-Hinweis (Reiter Partitur, Note anklicken).

## 2026-12-09 - Live-/Bildpruefung Transposition, Transformationen, Stimmen (nur Tests/Doku)

- **E05 live:** Klarinette in B (`bb-clarinet`) mit klingend C4 D4 E4 F#4: `live_read.written_spelling` D E F# G#; `live_set_style concertPitch` schaltet um, `live_info.concert_pitch` folgt; im Screenshot zeigt die Klarinette im Konzerttonmodus C D E F#, sonst D E F# G#.
- **Neu:** `tests/live_transform_gui_check.py` (Krebs, Umkehrung, Augmentation, Diminution, Stimmen zusammenfuehren/trennen, Stimme leeren); im Screenshot zwei Stimmen (Hals oben/unten) nach 'split' sichtbar.

## 2026-12-09 - Hot-Reload-Lader: Dauerbetrieb und Syntaxfehler getestet (0.17.1)

- **Fix:** der Lader zerstoert den alten Kern erst, wenn der neue kompiliert; bei einem Syntaxfehler laeuft der alte Kern weiter und der Lader meldet `core error (old core kept)` (Fehlerzeile im Text), dieselbe fehlerhafte Version wird nicht erneut versucht.
- **Belegt in 4.7.8:** 31 Neuladungen in 130 s (5 s bis 3 s Abstand) und ein absichtlicher Syntaxfehler; waehrenddessen 100 Befehle (`curScore.nmeasures` per `live_run_script`) ohne Fehler; Speicher von MuseScore blieb bei rund 612 MB (vorher/nachher). Nicht getestet: Betrieb ueber Stunden, grosse Kerndateien mit Last.

## 2026-12-09 - Bildpruefung der neuen Tools, Griffbilder und Stafflinien (nur Doku)

- **Im Screenshot belegt (4.7.8):** Haltebogen, Bindebogen, Vorschlagsnoten (Acciaccatura mit Schraegstrich, Appoggiatura), Probenziffer 'B', Sektionsumbruch-Symbol, Textrahmen zwischen den Systemen und ausgeblendeter Staff (`live_set_staff visible=false`, danach wieder sichtbar).
- **Neu geprueft, weiter nicht moeglich:** Griffbilder (nur `fretStrings/fretFrets/fretOffset/showNut`), Stafflinienzahl/Stafftyp (keine Setter).
- Praxis: laufender Server noetig, sonst blockieren die synchronen HTTP-Abfragen des Plugins MuseScore; nach Absturz des Servers das Plugin neu starten.

## 2026-12-09 - Entwicklungs-Lader mit Hot-Reload (0.17.0)

- **Neu:** `plugin_dev/musescore_mcp_live_dev.qml` (separat in `Documents/MuseScore4/Plugins/` ablegen und im Plug-ins-Manager aktivieren). Es holt den Plugin-Code per HTTP vom lokalen Server (`/core`, nur mit `MUSESCORE_MCP_DEV_RELOAD=1`), erzeugt ihn per `Qt.createQmlObject` und laedt ihn neu, sobald sich die Datei aendert (Pruefung alle 2 s). Belegt in 4.7.8: Kern laeuft (Poll, `curScore`, `cmd` mit Tie/Staccato/Vorschlagsnote), Versionswechsel nach Dateiaenderung ohne MuseScore-Neustart. `live_status` zeigt `dev_loader`.
- **Sicherheit:** der Lader fuehrt vom Port gelieferten Code aus; nur zur Entwicklung, normales Plugin bleibt unveraendert.
- Test: `DevCoreTest` in `tests/test_live.py`.

## 2026-12-09 - Neupruefung der LIMITS in 4.7.8: Haltebogen, Bindebogen, Vorschlagsnoten, Rahmen (0.16.0)

- **Neu (live, ab 4.7.8):** `live_add_connection` (tie, slur, acciaccatura, appoggiatura), `live_insert_frame` (vbox, hbox, textframe). Belegt per MusicXML-Export der Testkopie (tie start/stop, slur start/stop, grace) und Rueckgabe im Plugin; Bild nicht angesehen.
- **Befunde:** `cmd(...)` wirkt nur bei aktivem Hauptfenster (nicht im Plugin-Fenster); ein Tie auf eine andere Folgetonhoehe aendert die Folgenote (Tool prueft vorher); geaendertes Plugin-QML erfordert MuseScore-Neustart. Weiterhin nicht moeglich: Glissando, Voltas, Part-Name, Mute, Instrument entfernen, `writeScore`.
- Tests: 53 Tools (55 mit Skript-Toolset); `tests/live_connect_gui_check.py`.

## 2026-12-09 - Sektionen, Staff ausblenden, Transformationen, Stimmen (0.15.0)

- **Neu (live):** `live_mark_sections`, `live_clear_voice`, `live_transform_measures` (Krebs, Umkehrung, Augmentation, Diminution), `live_rearrange_voices` (merge/split); `live_set_layout` `section`; `live_set_staff` `visible`; `live_info.concert_pitch`, `live_read.written_spelling`; `score_structure.transposition`.
- **Live in MuseScore 4.7.8 geprueft** (Lese-Rueckgabe): alle neuen Tools; Darstellung im Bild **ungeprueft**.
- **Nicht moeglich:** Instrumentenreihenfolge/Klammern (E06); Quantisieren nicht anwendbar. Neue Tests: `tests/test_transform.py`.

## 2026-12-09 - Navigation, Annotationen entfernen/verschieben, Struktur (0.14.0, MuseScore 4.7.8)

- **Neu (live):** `live_add_navigation` (Segno/Coda/To Coda/Fine/D.C./D.S.), `live_remove_annotations`, `live_move_annotation`; Auf-/Abstrich und Flageolett in `live_add_articulations`; `live_read` liefert `structure`.
- **Neu (Datei):** `score_structure`, `find_repeated_measures` (`src/musescore_mcp/structure.py`, Tests `tests/test_structure.py`, Rundlauf mit echtem MuseScore belegt).
- **MuseScore 4.7.8:** `--score-elements` hat ein neues Format (ohne Optionen, gueltiges JSON); `scores.list_elements` unterstuetzt beide Formate. Alle 49 Tests bestanden.
- **Nicht moeglich (LIMITS.md):** Takte loeschen (`time-delete` wirkungslos), Hairpins.
- **GUI:** `tests/live_nav_gui_check.py` (Segno, Coda, D.S. al Coda, Auf-/Abstrich, verschobenes 'pizz.', entferntes Akkordsymbol im Screenshot bestaetigt).

## 2026-12-09 - Abdeckungsmatrix abgeglichen

- **Doku:** `docs/COVERAGE.md` Status aller Live-Zeilen und der Datei-Zeilen B07-B09, I04-I06, I08 nachgetragen (nur geprueftes als ok; MIDI-Import frisch belegt).

## 2026-12-09 - Staff-Eigenschaften (0.13.0)

- **Neu:** `live_set_staff`; LIMITS um Staff-Linien/Tab und Griffbilder ergaenzt.
- **Tests:** Bridge-Tests erweitert, GUI-Test bestanden (inkl. Stilschluessel fuer Mehrtaktpausen/Taktnummern).

## 2026-12-09 - Fingersatz und Taktnummerierung (0.12.0)

- **Neu:** `live_add_fingering`, `live_set_measure`; `live_read` zeigt `fingering`.
- **Tests:** Bridge-Tests erweitert, GUI-Test bestanden.

## 2026-12-09 - Layout und Parts (0.11.0)

- **Neu:** `live_set_layout`, `live_set_part`; `live_info` zeigt `parts`; `docs/LIMITS.md` um Instrument entfernen, Mute/Solo, Part-Namen, Rahmen und die unechten Measure-Eigenschaften ergaenzt.
- **Tests:** Bridge-Tests erweitert, GUI-Test bestanden (Umbruch-Symbole sichtbar).

## 2026-12-09 - Tremolo, Arpeggio, Takte kopieren (0.10.0)

- **Neu:** `live_add_ornaments`, `live_copy_measures`; `docs/LIMITS.md` um Kopieren/Einfuegen und Glissando ergaenzt.
- **Befund:** `cmd("paste")` aus dem Plugin blockiert (Dialog) oder stuerzt ab; deshalb Kopie ueber Lesen und Neuschreiben.
- **Tests:** 2 neue Bridge-Tests, GUI-Test bestanden.

## 2026-12-09 - Stil, Seitenlayout, Notenformatierung, LIMITS.md (0.9.0)

- **Neu:** `live_get_style`, `live_set_style` (alles oder nichts), `live_format_notes`; `live_read` zeigt `format`; `docs/LIMITS.md` (4.6.5-Grenzen, Pruefplan 4.7.x).
- **Tests:** Bridge-Tests erweitert, GUI-Tests bestanden (Stil inkl. Fehlerfaelle, Formatierung visuell).

## 2026-12-09 - Stimmen und Vorzeichen (0.8.0)

- **Neu:** `live_respell_notes`; `live_read` zeigt `spelling`; Stimmen 2-4 schreibbar (Cursor-Helfer).
- **Behoben:** Schreiben in Stimme 2+ ging ins Leere (Cursor ohne Segment).
- **Nicht moeglich:** Vorschlagsnoten (4.6.5-API).
- **Tests:** Bridge-Tests erweitert, GUI-Test bestanden.

## 2026-12-09 - Triolen, Artikulationen, Fermate, Schluessel (0.7.0)

- **Neu:** `live_write_tuplet`, `live_add_articulations`, `live_set_clef`; `live_read` zeigt `articulations`; Skripte erhalten `SymId`, `Placement`, `Direction`, `NoteType`.
- **Behoben (vor Auslieferung):** Triolen-Tonhoehen wurden nicht in MIDI umgerechnet.
- **Tests:** Bridge-Tests erweitert, drei GUI-Tests bestanden, Schluessel visuell geprueft.

## 2026-12-09 - Wiederholungen, Instrumente, Lizenzpruefung (0.6.0)

- **Neu:** `live_set_repeats`, `live_add_instrument` (unbekannte ID wird zurueckgenommen); `docs/LICENSES.md` (Pruefpunkt L1), Marken-Hinweis in den READMEs, SPDX-Kopf im Plugin.
- **Nicht moeglich:** Voltas.
- **Tests:** Bridge-Tests erweitert, GUI-Test `tests/live_edit2_gui_check.py` bestanden.

## 2026-12-09 - Live-Bearbeitung: Takte, Markierungen, Bindebogen u.a. (0.6.0)

- **Neu:** `live_append_measures`, `live_insert_measures`, `live_delete_range`, `live_add_markings`, `live_set_metadata`, `live_set_time_signature`, `live_set_pitch`, `live_read_selection`, `live_redo`; `live_read` zeigt `markings` und `tie_forward`. Plugin nach Update: MuseScore neu starten.
- **Verworfen:** Tie/Slur-Tools (Plugin-API 4.6.5 wirkungslos bzw. Absturz); Haltebogen nur bei gleicher Tonhoehe, Bindebogen ueber mehrere Noten beliebiger Tonhoehe, spaeter erneut pruefen.
- **Befund:** zwei Plugin-Aufrufe (`Object.keys` auf Measure/Cursor, `insert-measure`) stuerzen MuseScore 4.6.5 ab; nicht verwendet.
- **Tests:** Bridge-Tests erweitert, GUI-Test `tests/live_edit_gui_check.py` bestanden.

## 2026-12-09 - live_read mit Liedtext und Akkordsymbolen (0.5.1)

- **Geaendert:** `live_read` ergaenzt Noten um `lyrics` und `chord_symbols` (nur wenn vorhanden; Ergebnisform sonst unveraendert). Plugin nach Update: MuseScore neu starten.
- **Tests:** Bridge-Test erweitert, GUI-Test (MuseScore 4.6.5) bestanden.

## 2026-12-09 - Live: Liedtext, Akkordsymbole, Tonart (0.5.0)

- **Neu:** `live_set_lyrics`, `live_set_chord_symbols`, `live_set_key_signature`; Skripte erhalten `newElement`.
- **Behoben (vor Auslieferung gefunden):** Akkordsymbol auf einem Beat ohne Note wurde an eine andere Stelle gesetzt (jetzt abgelehnt); Text vor `cursor.add()` liess MuseScore 4.6.5 abstuerzen (Reihenfolge geaendert).
- **Verworfen:** `live_save_copy` (`writeScore` in 4.6.5 nicht implementiert).
- **Tests:** 42 automatisierte Tests OK, MCP-Transporttest, GUI-Test mit Rueckkontrolle bestanden.

## 2026-12-09 - Phase 4: opt-in Skript-Toolset (0.4.0)

- **Neu:** Toolset-Mechanismus `MUSESCORE_MCP_TOOLSETS` (`core`, `script`, `all`), `get_capabilities.toolsets`; Tools `live_run_script` (JS im Plugin) und `run_musescore_cli` nur mit `script`. **Keine Sandbox.** Plugin um Operation `script` erweitert (nach Update MuseScore neu starten).
- **Tests:** 40 Tests OK, MCP-Transporttest success, GUI-Test (MuseScore 4.6.5) bestanden.

## 2026-12-09 - Phase 3: Live-Backend (0.3.0)

- **Neu (5 Tools):** `live_status`, `live_info`, `live_read`, `live_write_measure`, `live_undo`; Plugin `plugin/musescore_mcp_live.qml`; lokale HTTP-Bruecke `live.py` (nur 127.0.0.1).
- **Behoben:** `live_read` lieferte Noten des Folgetakts im aktuellen Takt (Segmentschleife ohne Taktende), im GUI-Test gefunden.
- **Tests:** 34 Tests OK, MCP-Transporttest success, manueller GUI-Test (MuseScore 4.6.5) bestanden. Offen: Mehrfach-Staves/-Stimmen, 4.7.x, Backoff-Test.

## 2026-12-09 - Spikes S2-S4 (Live-Plugin) bestanden

- Plugin-Verbindung per HTTP, Note schreiben mit einem Undo-Schritt und Dauerbetrieb mit Befehls-Polling auf MuseScore 4.6.5 belegt (`spikes/plugin/`, `docs/SPIKES.md`). Kein Autostart moeglich; WebSocket ungetestet. Kein Servercode geaendert.

## 2026-12-09 - Phase 2: Datei-Backend bearbeitend (0.2.0, nicht released)

- **Neu (4 Tools):** `transpose_score` (key/interval/diatonic), `extract_parts`, `batch_export` (auch Import), `create_score` (Partitur aus strukturierter Beschreibung, Taktlaengenpruefung).
- **Tests (MuseScore 4.6.5, Windows):** 29 Tests OK, MCP-Transporttest success. Offen: restliche Intervallnamen, GP/MIDI-Import, Linux/macOS.
- **Doku:** CONTRACTS, SPIKES (Transponier-Optionen), COVERAGE, README (EN/DE). Lokal committet, nicht gepusht.

## 2026-12-09 - Phase 1: Datei-Backend lesend und Export (0.1.0, nicht released)

- **Neu (5 Tools):** `get_capabilities`, `score_info`, `list_elements` (repariert das ungueltige JSON von `--score-elements`; Filter, Paging), `export_score` (atomar, no-clobber), `list_scores`.
- **Tests (MuseScore 4.6.5, Windows):** 9 Unit- und 7 Integrationstests OK; `tests/mcp_smoke.py` ueber stdio-Transport success. Offen: Linux/macOS, mp3/wav/flac/ogg einzeln.
- **Doku:** `docs/CONTRACTS.md`, COVERAGE-Umsetzungsstand, README (EN/DE). Lokal committet, nicht gepusht.

## 2026-12-09 - Spikes S1 und S5 (nur Doku/Skript)

- **Tests (MuseScore 4.6.5, Windows, Kopien in Temp):** `spikes/s1_cli.py` Exit 0; Ergebnisse und Befunde in `docs/SPIKES.md`. S2-S4 offen (braucht GUI-Aktivierung des Plugins). Kein Server-Code.

## 2026-12-09 - Lizenz MIT und Sprache Python (E7, nur Doku)

- **Doku:** `LICENSE` (MIT), README-Lizenzabschnitt und Badge (EN/DE), E7 in `docs/CONCEPT.md`, Pruefpunkt L1 in `docs/RESEARCH.md`, `AGENTS.md`. Kein Code. Nicht committet.

## 2026-12-09 - Entscheidungen E1-E6 bestaetigt, README zweisprachig (nur Doku)

- **Doku:** `README.md` (EN) und `README.de.md` (DE) mit Badges und Architekturentscheidungen; `docs/CONCEPT.md` und `AGENTS.md` auf bestaetigten Stand. Kein Code. Nicht committet.

## 2026-12-09 - Funktionsmatrix und Veroeffentlichungsentwurf (nur Doku)

- **Doku:** `docs/COVERAGE.md` (105 Zeilen, Abschaetzung), `docs/PUBLISHING.md`; `docs/RESEARCH.md` um gezaehlte Konkurrenz-Toolzahlen korrigiert. Kein Code, nicht committet.

## 2026-12-09 - Projektstart (nur Doku)

- **Doku:** Recherche (`docs/RESEARCH.md`), Konzeptentwurf (`docs/CONCEPT.md`), README, AGENTS.md, memory.md. Kein Code, keine Tests ausser drei CLI-Proben auf MuseScore 4.6.5 (siehe memory.md). Nicht committet.
