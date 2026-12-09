# memory.md

Verifizierter Fortschritt und Uebergabe. Neueste Eintraege oben.

**2026-12-09 (spaeter) Funktionsmatrix und Veroeffentlichungsentwurf:** `docs/COVERAGE.md` (105 Matrixzeilen A-L, Spalten Backend/Konkurrenz/Phase/Machbarkeit; Abschaetzung 110-140 Tools gebuendelt, theoretisch 170-200; alles Plan, nichts getestet), `docs/PUBLISHING.md` (Kanaele und Zeitpunkt, Registry-Details ungeprueft). Konkurrenz-Toolzahlen (ghchen99 73, tskovlund 23, strongbeen04 20, JordanSucher 5 aktiv) aus Docs gezaehlt, nicht aus dem Code. Weiter offen: E1-E6.

**2026-12-09 Projekt angelegt, Recherche und Konzeptentwurf (keine Code-Arbeit):**
- Angelegt: `README.md`, `AGENTS.md`, `docs/RESEARCH.md`, `docs/CONCEPT.md`, `CHANGELOG.md`, `.gitignore`; Git-Repository (`main`), noch kein Commit.
- Lokal geprueft (MuseScore 4.6.5, Windows, Kopie von `Am_Kreuz_C_Dur.mscz` in Temp): `MuseScore4.exe --score-meta` (JSON, ca. 6 s), `--score-elements '{"types":[]}'` (JSON), `-o a.musicxml` (ca. 1,5 s, 37 KB) laufen headless. Alles andere in `docs/RESEARCH.md` ist als ungeprueft markiert (Plugin-WebSocket, Noten schreiben, `-j`, Transponieren, Parts).
- Empfehlung in `docs/CONCEPT.md`: Hybrid (Datei-Backend zuerst, Live-Plugin-Backend nach Spike, Skripte nur opt-in `script`). **Noch nicht vom Benutzer entschieden** (E1-E6).
- Naechster Einstieg: Entscheidungen E1-E6 mit dem Benutzer klaeren; danach Spikes S1-S5 (RESEARCH.md Abschnitt 6), dann Phase P1.
