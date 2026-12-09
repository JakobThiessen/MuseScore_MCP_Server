# Veroeffentlichung und Reichweite (Entwurf)

Stand: 2026-12-09. **Nichts davon wird ohne ausdruecklichen Auftrag des Benutzers veroeffentlicht.** Angaben zu Registries und Verfahren sind aus dem Gedaechtnis und
muessen vor der Veroeffentlichung gegen die aktuellen Seiten geprueft werden (**ungeprueft**).

## Voraussetzungen, bevor man Reichweite sucht

1. **Belegte Qualitaet:** Tests ueber den echten MCP-Transport, Funktionsmatrix mit Status, ehrliche Grenzen (wie im FreeCAD-Projekt). Das ist das Alleinstellungsmerkmal gegenueber den bestehenden Servern.
2. **Einfache Installation:** `uvx musescore-mcp` (PyPI-Paket) oder Download eines MCPB-Bundles fuer Claude Desktop; MuseScore-Plugin in einem Schritt installierbar (Tool `A03`).
3. **Lizenz** (z. B. MIT) und `CHANGELOG.md`, Release-Tags, Versionsangabe der getesteten MuseScore-Versionen (4.6.5, 4.7.x).
4. **Demo:** kurzes GIF/Video (Prompt -> Partitur, Export, Transposition), 3-5 Beispiel-Prompts, Beispiel-Partituren unter freier Lizenz.
5. **Sprache:** README englisch (Zielgruppe weltweit), deutsche Fassung zusaetzlich.

## Kanaele (nach Aufwand/Wirkung)

| Kanal | Zweck | Hinweis (ungeprueft) |
|---|---|---|
| GitHub-Repo | Quelle, Issues, Releases | Topics: `mcp`, `model-context-protocol`, `musescore`, `music-notation`; Beschreibung mit Toolzahl und Versionen |
| PyPI | `uvx`/`pip`-Installation | Paketname frei pruefen |
| Offizielle MCP-Registry | Auffindbarkeit durch Clients | Veroeffentlichung per `mcp-publisher`, `server.json`, Namensraum ueber GitHub-Login (`io.github.<benutzer>/...`) |
| Verzeichnisse: Glama, mcp.so, PulseMCP, Smithery | Suche/Ranking | Teils automatische Aufnahme von GitHub; Eintrag bei Bedarf einreichen |
| Sammellisten ("awesome-mcp-servers") | Sichtbarkeit | per Pull Request, Regeln der jeweiligen Liste beachten |
| MCPB-Bundle (Claude Desktop) | Ein-Klick-Installation | Manifest und Bundle bauen; spaeter ggf. Aufnahme in Claude-Verzeichnisse |
| MuseScore-Community | Zielgruppe Notensetzer | Forum musescore.org (Plugins/Extensions), r/musescore; Plugin-Teil ggf. als MuseScore-Plugin/Extension anbieten |
| Claude-Code-Plugin/Skill | Workflows als Paket | optional spaeter |
| Kurzartikel/Video | Erklaerung des Hybridansatzes | z. B. "Alle Funktionen, 2 Backends, getestet" |

## Positionierung (Vorschlag)

- "Alle MuseScore-Funktionen in einem Server: Datei-Backend (headless, reproduzierbar) **und** Live-Backend (offene Partitur), strukturierte Tools mit Tests, Skripte nur opt-in."
- Vergleich ehrlich halten (nur belegte Aussagen; Zaehlung der Konkurrenz mit Stand und Quelle angeben).
- Beitraege/Credits: Ideen aus fremden Projekten nennen, Code nur mit passender Lizenz uebernehmen.

## Zeitpunkt

Erst nach P2 (Datei-Backend, getestet) eine erste oeffentliche Version (0.x), Live-Backend als "experimentell" kennzeichnen, bis die Spikes und Tests bestanden sind.
