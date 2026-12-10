"""End-to-end test over the real MCP stdio transport (requires MuseScore for the content checks)."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "data" / "simple.musicxml"
EXPECTED_TOOLS = {"create_drum_chart", "install_live_plugin", "add_spanners", "set_barlines", "add_ghost_notes", "delete_measures", "list_templates", "create_score_from_template", "live_mark_sections", "live_clear_voice", "live_transform_measures", "live_rearrange_voices", "score_structure", "find_repeated_measures", "live_add_navigation", "live_remove_annotations", "live_move_annotation", "get_capabilities", "score_info", "list_elements", "export_score", "list_scores", "transpose_score",
                  "extract_parts", "batch_export", "create_score", "live_status", "live_info", "live_read", "live_write_measure",
                  "live_undo", "live_set_lyrics", "live_set_chord_symbols", "live_set_key_signature",
                  "live_append_measures", "live_delete_range", "live_add_markings", "live_set_metadata", "live_set_time_signature",
                  "live_insert_measures", "live_set_repeats", "live_write_tuplet", "live_add_articulations", "live_set_clef", "live_respell_notes", "live_get_style", "live_set_staff", "live_add_fingering", "live_set_measure", "live_set_layout", "live_set_part", "live_copy_measures", "live_add_ornaments", "live_add_connection", "live_insert_frame", "live_format_notes", "live_set_style", "live_add_instrument", "live_set_pitch", "live_read_selection", "live_redo", "live_delete_measures", "live_add_spanners", "live_set_barlines", "live_set_ghost_notes", "live_remove_instrument", "live_rename_instrument", "live_move_instrument", "live_color_range", "live_set_measures_per_system", "live_select_measures", "live_collapse_repeat", "set_metadata", "set_tempo", "keep_parts", "list_instruments", "analyze_harmony", "live_beam_over_rests", "export_instruments", "add_text_frame", "number_bars_as_played", "add_measure_repeats", "live_remove_articulations", "live_add_label", "list_backups", "restore_backup", "transpose_for_instrument"}


def payload(result):
    if result.structured_content is not None:
        return result.structured_content
    return json.loads(result.content[0].text)


async def run():
    environment = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1", MUSESCORE_MCP_LIVE_PORT="18765")
    parameters = StdioServerParameters(command=sys.executable, args=["-m", "musescore_mcp.server"], env=environment)
    checks = []
    with tempfile.TemporaryDirectory(prefix="musescore-mcp-smoke-") as directory:
        work = Path(directory)
        async with stdio_client(parameters) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                names = {tool.name for tool in (await session.list_tools()).tools}
                assert names == EXPECTED_TOOLS, names
                checks.append(f"{len(names)} tools registered")
                caps = payload(await session.call_tool("get_capabilities", {}))
                assert caps["backends"]["file"] is True and caps["backends"]["live"] is False, caps
                checks.append(f"capabilities: MuseScore {caps['musescore']['version']}")
                # build a score through the server's own export path is not possible; create it with the CLI
                from musescore_mcp import musescore
                score = work / "simple.mscz"
                assert musescore.run(["-o", str(score), str(FIXTURE)], cwd=work).exit_code == 0
                info = payload(await session.call_tool("score_info", {"path": str(score)}))
                assert info["metadata"]["measures"] == 2, info
                checks.append("score_info")
                elements = payload(await session.call_tool("list_elements", {"path": str(score), "types": ["Note"]}))
                assert [e["name"] for e in elements["elements"]] == ["C4", "D4", "E4", "F4", "G4"], elements
                checks.append("list_elements")
                out = work / "out.musicxml"
                exported = payload(await session.call_tool("export_score", {"path": str(score), "output": str(out)}))
                assert out.exists() and exported["files"][0]["bytes"] > 0
                checks.append("export_score")
                listing = payload(await session.call_tool("list_scores", {"directory": str(work)}))
                assert listing["total"] == 1, listing
                checks.append("list_scores")
                # error paths: structured code in the tool error text, isError set, nothing written
                again = await session.call_tool("export_score", {"path": str(score), "output": str(out)})
                assert again.is_error and "file_exists" in again.content[0].text, again
                missing = await session.call_tool("score_info", {"path": str(work / "nope.mscz")})
                assert missing.is_error and "file_not_found" in missing.content[0].text, missing
                bad = await session.call_tool("list_elements", {"path": str(score), "limit": 0})
                assert bad.is_error, bad
                checks.append("error paths (file_exists, file_not_found, schema limit)")
                transposed = work / "t.mscz"
                done = payload(await session.call_tool("transpose_score", {"path": str(score), "output": str(transposed), "mode": "interval", "direction": "up", "interval": "M2"}))
                names = [e["name"] for e in payload(await session.call_tool("list_elements", {"path": done["files"][0]["path"], "types": ["Note"]}))["elements"]]
                assert names[:2] == ["D4", "E4"], names
                bad_mode = await session.call_tool("transpose_score", {"path": str(score), "output": str(work / "x.mscz"), "mode": "interval", "direction": "up", "interval": "Z9"})
                assert bad_mode.is_error and not (work / "x.mscz").exists()
                checks.append("transpose_score")
                two = work / "two.mscz"
                assert musescore.run(["-o", str(two), str(ROOT / "tests" / "data" / "two_parts.musicxml")], cwd=work).exit_code == 0
                (work / "parts").mkdir()
                parts = payload(await session.call_tool("extract_parts", {"path": str(two), "output_dir": str(work / "parts")}))
                assert [p["part"] for p in parts["parts"]] == ["Flute", "Cello"], parts
                checks.append("extract_parts")
                batch = payload(await session.call_tool("batch_export", {"items": [{"path": str(score), "output": str(work / "b.pdf")}, {"path": str(two), "output": str(work / "b2.musicxml")}]}))
                assert batch["succeeded"] == 2 and not batch["stopped_early"], batch
                checks.append("batch_export")
                spec = {"title": "Smoke", "key_fifths": 1, "parts": [{"name": "Flute", "measures": [[{"pitch": "G4", "duration": "whole", "chord": "G"}]]}]}
                created = payload(await session.call_tool("create_score", {"spec": spec, "output": str(work / "made.mscz")}))
                made = payload(await session.call_tool("score_info", {"path": created["files"][0]["path"]}))
                assert made["metadata"]["title"] == "Smoke" and made["metadata"]["keysig"] == 1, made
                wrong = await session.call_tool("create_score", {"spec": {"parts": [{"measures": [[{"pitch": "C4", "duration": "half"}]]}]}, "output": str(work / "wrong.mscz")})
                assert wrong.is_error and "measure_length_mismatch" in wrong.content[0].text and not (work / "wrong.mscz").exists(), wrong
                checks.append("create_score (+ measure_length_mismatch)")
                status = payload(await session.call_tool("live_status", {}))
                assert status["listening"] and not status["connected"], status
                no_plugin = await session.call_tool("live_info", {})
                assert no_plugin.is_error and "plugin_not_connected" in no_plugin.content[0].text, no_plugin
                bad_pitch = await session.call_tool("live_write_measure", {"measure": 1, "events": [{"pitches": ["H9"], "duration": "whole"}]})
                assert bad_pitch.is_error and "invalid_arguments" in bad_pitch.content[0].text, bad_pitch
                checks.append("live backend without plugin (plugin_not_connected, invalid_arguments)")
    print(json.dumps({"success": True, "checks": checks}, indent=2))


if __name__ == "__main__":
    asyncio.run(run())
