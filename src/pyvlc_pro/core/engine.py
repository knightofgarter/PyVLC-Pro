"""Playback and queue commands without widget dependencies."""

from pathlib import Path
from PySide6.QtCore import QObject, QUrl, Signal, QTimer, QThreadPool, Slot
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from .playlist import Playlist, MediaItem
from .episodes import Lookup, episode, successor
from .settings import Settings


class PlaybackEngine(QObject):
    """Queue controller with a Qt-compatible playback backend."""

    # Only expose operations shared by both adapters, never backend internals.
    _api = frozenset("""
        setVideoOutput setAudioOutput source setSource sourceChanged
        play pause isPlaying playbackState playbackStateChanged
        mediaStatus mediaStatusChanged errorOccurred
        duration durationChanged position setPosition positionChanged
        isSeekable seekableChanged playbackRate setPlaybackRate
        metaData metaDataChanged tracksChanged audioTracks subtitleTracks
        activeAudioTrack setActiveAudioTrack activeSubtitleTrack setActiveSubtitleTrack
        """.split())

    backend_warning = ""

    def _create_backend(self):
        if self.settings.backend == "vlc":
            try:
                from .vlc_backend import VlcBackend

                return VlcBackend(self)
            except (ImportError, OSError, RuntimeError, AttributeError):
                self.backend_warning = (
                    "libVLC 3 недоступен. Используется Qt Multimedia."
                )
        return QMediaPlayer(self)

    def __getattr__(self, name: str):
        backend = self.__dict__.get("backend")
        if backend is None or name not in self._api:
            raise AttributeError(name)
        return getattr(backend, name)

    selected = Signal(int, str)
    appended = Signal(str)
    volume_percent_changed = Signal(int)
    reconnecting = Signal(str)
    playback_error = Signal(object, str)

    def __init__(
        self, parent: QObject | None = None, settings: Settings | None = None
    ) -> None:
        super().__init__(parent)
        self.settings = settings or Settings()
        self.backend = self._create_backend()
        self.loop_start = self.loop_end = None
        self.positionChanged.connect(self._loop)
        self.sleep_timer = QTimer(self, singleShot=True)
        self.sleep_timer.timeout.connect(self._sleep)
        self._recorded = False
        self._active: MediaItem | None = None
        self._pending = 0
        self._generation = 0
        self._retry = QTimer(self, singleShot=True)
        self._retry.timeout.connect(self._reopen)
        self._attempt = 0
        self._last_good = 0
        self._stable = QTimer(self, singleShot=True, interval=15000)
        self._stable.timeout.connect(self._reset_attempts)
        self.errorOccurred.connect(self._failed)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.checkpoint)
        self._timer.start(5000)
        self.seekableChanged.connect(self._resume)
        self.durationChanged.connect(self._resume)
        self.playbackStateChanged.connect(self._state)
        self.queue = Playlist()
        self.repeat = self.settings.text("queue/repeat", "off")
        self.shuffle = bool(self.settings.integer("queue/shuffle", 0))
        self.audio = QAudioOutput(self)
        self.setAudioOutput(self.audio)
        self.mediaStatusChanged.connect(self._status_changed)

    def _state(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlaybackState.PausedState:
            self.checkpoint()
        self._resume()

    def _sleep(self):
        self._cancel_retry()
        self._generation += 1
        if self.isPlaying():
            self.pause()

    def clear_loop(self):
        self.loop_start = self.loop_end = None

    def mark(self, end: bool) -> bool:
        if not self.isSeekable():
            return False
        point = self.position()
        if not end:
            self.loop_start, self.loop_end = point, None
        elif self.loop_start is not None and point >= self.loop_start + 500:
            self.loop_end = point
            self.setPosition(self.loop_start)
        else:
            return False
        return True

    def _loop(self, position):
        if (
            self._active
            and self._active.is_url
            and self.isPlaying()
            and position > 0
            and not self._pending
            and not self._retry.isActive()
        ):
            if self.isSeekable() and self.duration() > 0:
                self._last_good = position
            if self._attempt and not self._stable.isActive():
                self._stable.start()
        if self.isPlaying() and position > 0 and self._active and not self._recorded:
            self.settings.record(self._active.source)
            self._recorded = True
        if self.loop_end is not None and position >= self.loop_end and self.isPlaying():
            self.setPosition(self.loop_start)

    def step_frame(self, direction):
        from PySide6.QtMultimedia import QMediaMetaData

        if not self.isSeekable():
            return False
        if isinstance(self.backend, QMediaPlayer):
            fps = self.metaData().value(QMediaMetaData.Key.VideoFrameRate)
        else:
            return self.backend.step_frame(direction)
        if not fps or fps <= 0:
            return False
        self.pause()
        self.seek_by(round(direction * 1000 / fps))
        return True

    def chapters(self):
        if isinstance(self.backend, QMediaPlayer) or self.source().isEmpty():
            return 0, -1
        return self.backend.chapters()

    def select_chapter(self, index):
        if 0 <= index < self.chapters()[0]:
            self.clear_loop()
            self.backend.select_chapter(index)

    def checkpoint(self) -> None:
        if (
            self._active
            and not self._pending
            and self.isSeekable()
            and self.duration() > 0
            and self.position() > 0
            and self.mediaStatus() != QMediaPlayer.MediaStatus.EndOfMedia
        ):
            self.settings.save_position(self._active.source, self.position())

    def _prepare_stop(self) -> None:
        self._cancel_retry()
        self.clear_loop()
        self.checkpoint()
        self._generation += 1

    def stop(self) -> None:
        self._prepare_stop()
        self.backend.stop()

    def _reset_attempts(self):
        self._attempt = 0

    def _cancel_retry(self):
        self._retry.stop()
        self._stable.stop()
        self._reset_attempts()
        self._last_good = 0

    def _failed(self, error, message):
        if self._retry.isActive():
            return
        self._stable.stop()
        if (
            not self._active
            or not self._active.is_url
            or self._attempt >= 3
            or error
            in (QMediaPlayer.Error.FormatError, QMediaPlayer.Error.AccessDeniedError)
        ):
            self.playback_error.emit(error, message)
            return
        if self._last_good:
            self.settings.save_position(self._active.source, self._last_good)
        self._generation += 1
        self._attempt += 1
        self._retry.start(1000 * 2 ** (self._attempt - 1))
        self.reconnecting.emit(f"Восстановление соединения · {self._attempt}/3")

    def _reopen(self):
        if self._active and self._active.is_url:
            self._pending = self._last_good or self.settings.position(
                self._active.source
            )
            self.setSource(QUrl())
            self.setSource(QUrl(self._active.source))
            self.play()
            self._resume()

    def _resume(self) -> None:
        if self._pending:
            QTimer.singleShot(0, self._apply_resume)

    def _apply_resume(self) -> None:
        if (
            self._pending
            and self.isPlaying()
            and self.isSeekable()
            and self.duration() > 0
            and self.mediaStatus()
            in (
                QMediaPlayer.MediaStatus.LoadedMedia,
                QMediaPlayer.MediaStatus.BufferedMedia,
                QMediaPlayer.MediaStatus.BufferingMedia,
            )
        ):
            target, self._pending = self._pending, 0
            if target < self.duration():
                self.setPosition(target)

    def _status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status != QMediaPlayer.MediaStatus.EndOfMedia:
            self._resume()
            return
        if self.loop_end is not None:
            self.play()
            self.setPosition(self.loop_start)
            return
        item = self._active
        if not item:
            return
        if self._retry.isActive():
            return
        if item.is_url and self._last_good and self.duration() - self._last_good > 5000:
            self._failed(
                QMediaPlayer.Error.NetworkError,
                "Сетевой файл оборвался до конца воспроизведения",
            )
            return
        self.settings.save_position(item.source, 0)
        self._pending = 0
        self._generation += 1
        generation = self._generation
        QTimer.singleShot(0, lambda: self._continue(generation, item))

    def _continue(self, generation: int, item: MediaItem) -> None:
        if (
            generation != self._generation
            or self.mediaStatus() != QMediaPlayer.MediaStatus.EndOfMedia
        ):
            return
        if self.repeat == "one":
            self.play_index(self.queue.current_index)
            return
        if self.shuffle:
            index = self.queue.shuffled(wrap=self.repeat == "all")
            if index is not None:
                self.play_index(index)
            return
        self._next_episode(generation, item, manual=False)

    def _next_episode(self, generation, item, *, manual):
        target = (
            None
            if self.queue.ordered or (self.repeat == "all" and not manual)
            else successor(item.title)
        )
        if target:
            for index, candidate in enumerate(self.queue):
                if (
                    candidate.source.rpartition("/")[0]
                    == item.source.rpartition("/")[0]
                    and episode(candidate.title) == target
                ):
                    self.play_index(index)
                    return
            if not item.is_url:
                task = Lookup(Path(item.source), generation)
                task.result.ready.connect(self._manual_found if manual else self._found)
                QThreadPool.globalInstance().start(task)
                return
        if manual:
            self._manual_found(generation, None)
        else:
            self._found(generation, None)

    @Slot(int, object)
    def _manual_found(self, generation, item):
        if generation != self._generation:
            return
        if item and not self.queue.ordered:
            self._play_found(item)
        elif len(self.queue) > 1:
            self._step(1)

    @Slot(int, object)
    def _found(self, generation: int, item: MediaItem | None) -> None:
        if (
            generation != self._generation
            or self.mediaStatus() != QMediaPlayer.MediaStatus.EndOfMedia
        ):
            return
        if item and not self.queue.ordered:
            self._play_found(item)
        elif self.queue.current_index + 1 < len(self.queue) or self.repeat == "all":
            self._step(1)

    def _play_found(self, item):
        index, added = self.queue.add_item(item)
        if added:
            self.appended.emit(item.title)
        self.play_index(index)

    def play_index(self, index: int) -> None:
        if not 0 <= index < len(self.queue):
            return
        self.checkpoint()
        self._cancel_retry()
        self.clear_loop()
        self._recorded = False
        self._generation += 1
        self._active = None
        self._pending = 0
        item = self.queue.select(index)
        self.setSource(
            QUrl(item.source) if item.is_url else QUrl.fromLocalFile(item.source)
        )
        self._active = item
        self._pending = self.settings.position(item.source)
        self.selected.emit(index, item.title)
        self.play()
        self._resume()

    def advance(self, step: int) -> None:
        if self.shuffle:
            index = self.queue.shuffled(back=step < 0, wrap=True)
            if index is not None:
                self.play_index(index)
            return
        if (
            step == 1
            and self._active
            and self._active == self.queue.current
            and not self.queue.ordered
            and successor(self._active.title)
        ):
            self._generation += 1
            self._next_episode(self._generation, self._active, manual=True)
            return
        self._step(step)

    def _step(self, step):
        if self.queue:
            self.play_index((self.queue.current_index + step) % len(self.queue))

    def toggle(self) -> bool:
        """Return False when the caller needs to supply a source."""
        if self._retry.isActive():
            self._retry.stop()
            self._reopen()
            return True
        if self.isPlaying():
            self.pause()
        elif not self.source().isEmpty():
            self.play()
        elif self.queue.current:
            self.play_index(self.queue.current_index)
        else:
            return False
        return True

    def unload(self) -> None:
        self._prepare_stop()
        # Both adapters stop playback when clearing the source. A separate
        # stop during an outstanding seek can deadlock Qt 6.9 on macOS.
        self._active = None
        self._pending = 0
        self.setSource(QUrl())

    def remove(self, index: int) -> None:
        if index == self.queue.current_index:
            self.unload()
        self.queue.remove(index)

    def seek_by(self, delta: int) -> int | None:
        if not self.isSeekable():
            return None
        start = self.position()
        target = max(0, start + delta)
        if self.duration() > 0:
            target = min(target, self.duration())
        self.setPosition(target)
        if self._active and self._active.is_url:
            self._last_good = target
        return target - start

    @property
    def volume_percent(self) -> int:
        return round(self.audio.volume() * 100)

    def set_volume(self, value: int) -> None:
        value = max(0, min(100, value))
        self.audio.setVolume(value / 100)
        if value:
            self.audio.setMuted(False)
        self.volume_percent_changed.emit(value)

    def toggle_mute(self) -> bool:
        self.audio.setMuted(not self.audio.isMuted())
        return self.audio.isMuted()
