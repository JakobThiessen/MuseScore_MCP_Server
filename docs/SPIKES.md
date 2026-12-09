# Spike-Ergebnisse (Phase P0)

Stand: 2026-12-09, MuseScore Studio 4.6.5, Windows 11. Skript: [spikes/s1_cli.py](../spikes/s1_cli.py) (arbeitet nur auf Kopien in einem Temp-Ordner, Originale unveraendert).
Getestet an zwei Benutzerscores: `Gott_ist_da.mscz` (32 Takte, 106 Noten, Quelle MuseScore 4.1.1) und `Am_Kreuz_C_Dur.mscz` (17 Takte, 76 Noten, Quelle 3.6.2).

## Zusammenfassung

| Spike | Thema | Ergebnis |
|---|---|---|
| S1 | CLI-Batch, Transponieren, Parts, Import | **bestanden** (mit Einschraenkungen unten) |
| S5 | MusicXML-Rundlauf, MSCZ-Container | **bestanden** (Noten und Takte erhalten; Layout kann abweichen) |
| S2 | Plugin <-> Server-Verbindung auf 4.6.5 | **bestanden mit HTTP (XMLHttpRequest)**; WebSocket nicht getestet (siehe unten) |
| S3 | Noten per Plugin schreiben | **bestanden** (Note gesetzt, ein Undo-Schritt) |
| S4 | Dauerbetrieb eines Plugins mit Befehls-Polling | **bestanden**; Start nur per Menue, **kein Autostart** |

## S1: Kommandozeile (alles headless, je ca. 1-2 s)

| Funktion | Ergebnis |
|---|---|
| Batch-Job `-j job.json` | `[{"in":"a.mscz","out":["x.pdf","x.mid","x.musicxml"]}]` erzeugt alle drei Dateien (Exit 0). `out` als String oder Liste von Strings; **verschachtelte Listen werden abgelehnt (Exit 1303)**. |
| Transponieren `--score-transpose '{"mode":"by_key","targetKey":2,"direction":"closest"}'` | Funktioniert: alle 106 bzw. 76 Noten geaendert, z. B. C4->D4, B3->A3 (naechste Richtung). Ergebnis kommt als Base64-MSCZ im JSON auf stdout. Optionsnamen: `mode` (`by_key`, `by_interval`, `diatonically`), `direction` (`up`, `down`, `closest`), `targetKey`, `transposeInterval` (Index der Intervallliste bzw. Schritte), `transposeKeySignatures`, `transposeChordNames`, `useDoubleSharpsFlats`; falsche Optionen liefern Exit 1311. Die Ausgabe enthaelt zusaetzlich ein Base64-PDF. Alle drei Modi in Phase 2 getestet. |
| Parts `--score-parts` | JSON mit Teilenamen und je einem Base64-MSCZ pro Part (die Testscores haben nur "Piano"); mehrteilige Scores **ungeprueft**. |
| PNG-Export `-o img.png` | `img-1.png` je Seite. |

## S5: Rundlauf und Dateiformat

- **MusicXML-Rundlauf** (`-o x.musicxml`, dann `-o rt.mscz x.musicxml`): Takte, Tonart und **alle Noten (106/106, 76/76 nach Takt/Beat/Staff/Voice/Name)** bleiben erhalten. Abweichung: `Gott_ist_da` hat nach dem Rundlauf 2 statt 1 Seite (Layout), Seitenzahl ist also kein Vergleichsmerkmal.
- **MSCZ ist ein ZIP** mit `.mscx` (XML), `score_style.mss`, Vorschau und `container.xml`; das MSCX traegt die Quellversion (`4.10` bzw. `3.02`). Direktes Lesen ohne MuseScore ist moeglich, das Format haengt aber von der Hauptversion ab (Entscheidung: nur ueber MuseScore schreiben, MSCX nur lesen).

## Befunde, die den Entwurf beeinflussen

1. **`--score-elements` liefert ungueltiges JSON:** `{"scoreElements": "[...]"}` enthaelt das innere JSON **ohne Escaping der Anfuehrungszeichen**. Der Server muss den inneren Text selbst herausloesen (im Skript `elements_json`). Mit `{"types":["Note"]}` laesst sich nach Typ filtern.
2. **Zusaetzliche Ausgabe auf stderr:** `Instrument folder environment variable not defined!` (MuseSampler) bei jedem Aufruf; harmlos, nicht als Fehler werten.
3. **Rueckgabecodes:** Batch-Fehler liefern Exit 1303 bzw. 23; es gibt keine lesbare Fehlermeldung auf stdout, die Ursache steht nur im Log (`%LOCALAPPDATA%\MuseScore\MuseScore4\logs`, mit `-d` ausfuehrlicher). Der Server muss daraus eigene Fehlercodes ableiten.
4. **Ordner:** Benutzer-Extensions liegen in `%LOCALAPPDATA%\MuseScore\MuseScore4\extensions`, Plugins in `Documents\MuseScore4\Plugins`.

