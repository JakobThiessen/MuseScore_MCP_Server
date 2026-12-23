# Vertraege Phasen 1-4 (Datei-Backend, Live-Backend, Skript-Toolset)

Stand: 2026-12-09, Paket `musescore-mcp-server` 0.13.0, getestet mit MuseScore 4.6.5 (Windows). Tools und Schemas sind englisch (E4).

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
| `list_templates` | Vorlagen der MuseScore-Installation, `Documents\MuseScore4\Templates` und `MUSESCORE_MCP_TEMPLATES` | Dateisuche |
| `add_spanners` | Datei-Tool: schreibt in eine Kopie (`output`, .mscz/.mscx, Quelle unveraendert) Glissandi (`glissandi`: Start/Ende mit Takt+Beat, `style` straight/wavy, `text`), Voltas (Staff 1; `endings`, `closed`, `repeat_end`) und Hairpins (`kind`, Start `measure`/`beat`, Ende `to_measure`/`to_beat`, `staff`, `voice`, `placement`); Positionen auf Notenanfaengen, keine Triolen in der Stimme; Ergebnis wird von MuseScore neu geoeffnet und gezaehlt |
| `set_barlines` | Datei-Tool: Taktstrich am Ende von Takten (alle Staves): normal, double, dashed, dotted, final, heavy, reverse_final, short, tick |
| `add_ghost_notes` | Datei-Tool: Klammern um Noten (Takt/Beat/Note/Staff/Voice); nur MuseScore-4.7-Dateiformat |
| `delete_measures` | Datei-Tool: Takte loeschen (nicht Takt 1; abgelehnt bei Clef/Taktart/Tonart-Wechsel im Bereich oder kreuzenden Spannern) |
| `install_live_plugin` | Plugin-Datei pruefen (Standard, schreibt nichts) bzw. mit `install=true` nach `Documents\MuseScore4\Plugins\musescore_mcp_live\` kopieren/aktualisieren; Plugin ist im Wheel enthalten |
| `create_score_from_template` | Neue leere Partitur aus einer Vorlage (Name oder Pfad; Vorlage unveraendert) | `-o` |
| `create_drum_chart` | Schlagzeug-Groove aus Step-Muster (16tel-Raster, Instrumentnamen, Takte/Tempo/Titel) | erzeugt MusicXML, dann `-o` |
| `create_score` | Neue Partitur aus strukturierter Beschreibung (Titel, Komponist, Tonart, Taktart, Tempo, `changes` fuer Tempo-/Taktart-/Tonartwechsel, Parts mit Takten aus Noten/Akkorden/Pausen/Liedtext/Akkordsymbolen); jede Taktlaenge wird gegen die Taktart geprueft | erzeugt MusicXML, dann `-o` |

## Fehler

Fehler kommen als MCP-Tool-Fehler (`isError`) mit Text `code: Nachricht {Details}`:
`invalid_arguments` (bei `create_score` mit Position, z. B. `parts[0].measures[2][1]`), `measure_length_mismatch`, `file_not_found`, `unsupported_format`, `file_exists`, `musescore_not_found`, `musescore_failed` (Exit-Code und stderr-Ende), `elements_parse_failed`, `timeout`.
Schemaverletzungen (z. B. `limit=0`) lehnt das MCP-SDK vor dem Aufruf ab.

## Schreibregeln (Export)

Ausgabe in einem Temp-Ordner erzeugen, dann verschieben; bestehende Ziele nur mit `overwrite=true`; Quelle und Ausgabe muessen verschieden sein; bei Fehler bleiben keine Teildateien zurueck (getestet).
Nach `timeout` kann der Export fertig sein: nicht blind wiederholen. Mehrseitiges PNG/SVG: `<name>-<seite>.<ext>`.

## Umgebung

`MUSESCORE_EXE` (Pfad zur Programmdatei), `MUSESCORE_MCP_TIMEOUT_SECONDS` (Standard 120). Ohne Konfiguration sucht der Server `Program Files\MuseScore 4`, macOS-App und `PATH`.

## Live-Backend (Phase 3): Tools

Das Plugin `plugin/musescore_mcp_live.qml` laeuft in der MuseScore-GUI und fragt den Server alle 0,5 s (`POST /poll`, 127.0.0.1:8765, Port per `MUSESCORE_MCP_LIVE_PORT`) nach einem Befehl; das Ergebnis geht per `POST /result` zurueck. Die Bruecke bindet nur an 127.0.0.1, fuehrt Befehle **einzeln** nacheinander aus und meldet `timeout`, wenn MuseScore binnen 15 s nicht antwortet (der Befehl kann dann trotzdem laufen: erst mit `live_read` pruefen, nicht blind wiederholen).

| Tool | Zweck |
|---|---|
| `live_status` | startet die Bruecke, meldet `connected`, Port, letzte Abfrage, Plugin-Info |
| `live_info` (liefert zusaetzlich `parts` mit Nummer, Name, Instrument, show, volume, pan) | Name, Takt- und Staff-Anzahl der geoeffneten Partitur |
| `live_read` | Akkorde/Pausen einer Staff/Stimme: Takt, Beat (Viertel ab Taktanfang), MIDI-Tonhoehen + Namen, Laenge in Vierteln; bei Noten zusaetzlich `lyrics` (Strophe + Text) und `chord_symbols`, falls vorhanden |
| `live_write_measure` | Takt-Inhalt (Noten, Akkorde, Pausen) einer Staff/Stimme ersetzen; wird sofort in der GUI sichtbar; zu lange Eingaben werden abgelehnt; **ein** Undo-Schritt |
| `live_set_lyrics` | Silben auf die Noten eines Takts (ab Taktanfang, `''` ueberspringt eine Note, Strophe 1-8); fuegt hinzu, ersetzt vorhandene Silben anderer Strophen nicht; **ein** Undo-Schritt |
| `live_set_chord_symbols` | Akkordsymbole (Text wie `Am`, `G7`, `Bb/D`) an Beats eines Takts; jeder Beat muss exakt auf einer Note/Pause beginnen, sonst wird **alles** abgelehnt (nichts geaendert); vorhandene Symbole bleiben (Symbole werden gestapelt); ein Undo-Schritt |
| `live_set_key_signature` | Tonart (`fifths` -7..7) ab einem Takt einfuegen; Noten werden nicht transponiert; ein Undo-Schritt |
| `live_append_measures` | leere Takte am Ende anhaengen |
| `live_write_tuplet` | Triole/Quintole/... ab einem Beat (`actual`:`normal`, Grundwert `base`, genau `actual` Noten/Akkorde/Pausen); ersetzt den Inhalt dort; ein Undo-Schritt |
| `live_add_articulations` | Staccato, Akzent, Tenuto, Marcato, Staccatissimo, Fermate an Noten (Fermate auch auf Pausen); `live_read` zeigt die Anzahl als `articulations`; ganzer Aufruf wird abgelehnt, wenn ein Beat keine Note hat |
| `live_set_clef` | Schluesselwechsel ab einem Takt (treble, bass, alto, tenor, soprano, mezzo_soprano; mezzo_soprano nicht visuell geprueft) |
| `live_respell_notes` | Schreibweise (Vorzeichen) aendern ohne den Klang zu aendern, z. B. C# -> Db (`spellings` ohne Oktave: Db, F##, Bbb, Fx); passt der Name nicht zur Tonhoehe, wird alles abgelehnt; `live_read` zeigt `spelling` |
| `live_get_style` | Stilwerte lesen (Schluessel wie `pageWidth`, `staffDistance`; Seitenmasse in Zoll, Abstaende in Spatien); unbekannter Schluessel = Fehler |
| `live_set_style` | Stilwerte setzen (alles oder nichts: unbekannte Schluessel oder abgelehnte Werte aendern nichts), liefert vorher/nachher; ein Undo-Schritt |
| `live_format_notes` | Farbe (`#rrggbb`), Sichtbarkeit, Notenkopf (normal, cross, plus, xcircle, withx, triangle_up/down, diamond), Hals (auto/up/down), Balkung (auto/begin/middle/end/none; Balkung nicht visuell geprueft); `live_read` zeigt `format` nur bei Abweichungen |
| `live_add_connection` | Haltebogen (`tie`, Folgeakkord muss dieselben Tonhoehen haben, sonst abgelehnt), Bindebogen (`slur`, von Note/Beat bis `end_measure`/`end_beat`), Vorschlagsnote (`acciaccatura`/`appoggiatura`, gleiche Tonhoehe); ab MuseScore 4.7.8; Tie und Vorschlagsnote werden zurueckgelesen, Slur nicht lesbar; Hauptfenster muss Fokus haben (siehe LIMITS.md). Seit 2026-12-15 werden schon gebundene Noten nicht erneut umgeschaltet (`cmd("tie")` schaltet um und haette den Bogen entfernt); live **ungeprueft** |
| `live_insert_frame` | vbox/hbox/textframe vor einem Takt einfuegen (4.7.8); Inhalt nicht editierbar |
| `live_add_ornaments` | Einzel-Tremolo (1-4 Balken: eighth/16th/32nd/64th, buzz) und Arpeggio (arpeggio, _up, _down; mind. 2 Noten) an Noten; ganzer Aufruf wird abgelehnt, wenn ein Beat nicht passt; Strichanzahl visuell zugeordnet (1 Balken = eighth, ..., 4 = 64th, buzz = Z-Roll) |
| `live_copy_measures` | Takte kopieren durch Lesen und Neuschreiben (Noten, Akkorde, Pausen, Triolen aus gleichen Noten, Artikulationen und Fermaten, dazu mit `with_text` Akkordsymbole, Liedtext, Dynamik, Tempo mit bpm, Staff-/Systemtext und Probenziffern, vorhandene Marken im Ziel werden vorher entfernt; keine Formatierung, Binde-/Haltebogen, Vorschlagsnoten; Ziel muss existieren, Bereiche duerfen nicht ueberlappen). Triolen, Artikulationen und Tempo seit 2026-12-15: Python-Seite per Unit-Test, Plugin-Lesen live **ungeprueft** |
| `live_set_layout` | Zeilen-/Seitenumbruch nach einem Takt (`line`/`page`/`section`/`none` entfernt bestehende) und/oder Breitenfaktor `stretch` (0,1..4); liefert den Ist-Zustand |
| `live_set_part` | Part ein-/ausblenden (`show`), Lautstaerke und Pan aller seiner Kanaele (0..127); stumm nur ueber `volume=0`; startet keine Wiedergabe |
| `live_add_fingering` | Fingersatz-Text (1-8 Zeichen) an Noten, bei Akkorden waehlbar welche Note; `live_read` zeigt `fingering`; ganzer Aufruf wird abgelehnt, wenn ein Beat keine Note hat |
| `live_set_measure` | Taktnummerierung: `number_offset` und `exclude_from_count` (Auftakt) |
| `live_mark_sections` | Probenziffern mit Namen auf Takt 1 der Sektionen, optional Sektionsumbruch |
| `live_clear_voice` | Stimme 2-4 in einem Taktbereich leeren (Noten, dann Pausen) |
| `live_transform_measures` | Krebs, Umkehrung (um Achse/ersten Ton), Augmentation (x2), Diminution (/2) per Lesen und Neuschreiben; keine Triolen, keine taktueberschreitenden Ereignisse |
| `live_rearrange_voices` | Stimmen zusammenfuehren (gleicher Rhythmus) oder Akkorde in zwei Stimmen trennen |
| `live_set_staff` | Staff klein (Cue/Ossia), Linienfarbe und `visible` (ein-/ausblenden); Mehrtaktpausen/leere Systeme ausblenden/Taktnummern sind Stil (`live_set_style`: `createMultiMeasureRests`, `hideEmptyStaves`, `showMeasureNumber`, `measureNumberInterval`; Schluessel per GUI geprueft) |
| `live_add_navigation` | Segno, Coda, 'To Coda', Fine, Codetta und Sprungtexte D.C./D.S. (`dc`, `dc_al_fine`, `dc_al_coda`, `ds`, `ds_al_fine`, `ds_al_coda`) am Taktanfang; Marker = `Element.MARKER` (`markerType` 0 segno, 1 varsegno, 2 coda, 3 varcoda, 4 codetta, 5 fine, 6 to_coda), Sprung = `Element.JUMP` mit `text/jumpTo/playUntil/continueAt`; Darstellung in 4.7.8 geprueft |
| `live_remove_annotations` | Entfernt Akkordsymbole, Dynamik, Tempo-/Staff-/Systemtext, Probenziffern (je Takt/Staff, optional Beat) per Auswahl + `cmd('delete')` (ein Undo-Schritt je Marke) und Marker/Sprung per `measure.remove(element)`; liefert die entfernten Marken |
| `live_move_annotation` | Verschiebt eine Marke (loescht und legt mit gleichem Text neu an; Tempo behaelt den Wert); Ziel wird vorher geprueft, mehrdeutige Quelle wird abgelehnt |
| `score_structure` (Datei) | Struktur je Takt aus dem MusicXML-Export: Takt-/Tonartwechsel, Tempo, Wiederholungen (Anzahl), Volta-Klammern, Segno/Coda (MuseScore schreibt sie als SMuFL-Zeichen im Text), Probenziffern, Textmarken, Taktstrichstile; `live_read` liefert live `structure` (Wiederholungen, Marker, Spruenge) |
| `find_repeated_measures` (Datei) | Gleiche Takte und Bloecke, die direkt hintereinander wiederholt werden (nur Vorschlaege); vergleicht Tonhoehen/Dauern/Stimmen, ignoriert Liedtext/Akkordsymbole/Text; reine Pausentakte uebersprungen |
| `live_set_repeats` | Wiederholungszeichen an einem Takt (Start, Ende, Anzahl 2..99); Voltas nicht moeglich (Plugin-API 4.6.5 legt Spanner nicht zuverlaessig an) |
| `live_add_instrument` | Instrument (Stimme mit Staves) am Ende hinzufuegen, ID wie `violin`; unbekannte ID wird abgelehnt und zurueckgenommen |
| `live_delete_range` | Noten eines Taktbereichs loeschen (werden zu Pausen, Takte bleiben) |
| `live_delete_measures` | Takte (alle Staves) aus der offenen Partitur entfernen; `cmd('time-delete')`, wirkt nur bei aktivem MuseScore-Fenster, sonst Fehler (Taktzahl wird geprueft); mind. 1 Takt bleibt |
| `live_add_spanners` | Hairpins (crescendo/diminuendo, beat-genau) und Voltas (ganze Takte, Staff 1) per `newElement` + `spannerTick/spannerTicks` + `cursor.add` |
| `live_set_barlines` | Taktstrich am Taktende (alle Staves): normal, double, dashed, final, dotted, reverse_final, heavy, double_heavy (`barlineType`) |
| `live_set_ghost_notes` | Noten in Klammern (`note.ghost`), Note muss am Beat beginnen |
| `live_color_range` | Noten/Pausen/Taktstriche/Annotationen faerben (Farbe weglassen = schwarz) |
| `live_set_measures_per_system` | feste Taktzahl je System (`addRemoveSystemLocks`) |
| `live_select_measures` | Taktbereich markieren/Auswahl loeschen |
| `live_collapse_repeat` | gleiche Folgetakte durch Wiederholungszeichen ersetzen (prueft Gleichheit) |
| `set_metadata` / `set_tempo` / `keep_parts` | Datei-Tools: Metadaten+Titelrahmen, Tempo, nur gewaehlte Parts behalten |
| `live_beam_over_rests` | Balken ueber Pausen innerhalb eines Schlags (`beamMode` middle) |
| `live_apply_notation_rules` | Notationsregeln auf Takte: Balkengruppen nach Taktart (4/4 = 2+2+2+2, 6/8 = 3+3 ...), Haelse bei zwei Stimmen im System oben/unten; `reset`, `beams`, `stems`. `live_write_measure` wendet sie standardmaessig an (`notation_rules`) |
| `list_instruments` / `analyze_harmony` | Datei-Tools: Instrumenten-IDs der Installation (`instruments.xml`), Akkordnamen aus den Tonhoehen (Schablonenvergleich) |
| `export_instruments` | einzelne Instrumente als eigenes Notenblatt (pdf/png/svg/musicxml/mid/mscz): Kopie mit nur diesen Parts, dann Export; Titel, Tempo, Probenziffern, Wiederholungen bleiben |
| `add_text_frame` | Datei-Tool: Textrahmen (Schlussnotiz, Notizseite, Liste der Abschnitte aus den Probenziffern) am Anfang/Ende/vor einem Takt |
| `number_bars_as_played` | Datei-Tool: Taktnummern in Spielreihenfolge (nach Wiederholungen springt die Nummer; Voltas/D.C. nicht verfolgt) |
| `add_measure_repeats` | Datei-Tool: Taktwiederholungszeichen (1, 2 oder 4 Takte) statt gleicher Takte; prueft Gleichheit mit den Takten davor; `auto=true` findet die Gruppen selbst |
| `live_remove_articulations` | Artikulationen/Fermaten im Taktbereich entfernen |
| `live_add_label` | Beschriftungsfeld (Text mit farbigem Rahmen) an einem Schlag |
| `list_backups` / `restore_backup` | Datei-Tools: MusicXML-Sicherungen von `live_remove_instrument(backup=true)` auflisten und als neue Partitur-Datei schreiben |
| `transpose_for_instrument` | Datei-Tool: ganze Partitur zwischen klingend und notiert transponieren (Klarinette B, Horn F, Altsaxofon ...) |
| `create_score_from_abc` | Datei-Tool: ABC-Notation (Teilmenge ABC 2.1: Kopf, Noten, Akkorde, Triolen, Vorschlaege, Wiederholungen/Voltas, Stimmen, Akkordsymbole, Liedtext `w:`) ueber eigenes MusicXML in eine Partitur; Bericht mit Warnungen |
| `check_instrument_ranges` | Datei-Tool: Noten ausserhalb des Umfangs (MuseScore `instruments.xml`, Laie/Profi) melden, optional Kopie mit gefaerbten Noten (rot ausserhalb Profi, orange ausserhalb Laie) |
| `proofread_score` | Datei-Tool: Lektorats-Bericht (Metadaten, Taktlaengen, Umfang, Dynamik am Anfang, Artikulation in parallelen Stimmen, Stimmfuehrung Parallelen, grosse Spruenge, Schreibweise, leere Parts, Melisma ohne Bindebogen, Synkope ueber die Taktmitte in 4/4 und 2/2) |
| `create_songbook` | Datei-Tool: mehrere Partituren zu einem PDF mit Inhaltsverzeichnis (Links), durchgehenden Seitenzahlen und Lesezeichen (pypdf) |
| `create_lead_sheet` | Datei-Tool: Melodie-Part (oberster Ton, Stimme 1) mit Akkordsymbolen aus der Partitur oder erkannt aus den uebrigen Parts; Akkordwechsel in langen Noten mit Offset |
| `live_apply_harmony` | erkannte Akkorde (alle Staves ausser Schlagzeug, Raster `step`) als Akkordsymbole schreiben; nur an Beats mit Note/Pause im Ziel-Staff, vorhandene Symbole bleiben (`skipped`) |
| `convert_chord_symbols` | Datei-Tool: Akkordsymbole transponieren, Kapo, Nashville-Zahlen oder roemische Stufen (Tonart je Takt aus der Vorzeichnung oder `key`); Noten bleiben |
| `simplify_score` | Datei-Tool: vereinfachte Fassung (Rhythmusraster, Verzierungen/Vorschlaege weg, oberster Akkordton, Oktaven in den Laien-Umfang, optional Artikulationen weg) |
| `add_lyrics` | Datei-Tool: Liedtext-Text auf die Noten eines Staffs/einer Stimme legen (`-` `_` `*` `~` wie ABC `w:`), automatische Silbentrennung Deutsch/Englisch (eigene Regeln, ungefaehr; `pyphen` optional, **ungeprueft**) |
| `create_exercise_sheet` | Datei-Tool: Uebungsblatt mit Loesungsblatt (Notennamen, Intervalle, Dreiklaenge, Tonarten, Dreiklangsumkehrungen, Tonleitern (Dur, natuerlich/harmonisch/melodisch Moll, eine Oktave auf- oder abwaerts), Kirchentonarten, Rhythmus (ein 4/4-Takt, Antwort ist die Zaehlung `1 + 2 (3) 4`), Triolen (`1 trip let`), Transposition (Motiv + Intervallanweisung); bestimmen oder notieren; leicht/mittel/schwer; `seed` reproduzierbar) |
| `export_lyrics` | Datei-Tool (lesend): Liedtext je Staff und Strophe als Text (Silben je Wort verbunden), Zeilenumbruch je Takt/Satzzeichen, optional als .txt |
| `list_chords` | Datei-Tool (lesend): vorhandene Akkordsymbole mit Haeufigkeit und Takt-Tabelle |
| `analyze_difficulty` | Datei-Tool (lesend): Schwierigkeitsschaetzung je Stimme und gesamt (Stufe 1-5, Heuristik: Umfang, schnelle Noten, Triolen, Spruenge, Chromatik, Dichte, Tempo) |
| `compare_scores` | Datei-Tool (lesend): zwei Fassungen vergleichen (Noten, Text, Akkorde, Dynamik, Tempo, Artikulation, Vorzeichen, Struktur, Metadaten) je Staff und Takt |
| `export_click_track` | Datei-Tool: Klickspur als WAV (Taktart, Tempo-Marken, Wiederholungen, Einzaehler, optional Unterteilung); braucht kein MuseScore |
| `create_piano_reduction` | Datei-Tool: mehrere Stimmen (z. B. Chor) auf zwei Klaviersysteme verteilen (Trennung per Tonhoehe, Sechzehntel-Raster, Bindebogen bei gehaltenen Noten); Text/Dynamik gehen verloren |
| `analyze_functions` | Datei-Tool (lesend): Tonart (Profil nach Krumhansl-Schmuckler, Bonus fuer die Vorzeichen, oder vorgegeben), Akkorde als Stufen mit Umkehrungsziffern und Funktion T/S/D je Raster, Verlauf und Kadenzen (authentisch, plagal, Trugschluss, Halbschluss); Heuristik, eine Tonart je Bereich, keine Modulation |
| `check_voice_leading` | Datei-Tool (lesend): Stimmfuehrung zwischen allen Linien (je Staff und Stimme): Quint-/Oktavparallelen (error), verdeckte Quinten/Oktaven in den Aussenstimmen, Stimmkreuzung nach Partiturreihenfolge, Abstand ueber eine Oktave, Spruenge ueber eine Oktave; Lehrbuchregeln zur Orientierung, hoechste Note bei Akkorden, klingende Tonhoehen |
| `export_notation` | Datei-Tool (lesend): Partitur als ABC- oder LilyPond-Text (Noten, Akkorde, Pausen, Bindebogen, Triolen, Tonart-/Taktwechsel, Tempo, Akkordsymbole, Liedtext, Dynamik, Staccato/Akzent, Wiederholungen); ABC im Rundlauf mit dem eigenen Import geprueft, **LilyPond nicht kompiliert (ungeprueft)** |
| MCP-Prompts | `prepare_rehearsal`, `review_score`, `simplify_and_reduce`, `lead_sheet_workflow`, `compose_from_idea`, `edit_live`: Arbeitsablaeufe als Text, der nur vorhandene Tools nennt (Test prueft die Namen) |
| `live_remove_instrument` | Part entfernen (`removeParts`); letzter Part bleibt |
| `live_rename_instrument` | Lang-/Kurzname (`setInstrumentName`/`setInstrumentAbbreviature`) |
| `live_move_instrument` | Reihenfolge (`moveParts`) |
| `live_add_markings` | Tempo (bpm), Dynamik, Staff-/Systemtext, Probenziffer an Beats eines Takts; Beats ohne Note/Pause lehnen den ganzen Aufruf ab |
| `live_set_metadata` | Meta-Tags (title, composer, lyricist, copyright, ...) setzen und zurueckgeben |
| `live_set_time_signature` | Taktart ab einem Takt einfuegen |
| `live_insert_measures` | leere Takte VOR einem Takt einfuegen (Nummer hinter dem letzten Takt haengt an); direkt vor dem letzten Takt nicht moeglich, dort `live_append_measures` |
| `live_set_pitch` | Tonhoehen einer vorhandenen Note/eines Akkords aendern (Dauer bleibt) |
| `live_read_selection` | Auswahl des Benutzers (Bereich oder Elemente), nur lesend |
| `live_redo` | Wiederherstellen (Gegenstueck zu `live_undo`) |
| `live_undo` | letzte Aenderung in MuseScore rueckgaengig (auch manuelle) |

