# MuseScore MCP Server

Geplant: ein MCP-Server, der einem KI-Assistenten (z. B. Claude) strukturierten Zugriff auf MuseScore Studio gibt.

**Status (2026-12-09): Konzept- und Recherchephase, noch kein Code.**
Lokal vorhanden: MuseScore Studio 4.6.5 (Windows). Die Recherche und der Konzeptentwurf liegen in `docs/`:

- [docs/RESEARCH.md](docs/RESEARCH.md): Schnittstellen (CLI, Plugin-API, Extensions, Dateiformate), bestehende MCP-Server, offene Pruefpunkte
- [docs/CONCEPT.md](docs/CONCEPT.md): Architekturvarianten, Empfehlung (Hybrid aus Datei- und Live-Backend, Skripte nur opt-in), Phasen, offene Entscheidungen E1-E6
- [docs/COVERAGE.md](docs/COVERAGE.md): Funktionsmatrix (105 Zeilen, Konkurrenzvergleich, Abschaetzung 110-140 Tools, theoretisch 170-200)
- [docs/PUBLISHING.md](docs/PUBLISHING.md): Veroeffentlichung und Reichweite (Entwurf)
- [memory.md](memory.md): Fortschritt und naechster Einstieg
- [AGENTS.md](AGENTS.md): Projektregeln

Nichts davon ist beschlossen, bis die Entscheidungen E1-E6 in `docs/CONCEPT.md` bestaetigt sind.
