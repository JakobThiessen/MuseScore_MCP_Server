# Grenzen der Plugin-API (MuseScore 4.6.5) und Pruefplan fuer 4.7.x

Stand 2026-12-09, Befunde mit MuseScore 4.6.5 unter Windows (Plugin-API 4.6); seit dem Umstieg auf MuseScore 4.7.8 (API 4.7) sind neue Befunde dort geprueft und als 4.7.8 gekennzeichnet. Die Spalte 4.7.x der aelteren Zeilen bleibt 'ungeprueft', bis sie erneut probiert werden. Die Spalte **4.7.x** wird erst
gefuellt, wenn 4.7 geprueft wird (vom Benutzer fuer spaeter vorgesehen); bis dahin gilt "ungeprueft". Gehen Funktionen
dort, kommt der Wechsel in `CHANGELOG.md` und die Spalte hier wird aktualisiert.

| Funktion | Verhalten in 4.6.5 | Ersatz heute | 4.7.x |
|---|---|---|---|
| Haltebogen (Tie) | `cmd("tie")` nach Auswahl ohne Wirkung | von Hand setzen (nur gleiche Tonhoehe) | ungeprueft |
| Bindebogen (Slur, Legato ueber mehrere Noten) | `cmd("add-slur")`/`slur` ohne Wirkung; `cursor.add(newElement(SLUR))` stuerzt MuseScore ab; `Cursor.addSlur` fehlt | von Hand | ungeprueft |
| Voltas (Klammern 1./2.) | Spanner-Erzeugung unzuverlaessig (siehe Slur) | von Hand | ungeprueft |
| Vorschlagsnoten (Grace Notes) | `noteType` neuer Chords schreibgeschuetzt, `cmd("acciaccatura")` ohne Wirkung | von Hand | ungeprueft |
| Artikulation per `cmd("add-staccato")` | ohne Wirkung | Element anlegen, dann `.symbol` setzen (ist umgesetzt) | ungeprueft |
| Takte einfuegen | `cmd("insert-measure")` stuerzt ab, wenn in `startCmd` oder vor dem letzten Takt | `live_insert_measures` (ausserhalb `startCmd`, nicht vor dem letzten Takt), sonst anhaengen | ungeprueft |
| Partitur speichern (`writeScore`) | "Not implemented" laut Log | in MuseScore speichern oder Datei-Backend (`export_score`) | ungeprueft |
| Akkordsymbol: Text vor `cursor.add()` setzen | stuerzt ab | erst hinzufuegen, dann Text (umgesetzt) | ungeprueft |
| `Object.keys()` auf Measure/Cursor | stuerzt ab | nicht verwenden | ungeprueft |
| Stimme 2-4 mit direkt gesetztem Cursor | `cursor.segment` ist null, Schreiben geht ins Leere | Cursor erst in Stimme 1 positionieren (umgesetzt) | ungeprueft |
| Segment-Spanner lesen (`spannerForward`) | liefert nichts Brauchbares | Boegen nicht pruefbar | ungeprueft |
| Kopieren/Einfuegen (`cmd(\"copy\")`/`cmd(\"paste\")`) | Paste mit Bereichsauswahl als Ziel: Dialog "Kein Ziel fuer's Einfuegen" (blockiert MuseScore!); mit Element als Ziel: MuseScore stuerzt ab | `live_copy_measures` (liest und schreibt neu, nur Noten/Akkorde/Pausen, keine Triolen) | ungeprueft |
| Glissando | Spanner (wie Slur), nicht versucht | von Hand | ungeprueft |
| Instrument/Part entfernen | keine API (`removePart` u. ae. fehlen; `Score.removeElement` fehlt) | Undo direkt nach `live_add_instrument`, sonst von Hand | ungeprueft |
| Part stumm/solo | `Channel.mute` wird nicht uebernommen, `solo` fehlt; `volume`/`pan` gehen | `live_set_part` mit `volume=0` | ungeprueft |
| Part-Namen aendern | `longName`/`shortName` schreibgeschuetzt | von Hand | ungeprueft |
| Rahmen (VBox/HBox/TBox), Textblock | kein API-Weg gefunden (`insertMeasure` fehlt; Einfuegen per Befehl nicht versucht wegen Absturzrisiko) | von Hand | ungeprueft |
| `Measure.lineBreak`/`pageBreak`-Eigenschaften | nicht echt (JS-Wrapper nimmt Zuweisungen an, MuseScore ignoriert sie) | Layout-Break-Element (`live_set_layout`) | ungeprueft |
| Instrumentenreihenfolge, Klammern | in 4.7.8: `newElement(BRACKET_ITEM)` liefert null, keine Reihenfolge-API | von Hand | in 4.7.8 nicht moeglich |
| Staff-Linienzahl, Tabulatur, Staff ausblenden | `Staff.lines()` braucht ein Fraction-Argument und ist nur lesend, `show` schreibgeschuetzt, kein Setter fuer den Stafftyp (4.7.8: `Staff.visible` ist schreibbar, siehe `live_set_staff`) | von Hand | Ausblenden in 4.7.8 moeglich, Rest ungeprueft |
| Gitarrengriffbilder (FRET_DIAGRAM) | Element anlegbar, aber Punkte/Barre/Saiten nicht setzbar (`setDot` fehlt) | von Hand | ungeprueft |
| Takte loeschen | in 4.7.8: `cmd('time-delete')` und vier weitere Befehlsnamen mit Bereichsauswahl ohne Wirkung (Taktzahl bleibt); keine Lösch-Funktion am Score-Objekt (`removeMeasures` o. ae. fehlen) | Inhalt leeren (`live_delete_range`), von Hand loeschen | in 4.7.8 nicht moeglich (4.6.5 nicht erneut geprueft) |
| Hairpins (Crescendo/Decrescendo-Gabeln) | in 4.7.8: `cmd('add-hairpin')` ohne Wirkung, `cursor.add(newElement(HAIRPIN))` (auch mit `spannerTicks`) erzeugt nichts Sichtbares, kein Absturz | Dynamikzeichen (`live_add_markings`), Text 'cresc.' als Staff-Text | in 4.7.8 nicht moeglich |
| Wiedergabe | bewusst nie gestartet (Benutzerwunsch: kein Ton) | - | - |

## Pruefplan fuer 4.7.x (spaeter)

1. MuseScore 4.7.x installieren (separater Pfad, `MUSESCORE_MCP_EXE`), Plugin neu installieren, Gates: `tests/live_*_gui_check.py`.
2. Jede Zeile der Tabelle mit einem kleinen Skript (`live_run_script`) erneut probieren, wirkungslose oder abstuerzende
   Befehle zuerst auf einer Testkopie; Ergebnis in die Spalte 4.7.x eintragen.
3. Funktioniert etwas neu, ein Tool ergaenzen und die Zeile als "ab 4.7" markieren; `get_capabilities` soll die
   MuseScore-Version melden, damit ein Tool bei 4.6 klar ablehnt statt ins Leere zu laufen.
