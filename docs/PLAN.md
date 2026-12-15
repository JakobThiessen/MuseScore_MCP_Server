# Plan: neue Funktionen (Stand 2026-12-15)

Abarbeitung der Ideenliste vom 2026-12-15. Status: **offen**, **erledigt** (mit Pruefung) oder **nicht hier machbar** (mit Grund).
Testen waehrenddessen nur unter Windows (MuseScore 4.7.8); CI erst am Ende mit einem gemeinsamen Commit (Benutzerwunsch).

## Mit hohem Nutzen, gut machbar (ueber Dateien und die Kommandozeile)

| Nr. | Funktion | Tool | Status |
|---|---|---|---|
| 1 | Uebe-Mixe fuer Choere und Ensembles: je Stimme lauter, ohne, allein | `export_rehearsal_tracks` | erledigt (2026-12-15, Commit 99f0302) |
| 2 | Import aus ABC-Notation (ABC -> MusicXML -> MSCZ) | `create_score_from_abc` | erledigt (2026-12-15, `tests/test_abc.py`) |
| 3 | Tonumfang je Instrument pruefen (spielbar/Profi) | `check_instrument_ranges` | erledigt (2026-12-15, `tests/test_ranges.py`) |
| 4 | Lektorats-Bericht (Validierung, Stimmfuehrung, Tonumfang, Dynamik am Anfang, Artikulation in parallelen Stimmen) | `proofread_score` | erledigt (2026-12-15, `tests/test_proofread.py`) |
| 5 | Songbook/Setliste: mehrere Partituren zu einem PDF mit Inhaltsverzeichnis und Seitenzahlen | `create_songbook` | erledigt (2026-12-15, `tests/test_songbook.py`) |

## Arrangieren und Umformen

| Nr. | Funktion | Tool | Status |
|---|---|---|---|
| 6 | Lead-Sheet aus voller Partitur (Melodie + erkannte Akkorde) | `create_lead_sheet` | erledigt (2026-12-15, `tests/test_leadsheet.py`) |
| 7 | Erkannte Harmonien als Akkordsymbole eintragen (live) | `live_apply_harmony` | erledigt, live **ungeprueft** (FakePlugin-Test) |
| 8 | Akkordsymbole umrechnen: Kapo, Nashville, roemische Stufen | `convert_chord_symbols` | erledigt (2026-12-15, `tests/test_chords.py`) |
| 9 | Vereinfachte Fassung (ohne Verzierungen, einfacherer Rhythmus, kleinerer Umfang) | `simplify_score` | erledigt (2026-12-15, `tests/test_simplify.py`) |
| 10 | Automatische Silbentrennung im Liedtext (DE/EN) | `add_lyrics` (statt `hyphenate_lyrics`: Text mit Trennung direkt auf die Noten) | erledigt (2026-12-15, `tests/test_lyrics.py`; `pyphen` optional, **ungeprueft**) |

## Fuer den Unterricht

| Nr. | Funktion | Tool | Status |
|---|---|---|---|
| 11 | Uebungsblaetter (Tonleitern, Intervalle, Rhythmus, Akkorde) mit Loesungsblatt | `create_exercise_sheet` | erledigt (2026-12-15, `tests/test_exercises.py`; Notennamen, Intervalle, Dreiklaenge, Tonarten, Tonleitern, Rhythmus) |

## Luecken aus memory.md und LIMITS.md

| Punkt | Status |
|---|---|
| Bugfix `live_add_connection(tie)` in einer Live-Sitzung | teilweise: `cmd("tie")` schaltet um, schon gebundene Noten werden jetzt ausgelassen, Fehlermeldung nennt Ursachen; Ursache des Einzelfalls und Live-Test **ungeprueft** (braucht Live-Sitzung) |
| `live_copy_measures`: Artikulationen, Triolen, Tempoangaben | erledigt im Code (Plugin liest Artikulationsnamen, Triolen, Tempo-bpm); FakePlugin-Test, live **ungeprueft** |
| Guitar-Pro-Import | erledigt (2026-12-10 geprueft, Doku in README/COVERAGE nachgezogen) |
| Live-Plugin unter macOS | nicht hier machbar (kein Mac; CI prueft nur das Datei-Backend) |
| Veroeffentlichung PyPI und MCP-Registry | braucht Konten/Token des Benutzers; siehe `docs/PUBLISHING.md` |

## Eher nicht

- Audio oder Scans in Noten umwandeln (Basic Pitch, Audiveris): grosse externe Abhaengigkeiten, unsichere Qualitaet.
- Tabulatur-Systeme und Akkordklammern: laut `docs/LIMITS.md` ueber die Plugin-API nicht moeglich.
