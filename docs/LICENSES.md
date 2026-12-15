# Lizenzpruefung (Pruefpunkt L1, 2026-12-09)

Keine Rechtsberatung, sondern die Einschaetzung des Projekts.

## Ergebnis

| Bestandteil | Lizenz | Bewertung |
|---|---|---|
| Dieses Projekt (Server, Tests, Plugin) | MIT (`LICENSE`) | in Ordnung |
| MuseScore Studio | GPL-3.0 | wird nur als **separates Programm** ueber die Kommandozeile (`MuseScore4.exe`) und per Plugin-Schnittstelle benutzt; nichts von MuseScore wird mitgeliefert oder gelinkt |
| Live-Plugin (`plugin/musescore_mcp_live.qml`) | MIT | laeuft im MuseScore-Prozess; MIT ist GPL-kompatibel, das Zusammenspiel im laufenden MuseScore ist daher unkritisch. Der SPDX-Hinweis steht im Kopf der Datei |
| Abhaengigkeiten (`mcp`, `pydantic`, `anyio`: MIT; `starlette`, `httpx2`: BSD-3-Clause; `jsonschema`: MIT; `cryptography`: Apache-2.0/BSD-3-Clause; `pywin32`: PSF; `pypdf` (Songbook, seit 2026-12-15): BSD-3-Clause) | permissiv | mit MIT vereinbar; Lizenztexte bleiben bei den Paketen |
| `pyphen` (optional fuer `add_lyrics` mit `hyphenator="pyphen"`, seit 2026-12-15) | GPL-2.0+/LGPL-2.1+/MPL-1.1 (Wahl), Woerterbuecher eigene Lizenzen | nicht mitgeliefert und keine Abhaengigkeit; nur genutzt, wenn der Benutzer es selbst installiert; ohne es greifen die eigenen Trennregeln |

## Hinweise

- **Marke:** "MuseScore" ist eine Marke von Muse Group. Das Projekt ist inoffiziell und nicht mit MuseScore oder Muse Group verbunden; der Hinweis steht in den READMEs.
- **Weitergabe von MuseScore-Dateien:** keine Beispielpartituren aus MuseScore oder von musescore.com mitliefern; Testdaten sind selbst erzeugt (`tests/data/`).
- **Plugin-Beispiele:** Code aus MuseScore-Beispielplugins (GPL) wurde nicht uebernommen; das Plugin ist eigener Code. Bei kuenftiger Uebernahme von Fremdcode Lizenz pruefen.
- **Offen:** keine.
