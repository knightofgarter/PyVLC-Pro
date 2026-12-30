"""Typed storage using the original application settings keys."""

from hashlib import sha256
from urllib.parse import urlsplit
from PySide6.QtCore import QByteArray, QSettings
from .playlist import Playlist


def rememberable(source: str) -> bool:
    try:
        url = urlsplit(source)
        return not url.scheme or (
            url.username is None and not url.query and not url.fragment
        )
    except ValueError:
        return False


class Settings:
    @property
    def history(self) -> list[str]:
        raw = self.store.value("playback/history", [])
        if isinstance(raw, str):
            raw = [raw]
        if not isinstance(raw, list):
            return []
        return [s for s in raw if isinstance(s, str) and s and rememberable(s)][:30]

    def record(self, source: str) -> None:
        if rememberable(source):
            previous = [s for s in self.history if s != source]
            self.store.setValue("playback/history", [source, *previous[:29]])

    def clear_history(self) -> None:
        self.store.remove("playback/history")

    @property
    def backend(self) -> str:
        return "vlc" if self.text("playback/backend") == "vlc" else "qt"

    @property
    def seek_seconds(self) -> int:
        return max(1, min(120, self.integer("playback/seek", 5)))

    @property
    def volume_step(self) -> int:
        return max(1, min(25, self.integer("playback/volume_step", 5)))

    def save_playback(self, backend: str, seek: int, volume: int) -> None:
        self.store.setValue("playback/backend", backend)
        self.store.setValue("playback/seek", seek)
        self.store.setValue("playback/volume_step", volume)
        self.store.sync()

    def resume_key(self, source: str) -> str:
        return "resume/" + sha256(source.encode()).hexdigest()

    def position(self, source: str) -> int:
        return max(0, self.integer(self.resume_key(source), 0))

    def save_position(self, source: str, position: int) -> None:
        key = self.resume_key(source)
        if position > 0:
            self.store.setValue(key, position)
        else:
            self.store.remove(key)

    def __init__(self, store: QSettings | None = None) -> None:
        self.store = store if store is not None else QSettings()
        if not rememberable(self.text("last_network_url")):
            self.store.remove("last_network_url")

    def save_directory(self, key: str, path: str) -> None:
        self.store.setValue(key, path)

    def show_playlist(self, visible: bool) -> None:
        self.store.setValue("playlist_visible", visible)

    def text(self, key: str, default: str = "") -> str:
        value = self.store.value(key, default)
        return value if isinstance(value, str) else default

    def integer(self, key: str, default: int) -> int:
        try:
            return int(str(self.store.value(key, default)))
        except ValueError:
            return default

    @property
    def volume(self) -> int:
        return max(0, min(100, self.integer("volume", 80)))

    @property
    def playlist_visible(self) -> bool:
        return str(self.store.value("playlist_visible", True)).lower() not in (
            "false",
            "0",
        )

    @property
    def geometry(self) -> QByteArray:
        value = self.store.value("window_geometry")
        return value if isinstance(value, QByteArray) else QByteArray()

    def remember_url(self, url: str) -> None:
        self.store.setValue("last_network_url", url if rememberable(url) else "")

    def restore(self, queue: Playlist) -> list[str]:
        raw = self.store.value("playlist_sources", [])
        entries = raw if isinstance(raw, list) else [raw]
        skipped = queue.restore(
            [s for s in entries if isinstance(s, str)],
            self.integer("playlist_current_index", 0),
        )
        queue.ordered = bool(self.integer("queue/ordered", 0))
        titles = self.store.value("queue/titles", [])
        if isinstance(titles, list) and len(titles) == len(entries):
            queue.restore_titles(
                {s: t for s, t in zip(entries, titles) if isinstance(s, str)}
            )
        return skipped

    def save_queue(self, queue: Playlist) -> None:
        sources = [s for s in queue.sources if rememberable(s)]
        current = queue.current
        index = (
            sources.index(current.source)
            if current and current.source in sources
            else 0
        )
        self.store.setValue("playlist_sources", sources)
        self.store.setValue("queue/ordered", int(queue.ordered))
        self.store.setValue(
            "queue/titles", [i.title for i in queue if rememberable(i.source)]
        )
        self.store.setValue("playlist_current_index", index)

    def save_window(self, geometry: QByteArray, volume: int) -> None:
        self.store.setValue("window_geometry", geometry)
        self.store.setValue("volume", volume)
        self.store.sync()
