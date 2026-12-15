"""File backend: music theory worksheets with a solution sheet.

Kinds: ``note_names``, ``intervals``, ``triads``, ``key_signatures``; task ``identify`` (the music is given, the name is the answer)
or ``construct`` (the name is given, the music is the answer). Every task is one measure, numbered above. The worksheet and the
solution are written as ABC and converted with :mod:`abc` (title frame, lyrics as answers), then saved by MuseScore in the format
of the output path. ``seed`` makes a sheet reproducible; it is returned.
"""
from __future__ import annotations

import random
import re
import tempfile
from pathlib import Path

from . import abc, scores
from .errors import MuseScoreError

KINDS = ("note_names", "intervals", "triads", "key_signatures")
STEPS = "CDEFGAB"
STEP_PC = [0, 2, 4, 5, 7, 9, 11]
PERFECT = {1: 0, 4: 5, 5: 7, 8: 12}
MAJOR = {2: 2, 3: 4, 6: 9, 7: 11}
INTERVALS = {
    "easy": ["m2", "M2", "m3", "M3", "P4", "P5", "m6", "M6", "m7", "M7", "P8"],
    "medium": ["m2", "M2", "m3", "M3", "P4", "P5", "m6", "M6", "m7", "M7", "P8"],
    "hard": ["m2", "M2", "A2", "m3", "M3", "P4", "A4", "d5", "P5", "A5", "m6", "M6", "d7", "m7", "M7", "P8"],
}
TRIADS = {"easy": ["major", "minor"], "medium": ["major", "minor", "dim"], "hard": ["major", "minor", "dim", "aug"]}
TRIAD_PARTS = {"major": ("M3", "P5"), "minor": ("m3", "P5"), "dim": ("m3", "d5"), "aug": ("M3", "A5")}
KEY_RANGE = {"easy": 2, "medium": 4, "hard": 7}
SPAN = {"easy": 6, "medium": 7, "hard": 9}                  # diatonic steps around the middle line
MIDDLE = {"treble": 4 * 7 + 6, "bass": 3 * 7 + 1}           # B4, D3
TITLES = {
    "de": {"note_names": "Noten", "intervals": "Intervalle", "triads": "Dreiklänge", "key_signatures": "Tonarten",
           "identify": "bestimmen", "construct": "notieren", "solution": "Lösung", "name": "Name: ____________________"},
    "en": {"note_names": "Note names", "intervals": "Intervals", "triads": "Triads", "key_signatures": "Key signatures",
           "identify": "– name them", "construct": "– write them", "solution": "Solution", "name": "Name: ____________________"},
}
QUALITY_DE = {"P": "r", "M": "gr", "m": "kl", "A": "ü", "d": "v"}
MAJOR_KEYS = ["Cb", "Gb", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#"]
MINOR_KEYS = ["Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#", "G#", "D#", "A#"]
BLANK = "……"


def _semitones(interval: str) -> tuple[int, int]:
    quality, number = interval[0], int(interval[1:])
    if number in PERFECT:
        return number, PERFECT[number] + {"P": 0, "A": 1, "d": -1}[quality]
    return number, MAJOR[number] + {"M": 0, "m": -1, "A": 1, "d": -2}[quality]


def _above(note: tuple[int, int], interval: str) -> tuple[int, int]:
    """(diatonic index, alter) of the note ``interval`` above ``note``."""
    number, semis = _semitones(interval)
    index, alter = note
    upper = index + number - 1
    pc = lambda i, a: (i // 7) * 12 + STEP_PC[i % 7] + a  # noqa: E731
    return upper, pc(index, alter) + semis - pc(upper, 0)


def note_name(note: tuple[int, int], language: str) -> str:
    step, alter = STEPS[note[0] % 7], note[1]
    if language == "en":
        return step + {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}[alter]
    base = "H" if step == "B" else step
    if alter == 0:
        return base
    if alter > 0:
        return base + "is" * alter
    special = {("B", -1): "B", ("E", -1): "Es", ("A", -1): "As", ("B", -2): "Heses", ("E", -2): "Eses", ("A", -2): "Asas"}
    return special.get((step, alter), base + "es" * -alter)


def interval_name(interval: str, language: str) -> str:
    return interval if language == "en" else QUALITY_DE[interval[0]] + interval[1:]


def triad_name(root: tuple[int, int], quality: str, language: str) -> str:
    name = note_name(root, language)
    if language == "en":
        return f"{name} {quality}"
    return {"major": f"{name}-Dur", "minor": f"{name.lower()}-Moll", "dim": f"{name}-verm.", "aug": f"{name}-überm."}[quality]


def key_name(fifths: int, language: str) -> str:
    major, minor = MAJOR_KEYS[fifths + 7], MINOR_KEYS[fifths + 7]
    if language == "en":
        return f"{major} major / {minor} minor"
    to_de = lambda n: note_name((STEPS.index(n[0]), {"": 0, "#": 1, "b": -1}[n[1:]]), "de")  # noqa: E731
    return f"{to_de(major)}-Dur / {to_de(minor).lower()}-Moll"


def _abc_note(note: tuple[int, int], altered: dict) -> str:
    index, alter = note
    step, octave = STEPS[index % 7], index // 7
    key = (step, octave)
    accidental = {-2: "__", -1: "_", 0: "", 1: "^", 2: "^^"}[alter]
    if alter == 0 and altered.get(key, 0) != 0:
        accidental = "="
    altered[key] = alter
    if octave >= 5:
        return accidental + step.lower() + "'" * (octave - 5)
    return accidental + step + "," * (4 - octave)


class _Generator:
    def __init__(self, kind: str, difficulty: str, clef: str, rng: random.Random):
        self.kind, self.difficulty, self.clef, self.rng = kind, difficulty, clef, rng
        self.low, self.high = MIDDLE[clef] - SPAN[difficulty], MIDDLE[clef] + SPAN[difficulty]

    def _note(self, low: int, high: int) -> tuple[int, int]:
        index = self.rng.randint(low, high)
        if self.difficulty == "easy":
            return index, 0
        return index, self.rng.choice([0, 0, 1, -1])

    def task(self) -> dict:
        for _ in range(200):
            item = getattr(self, self.kind)()
            if item is not None:
                return item
        raise MuseScoreError("invalid_arguments", "Could not generate a task for these settings.")

    def note_names(self):
        note = self._note(self.low, self.high)
        if note[1] and STEPS[note[0] % 7] + ("#" if note[1] > 0 else "b") in ("E#", "B#", "Cb", "Fb") and self.difficulty != "hard":
            return None
        return {"notes": [note], "answer": note}

    def intervals(self):
        interval = self.rng.choice(INTERVALS[self.difficulty])
        number = int(interval[1:])
        lower = self._note(self.low, self.high - number + 1)
        upper = _above(lower, interval)
        if abs(upper[1]) > 1 or (self.difficulty == "easy" and upper[1] != 0):
            return None
        return {"notes": [lower, upper], "answer": interval}

    def triads(self):
        quality = self.rng.choice(TRIADS[self.difficulty])
        root = self._note(self.low, self.high - 4)
        third, fifth = (_above(root, i) for i in TRIAD_PARTS[quality])
        if any(abs(n[1]) > 1 for n in (third, fifth)) or (self.difficulty == "easy" and any(n[1] for n in (root, third, fifth))):
            return None
        return {"notes": [root, third, fifth], "answer": (root, quality)}

    def key_signatures(self):
        limit = KEY_RANGE[self.difficulty]
        return {"notes": [], "answer": self.rng.randint(-limit, limit)}


def _label(kind: str, answer, language: str) -> str:
    if kind == "note_names":
        return note_name(answer, language)
    if kind == "intervals":
        return interval_name(answer, language)
    if kind == "triads":
        return triad_name(answer[0], answer[1], language)
    return key_name(answer, language)


def _measure(kind: str, task: dict, number: int, show_music: bool, harmonic: bool, solution: bool = False) -> str:
    altered: dict = {}
    notes = task["notes"]
    prefix = f'"^{number}."'
    if kind == "key_signatures":
        # lyrics cannot sit on rests: the answer (or the blank) is a text below the staff
        key = MAJOR_KEYS[task["answer"] + 7] if show_music else "C"
        below = "" if task.get("construct") else f'"_{task["label"] if solution else BLANK}"'
        return f"[K:{key}] {prefix}{below}x4 |"
    if not show_music:
        notes = notes[:1] if kind in ("intervals", "triads") else []
    if not notes:
        return f"{prefix}x4 |"
    if len(notes) == 1:
        if kind == "intervals" and not harmonic and not show_music:
            return f"{prefix}{_abc_note(notes[0], altered)}2 x2 |"
        return f"{prefix}{_abc_note(notes[0], altered)}4 |"
    if kind == "intervals" and not harmonic:
        return f"{prefix}{_abc_note(notes[0], altered)}2 {_abc_note(notes[1], altered)}2 |"
    return f"{prefix}[{''.join(_abc_note(n, altered) for n in notes)}]4 |"


def build_abc(kind: str, tasks: list[dict], title: str, subtitle: str, language: str, clef: str, task_type: str, harmonic: bool,
              solution: bool, per_line: int = 4) -> str:
    show_music = solution or task_type == "identify"
    lines = ["X:1", f"T:{title}", f"T:{subtitle}", f"C:{TITLES[language]['solution'] if solution else TITLES[language]['name']}",
             "M:none", "L:1/4", f"K:C clef={clef}"]
    words = []
    music = []
    for number, task in enumerate(tasks, 1):
        label = _label(kind, task["answer"], language)
        measure = _measure(kind, {**task, "label": label, "construct": task_type == "construct"}, number, show_music, harmonic, solution)
        if task_type == "construct" or kind == "key_signatures":
            if task_type == "construct":
                measure = measure.replace(f'"^{number}."', f'"^{number}. {label}"', 1)
            words.append("*")
        else:
            words.append((label if solution else BLANK).replace(" ", "~").replace("-", "\\-"))
        music.append(measure)
        if number % per_line == 0 or number == len(tasks):
            line = " ".join(music)
            lines.append(line[:-1] + "|]" if number == len(tasks) else line)
            if any(w != "*" for w in words):
                lines.append("w:" + " ".join(words))
            music, words = [], []
    return "\n".join(lines) + "\n"


def create_exercise_sheet(output: str, kind: str, task: str = "identify", count: int = 12, difficulty: str = "easy", clef: str = "treble",
                          language: str = "de", harmonic: bool = True, title: str | None = None, seed: int | None = None,
                          solution_output: str | None = None, overwrite: bool = False) -> dict:
    if kind not in KINDS:
        raise MuseScoreError("invalid_arguments", f"kind must be one of {', '.join(KINDS)}.")
    if task not in ("identify", "construct"):
        raise MuseScoreError("invalid_arguments", "task must be 'identify' or 'construct'.")
    if difficulty not in SPAN or clef not in MIDDLE or language not in TITLES:
        raise MuseScoreError("invalid_arguments", "difficulty must be easy/medium/hard, clef treble/bass, language de/en.")
    if not 1 <= count <= 48:
        raise MuseScoreError("invalid_arguments", "count must be 1..48.")
    seed = seed if seed is not None else random.SystemRandom().randint(1, 999999)
    rng = random.Random(seed)
    generator = _Generator(kind, difficulty, clef, rng)
    tasks: list[dict] = []
    for _ in range(count):
        for _attempt in range(20):
            item = generator.task()
            if not tasks or item["answer"] != tasks[-1]["answer"] or item["notes"] != tasks[-1]["notes"]:
                break
        tasks.append(item)
    words = TITLES[language]
    title = title or f"{words[kind]} {words[task]}"
    subtitle = {"easy": {"de": "leicht", "en": "easy"}, "medium": {"de": "mittel", "en": "medium"}, "hard": {"de": "schwer", "en": "hard"}}[difficulty][language]
    target = Path(output)
    solution_path = Path(solution_output) if solution_output else target.with_name(f"{target.stem}-{'loesung' if language == 'de' else 'solution'}{target.suffix}")
    if solution_path.resolve() == target.resolve():
        raise MuseScoreError("invalid_arguments", "solution_output must differ from output.")
    per_line = 4 if kind == "key_signatures" or (task == "construct" and kind == "triads") else 6
    results = {}
    for name, path, solution in (("sheet", target, False), ("solution", solution_path, True)):
        xml, _report = abc.to_musicxml(build_abc(kind, tasks, title, subtitle, language, clef, task, harmonic, solution, per_line))
        # a new system every per_line tasks, the same on both sheets
        xml = re.sub(r'<measure number="(\d+)"([^>]*)>', lambda m: m.group(0) + ('<print new-system="yes"/>' if int(m.group(1)) > 1 and (int(m.group(1)) - 1) % per_line == 0 else ""), xml)
        with tempfile.TemporaryDirectory(prefix="ms-exercise-") as directory:
            source = Path(directory) / "sheet.musicxml"
            source.write_text(xml, encoding="utf-8")
            results[name] = scores.export_score(str(source), str(path), overwrite=overwrite)
    return {"sheet": results["sheet"]["files"], "solution": results["solution"]["files"], "seed": seed, "kind": kind, "task": task,
            "difficulty": difficulty, "answers": [{"number": i, "answer": _label(kind, t["answer"], language)} for i, t in enumerate(tasks, 1)]}
