# Grenzen der Plugin-API (MuseScore 4.6.5) und Pruefplan fuer 4.7.x

Stand 2026-12-09, Befunde mit MuseScore 4.6.5 unter Windows (Plugin-API 4.6); seit dem Umstieg auf MuseScore 4.7.8 (API 4.7) sind neue Befunde dort geprueft und als 4.7.8 gekennzeichnet. Die Spalte 4.7.x der aelteren Zeilen bleibt 'ungeprueft', bis sie erneut probiert werden. Die Spalte **4.7.x** wird erst
gefuellt, wenn 4.7 geprueft wird (vom Benutzer fuer spaeter vorgesehen); bis dahin gilt "ungeprueft". Gehen Funktionen
dort, kommt der Wechsel in `CHANGELOG.md` und die Spalte hier wird aktualisiert.

| Funktion | Verhalten in 4.6.5 | Ersatz heute | 4.7.x |
|---|---|---|---|
| Haltebogen (Tie) | `cmd("tie")` nach Auswahl ohne Wirkung | `live_add_connection` (kind `tie`) | **in 4.7.8 moeglich** (MusicXML-Export belegt); Achtung: bei anderer Tonhoehe im Folgeakkord aendert MuseScore die Folgenote, das Tool prueft das vorher |
| Bindebogen (Slur, Legato ueber mehrere Noten) | `cmd("add-slur")`/`slur` ohne Wirkung; `cursor.add(newElement(SLUR))` stuerzt MuseScore ab; `Cursor.addSlur` fehlt | `live_add_connection` (kind `slur`) | **in 4.7.8 moeglich** (Start- und Endnote ausgewaehlt, dann `add-slur`; MusicXML-Export belegt; im Plugin nicht lesbar, `newElement(SLUR)` nicht erneut versucht) |
| Voltas (Klammern 1./2.) | Spanner-Erzeugung unzuverlaessig (siehe Slur) | von Hand | in 4.7.8 live nicht moeglich (`cmd('add-volta')`/`volta` ohne Wirkung); **Datei-Tool `add_spanners`** schreibt sie in eine Kopie (MSCX) |
| Vorschlagsnoten (Grace Notes) | `noteType` neuer Chords schreibgeschuetzt, `cmd("acciaccatura")` ohne Wirkung | `live_add_connection` (kind `acciaccatura`/`appoggiatura`) | **in 4.7.8 moeglich** (Vorschlagsnote mit gleicher Tonhoehe, `graceNotes` lesbar) |
| Artikulation per `cmd("add-staccato")` | ohne Wirkung | Element anlegen, dann `.symbol` setzen (ist umgesetzt) | in 4.7.8 wirksam (MusicXML-Export belegt), Tool bleibt beim Element-Weg |
| Takte einfuegen | `cmd("insert-measure")` stuerzt ab, wenn in `startCmd` oder vor dem letzten Takt | `live_insert_measures` (ausserhalb `startCmd`, nicht vor dem letzten Takt), sonst anhaengen | ungeprueft |
| Partitur speichern (`writeScore`) | "Not implemented" laut Log | in MuseScore speichern oder Datei-Backend (`export_score`) | in 4.7.8 weiter nicht verfuegbar (`writeScore` undefiniert); `cmd('file-save')` speichert die geoeffnete Datei |
| Akkordsymbol: Text vor `cursor.add()` setzen | stuerzt ab | erst hinzufuegen, dann Text (umgesetzt) | ungeprueft |
| `Object.keys()` auf Measure/Cursor | stuerzt ab | nicht verwenden | ungeprueft |
| Stimme 2-4 mit direkt gesetztem Cursor | `cursor.segment` ist null, Schreiben geht ins Leere | Cursor erst in Stimme 1 positionieren (umgesetzt) | ungeprueft |
| Segment-Spanner lesen (`spannerForward`) | liefert nichts Brauchbares | Boegen nicht pruefbar | ungeprueft |
| Kopieren/Einfuegen (`cmd(\"copy\")`/`cmd(\"paste\")`) | Paste mit Bereichsauswahl als Ziel: Dialog "Kein Ziel fuer's Einfuegen" (blockiert MuseScore!); mit Element als Ziel: MuseScore stuerzt ab | `live_copy_measures` (liest und schreibt neu, nur Noten/Akkorde/Pausen, keine Triolen) | ungeprueft |
| Glissando | Spanner (wie Slur), nicht versucht | von Hand | in 4.7.8 live nicht moeglich (`cmd('add-glissando')` ohne Wirkung); **Datei-Tool** `add_spanners` (`glissandi`) |
| Instrument/Part entfernen | keine API (`removePart` u. ae. fehlen; `Score.removeElement` fehlt) | Undo direkt nach `live_add_instrument`, sonst von Hand | in 4.7.8 unveraendert (`removePart`, `removeElement` fehlen) |
| Part stumm/solo | `Channel.mute` wird nicht uebernommen, `solo` fehlt; `volume`/`pan` gehen | `live_set_part` mit `volume=0` | Neupruefung 4.7.8 (2026-12-10): `Channel.mute` bleibt beim Setzen `false`; `solo` laesst sich setzen, Wirkung auf die Wiedergabe **ungeprueft**; `midiProgram` (Klang) geht, siehe `live_set_part` mit `midi_program` |
| Part-Namen aendern | `longName`/`shortName` schreibgeschuetzt | von Hand | in 4.7.8 unveraendert (schreibgeschuetzt) |
| Rahmen (VBox/HBox/TBox), Textblock | kein API-Weg gefunden (`insertMeasure` fehlt; Einfuegen per Befehl nicht versucht wegen Absturzrisiko) | `live_insert_frame` | **in 4.7.8 moeglich** (`insert-vbox`/`insert-hbox`/`insert-textframe` mit Takt-Bereichsauswahl; Inhalt nicht ueber die API editierbar) |
| `Measure.lineBreak`/`pageBreak`-Eigenschaften | nicht echt (JS-Wrapper nimmt Zuweisungen an, MuseScore ignoriert sie) | Layout-Break-Element (`live_set_layout`) | ungeprueft |
| Instrumentenreihenfolge, Klammern | in 4.7.8: `newElement(BRACKET_ITEM)` liefert null, keine Reihenfolge-API | von Hand | in 4.7.8 nicht moeglich |
| Staff-Linienzahl, Tabulatur, Staff ausblenden | `Staff.lines()` braucht ein Fraction-Argument und ist nur lesend, `show` schreibgeschuetzt, kein Setter fuer den Stafftyp (4.7.8: `Staff.visible` ist schreibbar, siehe `live_set_staff`) | von Hand | Ausblenden in 4.7.8 moeglich (im Bild belegt); Linienzahl/Stafftyp weiter nicht (`staffType`, `setLines` u. ae. undefiniert) |
| Gitarrengriffbilder (FRET_DIAGRAM) | Element anlegbar, aber Punkte/Barre/Saiten nicht setzbar (`setDot` fehlt) | von Hand | in 4.7.8 weiter nicht moeglich: nur `fretStrings`, `fretFrets`, `fretOffset`, `showNut` vorhanden, `setDot`/`setBarre`/`setMarker` fehlen |
| Takte loeschen | in 4.7.8: `cmd('time-delete')` und vier weitere Befehlsnamen mit Bereichsauswahl ohne Wirkung (Taktzahl bleibt); keine Lösch-Funktion am Score-Objekt (`removeMeasures` o. ae. fehlen) | Inhalt leeren (`live_delete_range`), von Hand loeschen | in 4.7.8 nicht moeglich (4.6.5 nicht erneut geprueft) |
| Hairpins (Crescendo/Decrescendo-Gabeln) | in 4.7.8: `cmd('add-hairpin')` ohne Wirkung, `cursor.add(newElement(HAIRPIN))` (auch mit `spannerTicks`) erzeugt nichts Sichtbares, kein Absturz | Dynamikzeichen (`live_add_markings`), Text 'cresc.' als Staff-Text | in 4.7.8 nicht moeglich | **Umgehung auf Dateiebene:** `add_spanners`.
| Wiedergabe | bewusst nie gestartet (Benutzerwunsch: kein Ton) | - | - |