Fehler: `plugin_not_connected` (mit Anleitung), `live_command_failed` (Meldung von MuseScore), `live_port_unavailable`, `timeout`, `invalid_arguments`. `get_capabilities` meldet `backends.live` nur, solange das Plugin verbunden ist. Nicht automatisch gespeichert.

Einrichtung: Plugin-Datei nach `Documents\MuseScore4\Plugins\musescore_mcp_live\` kopieren, in MuseScore auf der Seite Plug-ins aktivieren, pro Sitzung einmal im Menue Plug-ins > Kompositions-/Arrangierwerkzeuge starten (kein Autostart moeglich). Bei erreichbarem Server fragt das Plugin alle 0,5 s, bei fehlendem alle 5 s (blockierende Abfragen machen die Oberflaeche sonst traege).

## Toolsets und Skript-Toolset (Phase 4, opt-in)

`MUSESCORE_MCP_TOOLSETS` (kommagetrennt): `core` = alle 42 strukturierten Tools (immer an), `script` = freier Code, `all` = beides. Standard: `core`. Unbekannte Namen verhindern den Start (`invalid_toolset`). `get_capabilities` meldet `toolsets`. Ohne `script` werden die beiden Tools **nicht registriert** (nicht in `tools/list`), und die Funktionen dahinter verweigern mit `toolset_disabled`.

| Tool (nur mit `script`) | Zweck |
|---|---|
| `live_run_script` | JavaScript-Funktionsrumpf im Plugin in MuseScore ausfuehren (`curScore`, `cmd()`, `Element`, `mscoreVersion`); Rueckgabewert als JSON (max. 100.000 Zeichen); Aenderungen muessen das Skript selbst mit `curScore.startCmd()`/`endCmd()` klammern, dann ist ein Undo-Schritt moeglich; Skriptfehler kommen als `live_command_failed` mit der JS-Meldung |
| `run_musescore_cli` | MuseScore-Kommandozeile mit beliebigen Argumenten (ohne Shell, max. 64) ausfuehren; liefert Exit-Code und die letzten 4000 Zeichen stdout/stderr |

**Keine Sandbox.** Beide Tools fuehren freien Code bzw. beliebige Argumente aus: Das Skript hat vollen Zugriff auf die Partitur im Plugin-API, die CLI kann jede Datei lesen und schreiben, die Ihr Benutzerkonto lesen/schreiben darf. Nur aktivieren, wenn dem KI-Client vertraut wird. Die Abnahme-Workflows (Phasen 1-3) kommen ohne diese Tools aus. Das Plugin selbst fuehrt Skripte nur auf Befehl des Servers aus; die lokale Bruecke (127.0.0.1) hat keine Authentifizierung: andere Programme desselben Benutzers koennten sich als Plugin ausgeben oder dem Server falsche Antworten schicken.

**Befund Plugin-API 4.6.5:** Setzt man den Text eines Akkordsymbols (`HARMONY`) **vor** `cursor.add()`, stuerzt MuseScore ab; das Plugin fuegt daher zuerst hinzu und setzt danach den Text. Skripte (`live_run_script`) muessen dieselbe Reihenfolge beachten (`newElement` steht in Skripten zur Verfuegung).

## Intervalltabelle (`transpose_score`, Modus `interval`)

MuseScore erwartet einen Index der eigenen Intervallliste; der Server uebersetzt die Namen (`P1, A1, d2, m2, M2, A2, d3, m3, M3, A3, d4, P4, A4, d5, P5, A5, d6, m6, M6, A6, d7, m7, M7, A7, d8, P8` = 0..25).
Per Test gegen echte Transpositionen belegt: M2, m3, M3, P5 (auf und ab) und P8; die uebrigen Namen folgen der Reihenfolge, sind **einzeln nicht getestet**.

## Bekannte Grenzen

- **Live-Backend:** nur eine Partitur (die aktive), Noten/Akkorde/Pausen, Liedtext, Akkordsymbole und Tonart (keine Bindebögen/Dynamik, kein Loeschen/Ersetzen von Texten, keine Haltebogen, Bindebogen und Voltas (siehe Befund unten), kein Speichern: `writeScore` ist in MuseScore 4.6.5 laut Log "Not implemented", dafuer `live_read` oder die Datei speichern und mit dem Datei-Backend lesen), nur MuseScore 4.6.5 getestet; das Plugin laeuft bis zum Beenden von MuseScore weiter, auch nach "Deaktivieren"; Aenderungen werden nicht gespeichert; `live_write_measure` ersetzt den Takt-Inhalt dieser Stimme.
- Bearbeiten betrifft nur ganze Dateien (Transponieren, Parts, Erzeugen); einzelne Noten in einer vorhandenen Partitur zu aendern ist nicht moeglich (Live-Backend, S2-S4 offen).
- **Akkorde:** `--score-elements` meldet die Noten eines mehrstimmigen Akkords nur als ein `Chord`-Element ohne Tonhoehen (`name` null); die einzelnen Noten erscheinen nicht als `Note`. (Befund MuseScore 4.6.5, im Test belegt.)
- `create_score`: eine Stimme pro Part und ein System von Noten (keine Bindebogen, Vorschlagsnoten, Mehrstimmigkeit, Dynamik); Akkordsymbole nur mit den Endungen m, 7, maj7, m7, dim, aug, sus4, sus2.
- `list_elements`: Enthaelt ein Elementtext ein doppeltes Anfuehrungszeichen, schlaegt das Parsen fehl (`elements_parse_failed`), weil MuseScore ungueltiges JSON liefert.
- Nur unter Windows mit 4.6.5 getestet; Linux/macOS-Suche der Programmdatei ungeprueft.

**Befund Plugin-API 4.6.5 (2026-12-09):** `Object.keys()` auf Measure/Cursor-Objekten stuerzt MuseScore ab; `cmd("insert-measure")` ueber eine Bereichsauswahl stuerzte ebenfalls ab (nicht weiter verfolgt). `fraction(n, d)` ist im Plugin verfuegbar (Taktart).

**Befund Haltebogen/Bindebogen (4.6.5):** `cmd("tie")`, `cmd("add-slur")`/`cmd("slur")` nach Auswahl (Noten oder Bereich) bleiben wirkungslos (visuell geprueft, kein Fehler), `Cursor.addSlur` existiert nicht, und `cursor.add(newElement(Element.SLUR))` stuerzt MuseScore ab. Deshalb gibt es **keine** Tools dafuer; Boegen lassen sich im Datei-Backend ueber `create_score` bzw. MusicXML nicht setzen und muessen von Hand eingefuegt werden. Merkregel fuer spaeteren Ausbau: Haltebogen nur bei gleicher Tonhoehe, Bindebogen (Legato) verbindet mehrere Noten beliebiger Tonhoehe. **`cmd()`-Befehle** (z. B. `insert-measure`) wirken nur ausserhalb von `startCmd/endCmd`, auf einem nicht letzten Takt, mit Bereichsauswahl; innerhalb von `startCmd` stuerzte `insert-measure` ab.

**Befund (2026-12-09):** `Element.ARTICULATION`/`FERMATA` funktionieren, wenn das Element zuerst per `cursor.add()` hinzugefuegt und danach `.symbol = SymId...` gesetzt wird; `cursor.addTuplet(fraction(actual, normal), fraction(...))` funktioniert. Wirkungslos blieben `cmd("add-staccato")`, `cmd("tie")`, `cmd("add-slur")`. Skripte (`live_run_script`) bekommen zusaetzlich `fraction`, `SymId`, `Placement`, `Direction`, `NoteType`.

**Stimmen (2026-12-09):** `live_write_measure`/`live_set_lyrics`/Markierungen mit `voice` 2-4 funktionieren, seit der Cursor zuerst in Stimme 1 positioniert und danach umgestellt wird (direkt in Stimme 2 gesetzt liefert `cursor.segment == null`, Schreiben geht ins Leere). Stimme 2 wird mit eigenen Dauern geschrieben, die Summe muss die Taktlaenge ergeben. **Vorschlagsnoten:** nicht moeglich in 4.6.5 (`noteType` eines neuen Chord ist schreibgeschuetzt, `cmd("acciaccatura")` wirkungslos), kein Tool.

**Grenzen von 4.6.5 und Pruefplan fuer 4.7.x:** siehe [LIMITS.md](LIMITS.md).

**MuseScore 4.7.8 (2026-12-09, Umstieg von 4.6.5):** `--score-elements` nimmt keine Optionen mehr und liefert gueltiges JSON mit flacher `elements`-Liste je Part (Lyrics mit `text` statt `name`, Notennamen mit `#`/`b`); der Server versucht zuerst das neue Format, faellt auf das alte zurueck, filtert Typen selbst und gibt Notennamen weiter mit Unicode-Vorzeichen aus. `Element.MARKER`/`JUMP`, Auswahl + `delete` fuer Annotationen funktionieren; `time-delete` (Takte loeschen) und `add-hairpin`/`HAIRPIN` bleiben wirkungslos (LIMITS.md). Die uebrigen Befunde dieser Datei stammen aus 4.6.5 und sind in 4.7.8 nur dort neu geprueft, wo sie erwaehnt sind.
