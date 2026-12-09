# memory.md

Verifizierter Fortschritt und Uebergabe. Neueste Eintraege oben.

**2026-12-09 (spaeter) Spikes S1/S5 durchgefuehrt, S2-S4 offen:** Ergebnisse in `docs/SPIKES.md` (Skript `spikes/s1_cli.py`, nur Kopien in Temp). Bestanden: Batch `-j` (out als String/Liste), Transponieren `--score-transpose`, Parts, MusicXML-Rundlauf (alle Noten erhalten), PNG. Befund: `--score-elements` liefert ungueltiges JSON (Reparatur noetig). Extension-Batch `--extension` scheitert auf 4.6.5 (ASSERT `m.actions.size() > 0`), auch mit Beispiel. S2-S4 (Live-Plugin) nicht gemacht: Plugin muss in der GUI aktiviert werden; Vorschlag Termin am PC. Naechster Einstieg: S2-S4 mit Benutzer, oder P1 (Datei-Backend lesend) starten.

**2026-12-09 (spaeter) E7 Lizenz und Sprache:** MIT (`LICENSE` kopiert aus dem FreeCAD-Projekt, Copyright 2026 JakobThiessen), Python-Server (MCP SDK 2.x), QML/JS nur fuer das Live-Plugin; README-Lizenzbadge (statisch) ergaenzt. Offen: Pruefpunkt L1 (GPL von MuseScore vs. Plugin) vor Veroeffentlichung.

**2026-12-09 (spaeter) Entscheidungen E1-E6 bestaetigt:** alle Empfehlungen uebernommen, E6 = (c) beides. README zweisprachig (`README.md` EN, `README.de.md` DE) mit Badges (PayPal, X, LinkedIn, Status, MuseScore-Version, Windows); Release-/Downloads-/Clones-/Lizenz-Badges erst nach erster oeffentlicher Version und LICENSE, Linux-Badge erst nach Linux-Test. Naechster Einstieg: Spikes S1 (CLI-Batch/Transponieren/Parts/Import) und S5 (MusicXML-Rundlauf) headless auf Kopien in Temp; S2-S4 (Live-Plugin) nur mit Benutzer am PC.

**2026-12-09 (spaeter) Funktionsmatrix und Veroeffentlichungsentwurf:** `docs/COVERAGE.md` (105 Matrixzeilen A-L, Spalten Backend/Konkurrenz/Phase/Machbarkeit; Abschaetzung 110-140 Tools gebuendelt, theoretisch 170-200; alles Plan, nichts getestet), `docs/PUBLISHING.md` (Kanaele und Zeitpunkt, Registry-Details ungeprueft). Konkurrenz-Toolzahlen (ghchen99 73, tskovlund 23, strongbeen04 20, JordanSucher 5 aktiv) aus Docs gezaehlt, nicht aus dem Code. Weiter offen: E1-E6.

**2026-12-09 Projekt angelegt, Recherche und Konzeptentwurf (keine Code-Arbeit):**
- Angelegt: `README.md`, `AGENTS.md`, `docs/RESEARCH.md`, `docs/CONCEPT.md`, `CHANGELOG.md`, `.gitignore`; Git-Repository (`main`), noch kein Commit.
- Lokal geprueft (MuseScore 4.6.5, Windows, Kopie von `Am_Kreuz_C_Dur.mscz` in Temp): `MuseScore4.exe --score-meta` (JSON, ca. 6 s), `--score-elements '{"types":[]}'` (JSON), `-o a.musicxml` (ca. 1,5 s, 37 KB) laufen headless. Alles andere in `docs/RESEARCH.md` ist als ungeprueft markiert (Plugin-WebSocket, Noten schreiben, `-j`, Transponieren, Parts).
- Empfehlung in `docs/CONCEPT.md`: Hybrid (Datei-Backend zuerst, Live-Plugin-Backend nach Spike, Skripte nur opt-in `script`). **Noch nicht vom Benutzer entschieden** (E1-E6).
- Naechster Einstieg: Entscheidungen E1-E6 mit dem Benutzer klaeren; danach Spikes S1-S5 (RESEARCH.md Abschnitt 6), dann Phase P1.