**Wichtig (4.7.8):** `cmd(...)`-Befehle (Tie, Slur, Vorschlagsnote, Rahmen, Staccato, `delete`) wirken nur, wenn das MuseScore-Hauptfenster aktiv ist; liegt der Fokus im Plugin-Fenster, passiert nichts (ohne Fehlermeldung, die Tools lesen deshalb zurueck und melden dann einen Fehler). Nach dem Start des Plugins einmal ins Notenfenster klicken. Ein geaendertes Plugin-QML wird in einer laufenden MuseScore-Sitzung nicht neu geladen (Komponenten-Cache): MuseScore neu starten, oder zur Entwicklung das Lade-Plugin `plugin_dev/musescore_mcp_live_dev.qml` verwenden (Hot-Reload, siehe CHANGELOG 0.17.0). Fokus: erst den Reiter 'Partitur' und dann eine Note im Hauptfenster anklicken, sonst wirken `cmd(...)`-Befehle nicht.

Nicht erneut probiert (Absturzrisiko): `Object.keys()` auf Measure/Cursor, Paste mit Element als Ziel, `newElement` fuer Spanner, Akkordsymbol-Text vor `cursor.add()`, `insert-measure` in `startCmd`.

## Taktstrichtypen und Ghost-Notes (4.7.8 geprueft, 2026-12-10)

