"""Commands shared by playlist menu and network library."""

from pathlib import Path
from PySide6.QtCore import QObject, QThreadPool, Slot
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QFileDialog, QMessageBox
from ..core.playlist import MediaItem
from ..core.queue_files import Batch, write_queue


class QueueActions(QObject):
    generation = 0

    def __init__(self, window, menu):
        super().__init__(window)
        self.window = window
        self.engine = window._player
        self.queue = self.engine.queue
        self.rows = window._playlist_widget
        menu.addSeparator()
        self.load = menu.addAction("Добавить из M3U / M3U8…", self.open)
        menu.addAction("Сохранить плейлист…", self.save)
        self.season = menu.addAction("Добавить сезон текущей серии", self.local_season)
        menu.addSeparator()
        repeat = menu.addMenu("Повтор")
        group = QActionGroup(repeat)
        for mode, label in (
            ("off", "Выключен"),
            ("one", "Один файл"),
            ("all", "Вся очередь"),
        ):
            action = repeat.addAction(label)
            group.addAction(action)
            action.setCheckable(True)
            action.setChecked(mode == self.engine.repeat)
            action.triggered.connect(lambda checked=False, m=mode: self.set_repeat(m))
        shuffle = menu.addAction("Случайный порядок")
        shuffle.setCheckable(True)
        shuffle.setChecked(self.engine.shuffle)
        shuffle.toggled.connect(self.set_shuffle)
        self.strict = menu.addAction("Только файлы очереди")
        self.strict.setCheckable(True)
        self.strict.toggled.connect(self.set_order)
        menu.aboutToShow.connect(self.sync)
        menu.addSeparator()
        menu.addAction("Переместить левее", lambda: self.move(-1))
        menu.addAction("Переместить правее", lambda: self.move(1))

    def sync(self):
        self.strict.setChecked(self.queue.ordered)

    def set_order(self, on):
        self.queue.ordered = on
        self.window._save_playlist()

    def set_repeat(self, mode):
        self.engine.repeat = mode
        self.engine.settings.store.setValue("queue/repeat", mode)

    def set_shuffle(self, on):
        self.engine.shuffle = on
        self.queue.reset_shuffle()
        self.engine.settings.store.setValue("queue/shuffle", int(on))

    def move(self, delta):
        row = self.rows.currentRow()
        target = row + delta
        if row >= 0 and 0 <= target < len(self.queue):
            self.queue.move(row, target)
            self.rows.insertItem(target, self.rows.takeItem(row))
            self.rows.setCurrentRow(target)
            self.window._save_playlist()

    def open(self):
        path, _ = QFileDialog.getOpenFileName(
            self.window, "Добавить плейлист", "", "Плейлисты (*.m3u *.m3u8)"
        )
        if path:
            self.start(Path(path), False)

    def local_season(self):
        item = self.queue.current
        if not item or item.is_url:
            self.window._show_hud("Откройте серию из папки или выберите сезон в DLNA")
            return
        self.start(Path(item.source), True)

    def start(self, path, season):
        self.generation += 1
        self.load.setEnabled(False)
        self.season.setEnabled(False)
        self.group = season
        task = Batch(path, season, self.generation)
        task.result.ready.connect(self.finished)
        QThreadPool.globalInstance().start(task)

    def cancel(self):
        self.generation += 1
        self.load.setEnabled(True)
        self.season.setEnabled(True)

    @Slot(int, object, int, str)
    def finished(self, generation, items, skipped, error):
        if generation != self.generation:
            return
        self.cancel()
        if error or not items:
            QMessageBox.warning(
                self.window, "Плейлист", error or "Нет доступных записей"
            )
            return
        self.append(items, self.group, skipped)

    def network_season(self, entries):
        self.append([MediaItem(entry.url, entry.title) for entry in entries], True)

    def append(self, items, group, skipped=0):
        before = len(self.queue)
        self.queue.extend(items, group)
        self.rows.clear()
        self.rows.addItems([i.title for i in self.queue])
        self.rows.setCurrentRow(self.queue.current_index)
        self.window._save_playlist()
        self.window.set_playlist_visible(True)
        self.window._show_hud(
            f"Добавлено: {len(self.queue)-before} · Пропущено: {skipped}"
        )

    def save(self):
        if not self.queue:
            self.window._show_hud("Очередь пуста")
            return
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            "Сохранить плейлист",
            "Playlist.m3u8",
            "Плейлисты (*.m3u8 *.m3u)",
        )
        if not path:
            return
        try:
            skipped = write_queue(Path(path), self.queue)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self.window, "Плейлист", str(error))
            return
        self.window._show_hud(
            f"Сохранено: {len(self.queue)-skipped} · Пропущено: {skipped}"
        )
