# Projektanweisungen

- Vor jeder Arbeit `AGENTS.md`, `memory.md` und `docs/CONCEPT.md` lesen. `memory.md` haelt verifizierten Fortschritt und den naechsten Einstieg fest.
- Die Entscheidungen E1-E6 in `docs/CONCEPT.md` sind am 2026-12-09 bestaetigt (Hybrid, Spikes zuerst, 4.6.5/4.7.x, EN-Tools/DE-Doku/zweisprachiges README, Skripte nur opt-in, Hauptnutzen beides). Naechster Schritt: Spikes P0 (S1-S5); Server-Code erst nach deren dokumentiertem Ergebnis.
- Lizenz MIT (`LICENSE`); Umsetzungssprache Python (Server), QML/JS nur fuer das Live-Plugin; Lizenzpruefung zu MuseScore-Plugins (RESEARCH L1) vor Veroeffentlichung.
- READMEs: `README.md` (EN) und `README.de.md` (DE) parallel pflegen, Badges wie im FreeCAD-Projekt, wo sinnvoll.
- Arbeite nur an der vom Benutzer genannten Phase. Keine automatische Erweiterung des Umfangs.
- Benutzerdateien (Partituren unter `Documents\MuseScore4`) nie veraendern: nur Kopien in Temp-Verzeichnissen verwenden. Testdateien, Exporte und Berichte nicht im Quellbaum ablegen.
- Die laufende MuseScore-Sitzung des Benutzers nicht beenden oder neu starten. Eigene Prozesse nur ueber die eigene PID beenden.
- Nichts als geprueft bezeichnen, was nicht ausgefuehrt wurde; ungeprueftes in der Doku als **ungeprueft** markieren.
- Freie Codeausfuehrung (Skript-Toolset `script`, Phase 4 umgesetzt) ist nur als opt-in und kein Teil der Abnahme-Workflows.
- Am Ende jedes Schritts `memory.md` aktualisieren (Datum, Ergebnis mit exakten Befehlen, offene Punkte, naechster Einstieg) und einen datierten Eintrag oben in `CHANGELOG.md` ergaenzen.
- Commit, Push, Tag nur auf Benutzerauftrag. Vorher offene Pull Requests/Issues pruefen, sobald es ein Remote-Repository gibt.
