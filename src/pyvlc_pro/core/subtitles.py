"""Plain-text subtitle timeline indexed by media time."""

from bisect import bisect_right
from pathlib import Path
import pysubs2
from PySide6.QtCore import QObject, QRunnable, Signal

FORMATS = {".srt", ".ass", ".vtt"}


def companions(video: Path) -> list[Path]:
    stem = video.stem.casefold()
    ranked = []
    for path in video.parent.iterdir():
        if path.suffix.lower() not in FORMATS:
            continue
        name = path.stem.casefold()
        if name == stem:
            rank = 1
        elif name.startswith(stem + "."):
            suffix = name[len(stem) + 1 :]
            if suffix not in {
                "ru",
                "rus",
                "ru.forced",
                "rus.forced",
                "en",
                "eng",
                "forced",
                "sdh",
            }:
                continue
            rank = 0 if suffix in ("ru", "rus") else 2
        else:
            continue
        if path.is_file():
            ranked.append((rank, path.name, path))
    return [p for _, _, p in sorted(ranked)]


class SubtitleResult(QObject):
    ready = Signal(int, object, object)


class FindSubtitles(QRunnable):
    def __init__(self, video, generation):
        super().__init__()
        self.video = video
        self.generation = generation
        self.result = SubtitleResult()

    def run(self):
        paths = []
        track = None
        try:
            paths = companions(self.video)
            if paths and paths[0].suffix.lower() != ".ass":
                track = Subtitles(paths[0])
        except (
            OSError,
            ValueError,
            IndexError,
            KeyError,
            OverflowError,
            pysubs2.exceptions.Pysubs2Error,
        ):
            pass
        self.result.ready.emit(self.generation, paths, track)


class Subtitles:
    def __init__(self, path: Path) -> None:
        self.name = path.name
        raw = path.read_bytes()
        try:
            text = raw.decode(
                "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            )
        except UnicodeDecodeError:
            text = raw.decode("cp1251")
        events = pysubs2.SSAFile.from_string(text, format_=path.suffix.lower()[1:])
        changes: dict[int, list[tuple[int, str]]] = {}
        for index, event in enumerate(events):
            line = event.plaintext.strip()
            if (
                event.is_comment
                or event.is_drawing
                or not line
                or event.end <= event.start
            ):
                continue
            changes.setdefault(event.start, []).append((index, line))
            changes.setdefault(event.end, []).append((index, ""))
        if not changes:
            raise ValueError("Нет реплик с корректными временными метками")
        self.times = sorted(changes)
        self.lines = [""]
        active: dict[int, str] = {}
        for time in self.times:
            for index, line in changes[time]:
                if line:
                    active[index] = line
                else:
                    active.pop(index, None)
            self.lines.append("\n".join(active.values()))

    def at(self, ms: int) -> str:
        return self.lines[bisect_right(self.times, ms)]
