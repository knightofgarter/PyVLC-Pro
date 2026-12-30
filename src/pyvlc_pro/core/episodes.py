"""Find only the immediate successor in the same series and season."""

import re
from pathlib import Path
from PySide6.QtCore import QObject, QRunnable, Signal
from .playlist import MediaItem

VIDEO = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".ts", ".mpg", ".mpeg"}
NUMBER = re.compile(
    r"(?<!\d)(?:s(\d{1,2})[ ._-]*e|(\d{1,2})[xх]|(?:episode|серия|ep)[ ._-]*)(\d{1,3})(?!\d)",
    re.I,
)


def episode(title: str) -> tuple[str, int, int] | None:
    # DLNA titles often have no file extension (e.g. "Show.S01E02").
    match = NUMBER.search(title)
    if not match:
        return None
    name = re.sub(r"[\W_]+", " ", title[: match.start()].casefold()).strip()
    return name, int(match[1] or match[2] or 0), int(match[3])


def successor(title: str) -> tuple[str, int, int] | None:
    parts = episode(title)
    return (parts[0], parts[1], parts[2] + 1) if parts else None


def nearby(path: Path) -> MediaItem | None:
    target = successor(path.name)
    if not target or path.suffix.lower() not in VIDEO:
        return None
    matches = [
        p
        for p in path.parent.iterdir()
        if p.suffix.lower() in VIDEO and episode(p.name) == target and p.is_file()
    ]
    if not matches:
        return None
    choice = min(
        matches, key=lambda p: (p.suffix.lower() != path.suffix.lower(), p.name)
    )
    return MediaItem.from_source(str(choice))


class Result(QObject):
    ready = Signal(int, object)


class Lookup(QRunnable):
    def __init__(self, path: Path, generation: int) -> None:
        super().__init__()
        self.path = path
        self.generation = generation
        self.result = Result()

    def run(self) -> None:
        try:
            item = nearby(self.path)
        except (OSError, ValueError, RuntimeError):
            item = None
        self.result.ready.emit(self.generation, item)
