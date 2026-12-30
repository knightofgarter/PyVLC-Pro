"""Small, UI-independent playlist model used by the MVP."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from collections.abc import Iterator
from urllib.parse import unquote, urlparse
from random import choice

SUPPORTED_SCHEMES = frozenset({"http", "https", "rtsp", "rtmp"})


@dataclass(frozen=True, slots=True)
class MediaItem:
    """One playable local file or network stream."""

    source: str
    title: str

    @classmethod
    def from_source(cls, source: str) -> "MediaItem":
        normalized = source.strip()
        if not normalized:
            raise ValueError("Источник медиа не может быть пустым")

        parsed = urlparse(normalized)
        if parsed.scheme:
            if parsed.scheme == "file":
                path = Path(unquote(parsed.path)).resolve()
                if not path.is_file():
                    raise ValueError(f"Файл не найден: {path}")
                return cls(str(path), path.name)
            if parsed.scheme == "smb":
                raise ValueError(
                    "SMB-ресурс сначала нужно подключить в системе, "
                    "затем открыть файл из /Volumes"
                )
            if parsed.scheme not in SUPPORTED_SCHEMES:
                raise ValueError(f"Неподдерживаемая схема URL: {parsed.scheme}")
            if not parsed.hostname:
                raise ValueError("URL не содержит адрес сервера")
            title = Path(unquote(parsed.path)).name or parsed.hostname
            return cls(normalized, title)

        path = Path(normalized).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f"Файл не найден: {path}")
        return cls(str(path), path.name)

    @property
    def is_url(self) -> bool:
        return urlparse(self.source).scheme in SUPPORTED_SCHEMES


class Playlist:
    """Ordered media collection with a current-item cursor."""

    def __init__(self) -> None:
        self._items: list[MediaItem] = []
        self._current_index = -1
        self.ordered = False
        self._played = set()
        self._history = []

    def reset_shuffle(self):
        self._played.clear()
        self._history.clear()

    def restore_titles(self, titles):
        for index, item in enumerate(self):
            title = titles.get(item.source)
            if isinstance(title, str) and title:
                self._items[index] = MediaItem(item.source, title)

    def shuffled(self, back=False, wrap=False):
        sources = self.sources
        if not self.current:
            return None
        current = self.current.source
        if back:
            while self._history:
                previous = self._history.pop()
                if previous in sources and previous != current:
                    self._played.discard(current)
                    return sources.index(previous)
            return None
        self._played.add(current)
        remaining = [s for s in sources if s not in self._played]
        if not remaining:
            if not wrap:
                return None
            self._played = {current}
            remaining = [s for s in sources if s != current] or [current]
        self._history = (self._history + [current])[-len(sources) :]
        return sources.index(choice(remaining))

    def extend(self, items, group=False):
        current = self.current
        incoming = {item.source: item for item in items}
        if not incoming:
            return
        if group:
            self._items = [item for item in self if item.source not in incoming]
        existing = set(self.sources)
        self._items.extend(
            item for key, item in incoming.items() if key not in existing
        )
        self._current_index = self.sources.index(current.source) if current else 0
        self.ordered = True

    def move(self, index, target):
        if not (0 <= index < len(self) and 0 <= target < len(self)):
            return
        current = self.current
        self._items.insert(target, self._items.pop(index))
        self._current_index = self._items.index(current)
        self.ordered = True

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> Iterator[MediaItem]:
        return iter(self._items)

    @property
    def current_index(self) -> int:
        return self._current_index

    @property
    def current(self) -> MediaItem | None:
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index]
        return None

    @property
    def sources(self) -> list[str]:
        """Return a serializable copy of playlist sources."""
        return [item.source for item in self._items]

    def add(self, source: str) -> tuple[int, bool]:
        return self.add_item(MediaItem.from_source(source))

    def add_item(self, item: MediaItem) -> tuple[int, bool]:
        for index, existing in enumerate(self._items):
            if existing.source == item.source:
                self._current_index = index
                return index, False
        self._items.append(item)
        self._current_index = len(self._items) - 1
        return self._current_index, True

    def select(self, index: int) -> MediaItem:
        if not 0 <= index < len(self._items):
            raise IndexError("Индекс плейлиста вне диапазона")
        self._current_index = index
        return self._items[index]

    def next(self) -> MediaItem | None:
        if not self._items:
            return None
        return self.select((self._current_index + 1) % len(self._items))

    def previous(self) -> MediaItem | None:
        if not self._items:
            return None
        return self.select((self._current_index - 1) % len(self._items))

    def remove(self, index: int) -> MediaItem:
        if not 0 <= index < len(self._items):
            raise IndexError("Индекс плейлиста вне диапазона")
        removed = self._items.pop(index)
        self._played.discard(removed.source)
        if not self._items:
            self.clear()
            return removed
        if self._current_index > index:
            self._current_index -= 1
        elif self._current_index == index:
            self._current_index = min(index, len(self._items) - 1)
        return removed

    def clear(self) -> None:
        self.reset_shuffle()
        self.ordered = False
        self._items.clear()
        self._current_index = -1

    def restore(self, sources: list[str], current_index: int = 0) -> list[str]:
        """Restore valid sources and return entries that could not be loaded."""
        self.clear()
        skipped: list[str] = []
        selected = None
        for original_index, source in enumerate(sources):
            try:
                index, _ = self.add(source)
                if original_index == current_index:
                    selected = index
            except (ValueError, OSError):
                skipped.append(source)
        if self._items:
            self._current_index = (
                selected
                if selected is not None
                else max(0, min(current_index, len(self._items) - 1))
            )
        return skipped