- `BarLine.subtype` (und `subtypeName`) ist lesbar, aber schreibgeschuetzt (`Cannot assign to read-only property`); ein Enum `BarLineType` gibt es im Plugin nicht; `cmd("double-bar")` und aehnliche Namen bleiben ohne Wirkung. Doppel-/Schlussstrich ist daher nicht setzbar (nur Wiederholungsstriche ueber `Measure.repeatStart/End`).
- `Note.hasParentheses` laesst sich lesen, aber Zuweisung (1, true, 2) aendert nichts; Klammern um Noten (Ghost Notes) gehen nicht. Kreuz-Notenkopf (`cross`) geht.

## Pruefplan fuer 4.7.x (spaeter)

1. MuseScore 4.7.x installieren (separater Pfad, `MUSESCORE_MCP_EXE`), Plugin neu installieren, Gates: `tests/live_*_gui_check.py`.
2. Jede Zeile der Tabelle mit einem kleinen Skript (`live_run_script`) erneut probieren, wirkungslose oder abstuerzende
   Befehle zuerst auf einer Testkopie; Ergebnis in die Spalte 4.7.x eintragen.
3. Funktioniert etwas neu, ein Tool ergaenzen und die Zeile als "ab 4.7" markieren; `get_capabilities` soll die
   MuseScore-Version melden, damit ein Tool bei 4.6 klar ablehnt statt ins Leere zu laufen.

## Umgehung auf Dateiebene (2026-12-10)

Was die Plugin-API nicht kann, schreiben die Datei-Tools in eine Kopie der Partitur (MSCX-XML, Quelle bleibt unveraendert, MuseScore oeffnet das Ergebnis erneut): `add_spanners` (Voltas, Hairpins, Glissandi), `add_ghost_notes` (Klammern um Noten, nur MuseScore-4.7-Format), `set_barlines` (Doppel-, gestrichelt, punktiert, Schluss, ...), `delete_measures` (nicht Takt 1; abgelehnt bei Clef/Taktart/Tonart-Wechsel im Bereich oder wenn Bindebogen/Haltebogen/Hairpin/Volta die Bereichsgrenze kreuzt). Nicht ueber Dateiebene geloest: Instrument entfernen/umordnen, Part umbenennen, Stafflinien, Griffbilder-Punkte.

