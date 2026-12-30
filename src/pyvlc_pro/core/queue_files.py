"""Playlist interchange and season discovery, independent of playback."""

from pathlib import Path
from urllib.parse import urlsplit
from PySide6.QtCore import QSaveFile, QIODevice
from PySide6.QtCore import QObject, QRunnable, Signal
from .episodes import episode, VIDEO
from .playlist import MediaItem
from .settings import rememberable


class BatchResult(QObject):
    ready = Signal(int, object, int, str)


class Batch(QRunnable):
    def __init__(self, path, season, generation):
        super().__init__()
        self.path = path
        self.season = season
        self.generation = generation
        self.result = BatchResult()

    def run(self):
        try:
            items, skipped = (
                (season_items(self.path), 0) if self.season else read_queue(self.path)
            )
            self.result.ready.emit(self.generation, items, skipped, "")
        except (OSError, ValueError, RuntimeError) as error:
            self.result.ready.emit(self.generation, [], 0, str(error))


def read_queue(path: Path):
    with path.open("rb") as stream:
        data = stream.read(4194305)
    if len(data) > 4194304:
        raise ValueError("Плейлист больше 4 МБ")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1251")
    items = []
    skipped = 0
    title = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#EXT-X-"):
            return [MediaItem.from_source(str(path))], 0
        if line.startswith("#EXTINF:"):
            title = line.partition(",")[2].strip()
        if not line or line.startswith("#"):
            continue
        try:
            source = line if urlsplit(line).scheme else str(path.parent / line)
            item = MediaItem.from_source(source)
            items.append(MediaItem(item.source, title or item.title))
        except (ValueError, OSError, RuntimeError):
            skipped += 1
        title = ""
    return items, skipped


def write_queue(path, items):
    lines = ["#EXTM3U"]
    skipped = 0
    for item in items:
        if (
            not rememberable(item.source)
            or len(item.source.splitlines()) != 1
            or item.source.rstrip() != item.source
        ):
            skipped += 1
            continue
        title = " ".join(item.title.splitlines())
        lines.extend([f"#EXTINF:-1,{title}", item.source])
    if len(lines) == 1:
        raise ValueError("Нет записей для экспорта без приватных ссылок")
    data = ("\n".join(lines) + "\n").encode()
    out = QSaveFile(str(path))
    if (
        not out.open(QIODevice.WriteOnly)
        or out.write(data) != len(data)
        or not out.commit()
    ):
        raise OSError(out.errorString())
    return skipped


def season_items(path: Path):
    key = episode(path.name)
    if not key:
        raise ValueError("Выберите серию с номером, например S01E02 или 1x02")
    found = {key[2]: path}
    for candidate in sorted(path.parent.iterdir()):
        if candidate.suffix.lower() not in VIDEO:
            continue
        parts = episode(candidate.name)
        if parts and parts[:2] == key[:2] and candidate.is_file():
            found.setdefault(parts[2], candidate)
    return [MediaItem.from_source(str(found[n])) for n in sorted(found)]
