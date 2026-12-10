"""Regenerates the README example images with the file backend (needs MuseScore). Usage: python docs/images/make_images.py"""
import sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from musescore_mcp import drums, editing, generate, scoreedit, scores, spanners, templates  # noqa: E402

OUT = Path(__file__).resolve().parent


def png(source: Path, name: str):
    scores.export_score(str(source), str(OUT / f"{name}.png"), overwrite=True, resolution=110, trim_margin=20)
    for extra in OUT.glob(f"{name}-*.png"):   # multi-page: keep only page 1
        if extra.name != f"{name}-1.png":
            extra.unlink()
    first = OUT / f"{name}-1.png"
    if first.exists():
        first.replace(OUT / f"{name}.png")


def q(pitch, lyric=None, chord=None, duration="quarter"):
    event = {"pitch": pitch, "duration": duration}
    if lyric: event["lyric"] = lyric
    if chord: event["chord"] = chord
    return event


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    song = {"title": "Little Tune", "composer": "create_score", "key_fifths": 0, "beats": 4, "beat_type": 4, "tempo_bpm": 96,
            "changes": [{"measure": 5, "tempo_bpm": 132, "key_fifths": 1}],
            "parts": [{"name": "Voice", "measures": [
                [q("C5", "Ho", "C"), q("E5", "ly", None), q("G5", "li", "F"), q("E5", "ttle")],
                [q("D5", "tune", "G7"), q("F5", "on", None), q("G5", "the", "C"), {"rest": True, "duration": "quarter"}],
                [q("A5", "pa", "F"), q("G5", "per", None), q("F5", "sings", "C"), q("E5", "out")],
                [q("D5", "loud", "G7"), q("E5", "and", None), {"pitch": "C5", "duration": "half", "lyric": "clear", "chord": "C"}],
                [q("D5", "Now", "G"), q("G5", "faster", None), q("B5", "and", "D7"), q("A5", "in")],
                [{"pitch": "G5", "duration": "whole", "lyric": "end", "chord": "G"}]]},
                      {"name": "Bass", "clef": "bass", "measures": [[{"pitch": "C3", "duration": "whole"}]] * 6}]}
    score = tmp / "song.mscz"
    generate.create_score(song, str(score))
    png(score, "create_score")

    transposed = tmp / "song_d.mscz"
    editing.transpose_score(str(score), str(transposed), mode="interval", interval="M2", direction="up")
    png(transposed, "transpose")

    marked = tmp / "song_marked.mscz"
    spanners.add_spanners(str(score), str(marked), hairpins=[{"kind": "crescendo", "measure": 1, "to_measure": 2}, {"kind": "diminuendo", "measure": 3, "beat": 2, "to_measure": 4}],
                          voltas=[{"measure_from": 5, "measure_to": 5, "endings": [1], "repeat_end": True}, {"measure_from": 6, "measure_to": 6, "endings": [2], "closed": False}])
    png(marked, "add_spanners")

    glis = tmp / "song_gliss.mscz"
    spanners.add_spanners(str(score), str(glis), glissandi=[{"measure": 1, "beat": 0, "to_beat": 2}, {"measure": 2, "beat": 0, "to_beat": 2, "style": "wavy", "text": "gliss."}])
    ghost = tmp / "song_ghost.mscz"
    scoreedit.add_ghost_notes(str(glis), str(ghost), [{"measure": 3, "beat": 1}, {"measure": 3, "beat": 3}])
    bars = tmp / "song_bars.mscz"
    scoreedit.set_barlines(str(ghost), str(bars), [{"measure": 2, "style": "double"}, {"measure": 3, "style": "dashed"}, {"measure": 6, "style": "final"}])
    edited = tmp / "song_edited.mscz"
    scoreedit.delete_measures(str(bars), str(edited), 4, 4)
    png(edited, "file_edits")

    drum = tmp / "groove.mscz"
    drums.create_drum_chart({"pattern": {"hihat": "x.x.x.x.x.x.x.xx", "snare": "....x.......x...", "kick": "x.....x.x.......", "crash": "x..............."},
                             "bars": 2, "tempo_bpm": 104, "title": "Rock groove"}, str(drum))
    png(drum, "drum_chart")

    quartet = tmp / "quartet.mscz"
    templates.create_from_template("String_Quartet", str(quartet))
    png(quartet, "template")
print("done")