## Korrektur 2026-12-10: Neupruefung der Plugin-Grenzen (MuseScore 4.7.8, Windows)

Methode: eigene MuseScore-Instanz mit Temp-Kopie, Live-Plugin, JS-Proben ueber die Skript-Operation, Ergebnis jeweils per Speichern der Kopie und MSCX-Inhalt bzw. PNG-Render geprueft. **Mehrere der oben als nicht moeglich eingetragenen Punkte gehen doch** (die fruehen Proben waren zu knapp: fehlende `spannerTick`/`spannerTicks`, falsche Befehlsnamen, MuseScore-Fenster nicht aktiv). Die Tabellenzeilen oben bleiben als Historie stehen; massgeblich ist diese Liste. Die Live-Tools dazu sind **noch nicht gebaut**.

| Funktion | Ergebnis |
|---|---|
| Takte loeschen | geht: Bereich per `selection.selectRange` waehlen, dann `cmd('time-delete')`. Wirkt **nur, wenn das MuseScore-Hauptfenster aktiv/fokussiert ist** (ohne Fokus bleibt die Taktzahl gleich, ohne Fehlermeldung). Taktzahl danach pruefen. 10 -> 8 -> 6 Takte belegt. |
| Hairpin | geht: `newElement(Element.HAIRPIN)`, `spannerTick = fraction(tick, 1920)`, `spannerTicks = fraction(laenge, 1920)`, `cursor.rewindToTick(tick)`, `cursor.add(h)`. Spanner im MSCX und im Bild belegt. `cmd('add-hairpin'/'crescendo'/'decrescendo')` wirkungslos. |
| Volta | geht: wie Hairpin mit `Element.VOLTA`, `beginText`. Im Bild belegt (Klammer mit '1.'); `endings`-Liste und Endhaken nicht geprueft. |
| Doppel-/Schlussstrich | geht: `barElement.barlineType = 2` (Segment `lastSegment`, `elementAt(0)`); im MSCX `<subtype>double</subtype>`. `subtype` selbst ist schreibgeschuetzt. Andere Werte nicht einzeln geprueft. |
| Ghost Note (Klammern) | geht: `note.ghost = true` setzt Klammern (`<parentheses>both</parentheses>` + `<ghost>1</ghost>` im MSCX). `hasParentheses` wird stillschweigend ignoriert. |
| Instrument entfernen | geht: `curScore.removeParts([part])` (nach `appendPart` getestet, 2 -> 1 Part). |
| Instrument/Part umbenennen | geht: `curScore.setInstrumentName(part, fraction(0,1), 'Name')` (3 Argumente) bzw. `setInstrumentAbbreviature`; `Part.longName/shortName/partName` bleiben schreibgeschuetzt. |
| Instrumentenreihenfolge | geht: `curScore.moveParts([part], zielPart, false)` (Flöte vor Violine); Bedeutung des Bool-Arguments nur am Beispiel belegt. |
| Stafflinien | unklar: `staff.lines(fraction(0,1))` lesbar (5); `curScore.setStaffType(staff, fraction(0,1), a, b)` laeuft ohne Fehler, Linienzahl blieb 5 (Argumente unbekannt). |
| Glissando | geht live **nicht**: `newElement(Element.GLISSANDO)` + `cursor.add` und `cmd('add-glissando')` erzeugen nichts. Weiter nur das Datei-Tool `add_spanners`. |

Weitere in `curScore` gefundene, **nicht erprobte** Methoden: `appendPartByMusicXmlId`, `insertPart`, `replacePart`, `replaceInstrument`, `setPartVisible`, `setPartSharpFlat`, `removeStaves`, `appendStaff`, `appendLinkedStaff`, `addRemoveSystemLocks`, `removeSystemObjects`, `setScoreOrder`.