## Headless-Bearbeiten ueber Extensions (zusaetzlich geprueft, nicht gelungen)

Die Hilfe nennt `--extension <uri>` fuer Batch-Jobs; das mitgelieferte `batch_example` ruft ein JS auf, das mit `api.engraving.curScore.addText(...)` die Partitur aendert. Das waere ein Weg zum **Bearbeiten ohne GUI**.
Auf 4.6.5 scheiterte jeder Versuch (auch mit dem mitgelieferten Beispiel und einem eigenen Composite-Manifest): Exit 23, im Log `ExtensionsProvider::action | ASSERT FAILED: m.actions.size() > 0`
und `ConverterController::fileConvert | Failed to convert by extension`. Die Manifeste werden geladen (Log), aber die Aktion wird nicht gefunden. Offen: Test auf 4.7.x, andere URI-Form oder Aktivierung der Extension in der GUI.
Mein Test-Manifest wurde wieder geloescht.

## S2-S4: Live-Plugin (2026-12-09, MuseScore 4.6.5 GUI, Windows)

Aufbau: `spikes/plugin/mcp_spike.qml` in `Documents\MuseScore4\Plugins\mcp_spike\`; Plugin-Verwaltung zeigt es unter "Deaktiviert", Aktivieren per Klick (Seite Plug-ins > Eintrag > Aktivieren), Start ueber Menue Plug-ins > Kompositions-/Arrangierwerkzeuge > MCP Spike. Testpartitur war eine Kopie im Temp-Ordner, nicht eine Benutzerdatei. "Noten beim Bearbeiten abspielen" wurde auf Wunsch des Benutzers in den Einstellungen ausgeschaltet (Einstellungen > Noteneingabe > Notenvorschau).

- **S2 bestanden:** Das Plugin erreicht per `XMLHttpRequest` einen lokalen HTTP-Server (127.0.0.1:8765) und meldete `api=40605` (MuseScore-API 4.6.5) sowie den Namen der Partitur. WebSocket (`QtWebSockets`) wurde **nicht** getestet; HTTP genuegt fuer ein Polling-Modell (Plugin fragt Befehle beim Server ab).
- **S3 bestanden:** `curScore.newCursor()`, `startCmd()`, `cursor.addNote(72)`, `endCmd()` aendert die offene Partitur sichtbar (erste Note C4 -> C5). **Ein** Strg+Z stellte den Zustand komplett wieder her (C4, Liedtext, Akkordsymbol). Befund: `addNote` am Anfang **ersetzt** die vorhandene Note statt einzufuegen.
- **S4 bestanden (Dauerbetrieb), kein Autostart:** `spikes/plugin/mcp_poll.qml` (`pluginType: "dock"`, QML-`Timer` 1 s) fragt `spikes/plugin/poll_srv.py` ab (Port 8766). Nach dem Start per Menue lief das Polling ueber 70 s ununterbrochen; ein Befehl `info` (Partitur-Name, Takte) und `addnote` wurden binnen 1 s ausgefuehrt, das Ergebnis ging per `/result` zurueck, die Note erschien in der GUI. Das Plugin oeffnet ein kleines schwebendes Fenster. Befunde: (1) Plugins starten **nie von allein**, der Benutzer muss das Plugin pro MuseScore-Sitzung einmal im Menue starten; (2) das Polling laeuft nach Schliessen des Fensters und sogar nach "Deaktivieren" weiter, bis MuseScore beendet wird (Timer lebt in der Instanz); (3) bei fehlendem Server schlaegt der Aufruf still fehl (try/catch), MuseScore bleibt bedienbar. Latenz 0-1 s je Befehl (Polling-Intervall).
- Nebenwirkung: Das Plugin `MCP Spike` bleibt in Ihrer MuseScore-Installation aktiviert (Plug-ins-Seite > Deaktivieren, oder Ordner `Documents\MuseScore4\Plugins\mcp_spike` loeschen).

## Konsequenzen fuer die Phasen

- **P1 kann starten:** `score_info` (`--score-meta`), `list_elements` (`--score-elements`, mit Reparatur des JSON), Export (PDF/MIDI/MusicXML/PNG), Batch.
- **P2-Teile sind belegt:** Transponieren (`by_key`), Parts, MusicXML-Import/-Rundlauf.
- **Bearbeiten einzelner Noten:** Live-Backend per Plugin ist machbar (S2, S3 bestanden); Architektur: Server oeffnet lokalen HTTP-Port, Plugin pollt Befehle. Offen: Autostart (nicht vorhanden), Befehlsumfang der Plugin-API (Noten setzen/loeschen, Text, Takte), Mehrfach-Partituren, Lizenz (L1).
