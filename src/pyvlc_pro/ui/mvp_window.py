"""Main PySide6 window for the playable MVP."""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from pathlib import Path
from typing import cast

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPropertyAnimation,
    Qt,
    QTimer,
    QThreadPool,
    QProcess,
    QUrl,
    Slot,
)
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QDragEnterEvent,
    QDropEvent,
    QKeySequence,
    QMouseEvent,
    QResizeEvent,
    QShortcut,
    QWheelEvent,
)
from PySide6.QtMultimedia import QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QSpinBox,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QInputDialog,
    QKeySequenceEdit,
    QLabel,
    QListView,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from pyvlc_pro.core.engine import PlaybackEngine
from pyvlc_pro.core.settings import Settings
from .preview import Preview
from .sound import SoundMenu
from .video import VideoMenu
from .queues import QueueActions
from pyvlc_pro.core.subtitles import Subtitles, FORMATS, FindSubtitles
from .captions import Captions
from .library import Library
from .controls import PlaybackBar
from .theme import GLASS_STYLESHEET

logger = logging.getLogger(__name__)


class VideoStage(QWidget):
    """Video canvas isolated from the native macOS video surface."""

    def __init__(self, parent: QWidget | None = None, native=False) -> None:
        super().__init__(parent)
        self.setObjectName("videoStage")
        self.setMinimumSize(480, 270)
        self.setStyleSheet("background: #000; border-radius: 14px;")
        self.setMouseTracking(True)

        self.video = QWidget(self) if native else QVideoWidget(self)
        self.video.setStyleSheet("background: #000;")
        self.video.setMouseTracking(True)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.video.setGeometry(self.rect())


class MainWindow(QMainWindow):
    """A compact local-file and URL media player."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PyVLC Pro")
        self.setMinimumSize(820, 520)
        self.setAcceptDrops(True)

        self._settings = Settings()
        self._player = PlaybackEngine(self, self._settings)
        self._playlist = self._player.queue
        self._shortcuts: list[QShortcut] = []
        self._viewing = False
        self._pip_geometry = None
        self._controls_hide_timer = QTimer(self)
        self._controls_hide_timer.setSingleShot(True)
        self._controls_hide_timer.setInterval(5000)
        self._controls_hide_timer.timeout.connect(self._hide_fullscreen_controls)

        self._stage = VideoStage(
            self, not isinstance(self._player.backend, QMediaPlayer)
        )
        self._video = self._stage.video
        self._scroll_reset = QTimer(self)
        self._scroll_reset.setSingleShot(True)
        self._scroll_reset.timeout.connect(self._reset_scroll)
        self._reset_scroll()
        self._player.sourceChanged.connect(self._reset_scroll)
        self._stage.installEventFilter(self)
        self._video.installEventFilter(self)
        self._player.setVideoOutput(self._video)
        self._track_label = QLabel("Перетащите файл сюда или откройте источник", self)
        self._track_label.setObjectName("secondaryLabel")

        self._playlist_widget = QListWidget(self)
        self._playlist_widget.setFlow(QListView.Flow.LeftToRight)
        self._playlist_widget.setWrapping(False)
        self._playlist_widget.setResizeMode(QListView.ResizeMode.Adjust)
        self._playlist_widget.setMovement(QListView.Movement.Static)
        self._playlist_widget.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._playlist_widget.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self._playlist_widget.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._playlist_widget.setFixedHeight(58)
        self._playlist_widget.itemDoubleClicked.connect(self._play_selected)

        self._compact = PlaybackBar(self, self._player)
        self._fullscreen_controls = PlaybackBar(self, self._player, floating=True)
        self._bars = (self._compact, self._fullscreen_controls)
        for bar in self._bars:
            bar.preview = Preview(bar, self._player)
            bar.previous.clicked.connect(self.play_previous)
            bar.next_button.clicked.connect(self.play_next)
            bar.play_button.clicked.connect(self.toggle_playback)
            bar.volume.valueChanged.connect(self._player.set_volume)
            self._player.volume_percent_changed.connect(bar.set_volume)
        self._build_ui()
        self._build_hud()
        self._external: Subtitles | None = None
        self._sub_generation = 0
        self._sidecars = []
        self._pending_ass = None
        self._captions = Captions(
            self, self._video, self._fullscreen_controls, self._player
        )
        self._player.sourceChanged.connect(self._clear_external)
        self._player.mediaStatusChanged.connect(self._attach_pending)
        self._apply_caption_style()
        self._install_overlay_event_filters()
        self.setStyleSheet(GLASS_STYLESHEET)
        self._build_menu()
        self._build_shortcuts()
        self._connect_player()
        self._restore_settings()
        self._restore_playlist()
        self._library = Library(self)
        self._library.play.connect(self._play_network)
        self._library.play_season.connect(self._play_network_season)
        self._library.season_requested.connect(self.queue_actions.network_season)
        self.statusBar().showMessage(self._player.backend_warning or "Готово")

    def _build_ui(self) -> None:
        self._header = QFrame(self)
        self._header.setObjectName("glassHeader")
        self._header.setFixedHeight(52)
        header_layout = QHBoxLayout(self._header)
        header_layout.setContentsMargins(12, 7, 10, 7)
        header_layout.setSpacing(8)

        brand = QLabel("PyVLC Pro", self._header)
        brand.setStyleSheet("font-size: 16px; font-weight: 600;")
        header_layout.addWidget(brand)
        header_layout.addSpacing(8)
        header_layout.addWidget(self._track_label, 1)

        open_button = QPushButton("Открыть", self._header)
        open_button.clicked.connect(self.open_files)
        network_button = QPushButton("Сеть", self._header)
        network_button.clicked.connect(self._show_library)
        header_layout.addWidget(open_button)
        header_layout.addWidget(network_button)

        self._playlist_panel = QFrame(self)
        self._playlist_panel.setObjectName("playlistPanel")
        playlist_layout = QHBoxLayout(self._playlist_panel)
        playlist_layout.setContentsMargins(10, 5, 8, 5)
        playlist_layout.setSpacing(7)
        playlist_title = QLabel("Далее", self._playlist_panel)
        playlist_title.setObjectName("secondaryLabel")
        playlist_layout.addWidget(playlist_title)
        playlist_layout.addWidget(self._playlist_widget, 1)
        remove_button = QToolButton(self._playlist_panel)
        remove_button.setText("−")
        remove_button.setToolTip("Удалить выбранное")
        remove_button.clicked.connect(self.remove_selected)
        close_playlist = QToolButton(self._playlist_panel)
        close_playlist.setText("×")
        close_playlist.setToolTip("Скрыть плейлист")
        close_playlist.clicked.connect(lambda: self.set_playlist_visible(False))
        playlist_layout.addWidget(remove_button)
        playlist_layout.addWidget(close_playlist)

        container = QWidget(self)
        container.setObjectName("root")
        self._root_layout = QVBoxLayout(container)
        self._root_layout.setContentsMargins(10, 8, 10, 8)
        self._root_layout.setSpacing(8)
        self._root_layout.addWidget(self._header)
        self._root_layout.addWidget(self._playlist_panel)
        self._root_layout.addWidget(self._stage, 1)
        self._root_layout.addWidget(
            self._compact,
            0,
            Qt.AlignmentFlag.AlignHCenter,
        )
        self.setCentralWidget(container)

    def _build_hud(self) -> None:
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self._hud = QFrame(self, flags)
        self._hud.setObjectName("hudOverlay")
        self._hud.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._hud.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._hud.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._hud.setStyleSheet(GLASS_STYLESHEET)
        hud_layout = QVBoxLayout(self._hud)
        hud_layout.setContentsMargins(0, 0, 0, 0)
        self._hud_label = QLabel("", self._hud)
        hud_layout.addWidget(self._hud_label)

        self._hud_opacity = QGraphicsOpacityEffect(self._hud)
        self._hud.setGraphicsEffect(self._hud_opacity)
        self._hud_opacity.setOpacity(0.78)
        self._hud_animation = QPropertyAnimation(self._hud_opacity, b"opacity", self)
        self._hud_animation.setDuration(450)
        self._hud_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hud_animation.finished.connect(self._finish_hud_fade)
        self._hud_timer = QTimer(self)
        self._hud_timer.setSingleShot(True)
        self._hud_timer.setInterval(2300)
        self._hud_timer.timeout.connect(self._fade_hud)
        self._hud.hide()

    def _install_overlay_event_filters(self) -> None:
        self._fullscreen_controls.setMouseTracking(True)
        self._fullscreen_controls.installEventFilter(self)
        for child in self._fullscreen_controls.findChildren(QWidget):
            child.setMouseTracking(True)
            child.installEventFilter(self)

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&Файл")
        open_action = QAction("Открыть файл…", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.open_files)
        file_menu.addAction(open_action)

        url_action = QAction("Открыть URL…", self)
        url_action.setShortcut(QKeySequence("Ctrl+L"))
        url_action.triggered.connect(self.open_url)
        file_menu.addAction(url_action)
        file_menu.addAction(
            "Медиатека DLNA…", self._show_library, QKeySequence("Ctrl+D")
        )

        network_folder_action = QAction("Открыть сетевой файл…", self)
        network_folder_action.setShortcut(QKeySequence("Ctrl+Shift+O"))
        network_folder_action.triggered.connect(self.open_network_files)
        file_menu.addAction(network_folder_action)
        if sys.platform == "darwin":
            file_menu.addAction(
                "Подключить SMB / WebDAV через Finder…", self.connect_share
            )
        self._history_menu = file_menu.addMenu("История просмотров")
        self._history_menu.aboutToShow.connect(self._history_actions)
        file_menu.addSeparator()
        prefs = file_menu.addAction(
            "Настройки…", self.preferences, QKeySequence.StandardKey.Preferences
        )
        prefs.setMenuRole(QAction.MenuRole.PreferencesRole)
        file_menu.addAction("Выход", self.close, QKeySequence.StandardKey.Quit)

        playback_menu = self.menuBar().addMenu("&Воспроизведение")
        playback_menu.addAction(
            "Воспроизвести / пауза", self.toggle_playback, QKeySequence("Space")
        )
        playback_menu.addAction(
            "Предыдущий", self.play_previous, QKeySequence("Ctrl+Left")
        )
        playback_menu.addAction("Следующий", self.play_next, QKeySequence("Ctrl+Right"))
        playback_menu.addAction("Стоп", self._player.stop, QKeySequence("Ctrl+."))
        playback_menu.addAction(
            "Предыдущий кадр", lambda: self._frame(-1), QKeySequence(",")
        )
        playback_menu.addAction(
            "Следующий кадр", lambda: self._frame(1), QKeySequence(".")
        )
        self._chapters = playback_menu.addMenu("Главы")
        self._chapters.aboutToShow.connect(self._chapter_actions)
        loop = playback_menu.addMenu("Повтор A–B")
        loop.addAction("Начало A", lambda: self._mark(False), QKeySequence("Alt+A"))
        loop.addAction("Конец B", lambda: self._mark(True), QKeySequence("Alt+B"))
        loop.addAction("Выключить", self._clear_loop, QKeySequence("Alt+C"))
        self._sleep_menu = playback_menu.addMenu("Таймер сна")
        self._sleep_menu.aboutToShow.connect(self._sleep_actions)
        self._player.sleep_timer.timeout.connect(
            lambda: self._show_hud("Таймер сна · пауза")
        )
        playback_menu.addSeparator()
        playback_menu.addAction(
            "Назад", lambda: self.seek_by(-1000 * self._settings.seek_seconds)
        )
        playback_menu.addAction(
            "Вперёд", lambda: self.seek_by(1000 * self._settings.seek_seconds)
        )

        self._audio_tracks_menu = playback_menu.addMenu("Аудиодорожка")
        self._subtitle_tracks_menu = playback_menu.addMenu("Субтитры")
        self._audio_group = QActionGroup(self)
        self._subtitle_group = QActionGroup(self)
        self._rebuild_track_menus()
        speeds = playback_menu.addMenu("Скорость")
        self._rates = (0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0)
        self._speed_group = QActionGroup(self)
        for rate in self._rates:
            action = speeds.addAction(f"{rate:g}×")
            action.setCheckable(True)
            action.setChecked(rate == 1)
            action.triggered.connect(lambda checked=False, r=rate: self._set_speed(r))
            self._speed_group.addAction(action)
        speeds.addSeparator()
        speeds.addAction("Медленнее", lambda: self._step_speed(-1), QKeySequence("["))
        speeds.addAction("Быстрее", lambda: self._step_speed(1), QKeySequence("]"))
        speeds.addAction(
            "Обычная скорость", lambda: self._set_speed(1), QKeySequence("Backspace")
        )

        self._sound_menu = SoundMenu(self, self._player, self._show_hud)
        self.menuBar().addMenu(self._sound_menu)
        self._video_menu = VideoMenu(self)
        self.menuBar().addMenu(self._video_menu)
        playlist_menu = self.menuBar().addMenu("&Плейлист")
        self._playlist_toggle_action = QAction("Показать горизонтальный плейлист", self)
        self._playlist_toggle_action.setCheckable(True)
        self._playlist_toggle_action.setChecked(True)
        self._playlist_toggle_action.setShortcut(QKeySequence("P"))
        self._playlist_toggle_action.toggled.connect(self.set_playlist_visible)
        playlist_menu.addAction(self._playlist_toggle_action)
        self.queue_actions = QueueActions(self, playlist_menu)
        playlist_menu.addSeparator()
        playlist_menu.addAction(
            "Удалить выбранное", self.remove_selected, QKeySequence.StandardKey.Delete
        )
        playlist_menu.addAction("Очистить", self.clear_playlist)

        view_menu = self.menuBar().addMenu("&Вид")
        view_menu.addAction("Полный экран", self.toggle_fullscreen, QKeySequence("F11"))

        help_menu = self.menuBar().addMenu("&Справка")
        help_menu.addAction("О программе", self.show_about)

    def _history_actions(self):
        menu = self._history_menu
        menu.clear()
        for source in self._settings.history:
            title = Path(source).name or source
            action = menu.addAction(title.replace("&", "&&"))
            action.setStatusTip(source)
            action.triggered.connect(lambda checked=False, s=source: self.add_source(s))
        if menu.isEmpty():
            menu.addAction("История пуста").setEnabled(False)
        else:
            menu.addSeparator()
            menu.addAction("Очистить историю", self._settings.clear_history)

    def _chapter_actions(self):
        self._chapters.clear()
        count, current = self._player.chapters()
        if not count:
            self._chapters.addAction("Нет доступных глав · libVLC").setEnabled(False)
        for i in range(count):
            action = self._chapters.addAction(f"Глава {i+1}")
            action.setCheckable(True)
            action.setChecked(i == current)
            action.triggered.connect(
                lambda checked=False, n=i: self._player.select_chapter(n)
            )

    def _sleep_actions(self):
        menu = self._sleep_menu
        menu.clear()
        remaining = self._player.sleep_timer.remainingTime()
        if remaining >= 0:
            menu.addAction(
                f"Отключить · осталось {(remaining+59999)//60000} мин",
                lambda: self._sleep_after(0),
            )
            menu.addSeparator()
        for minutes in (15, 30, 45, 60, 90):
            menu.addAction(
                f"Пауза через {minutes} мин",
                lambda checked=False, m=minutes: self._sleep_after(m),
            )

    def _sleep_after(self, minutes):
        if minutes:
            self._player.sleep_timer.start(minutes * 60000)
            self._show_hud(f"Пауза через {minutes} мин")
        else:
            self._player.sleep_timer.stop()
            self._show_hud("Таймер выключен")

    def _frame(self, direction):
        if not self._player.step_frame(direction):
            self._show_hud("Покадровый переход недоступен")

    def _mark(self, end):
        if self._player.mark(end):
            self._show_hud("Повтор A–B" if end else "Начало A")
        else:
            self._show_hud("Нужны перемотка и интервал A–B от 0,5 с")

    def _clear_loop(self):
        self._player.clear_loop()
        self._show_hud("Повтор выключен")

    def _build_shortcuts(self) -> None:
        shortcuts: tuple[tuple[str, Callable[[], None]], ...] = (
            ("Left", lambda: self.seek_by(-1000 * self._settings.seek_seconds)),
            ("Right", lambda: self.seek_by(1000 * self._settings.seek_seconds)),
            ("Shift+Left", lambda: self.seek_by(-30_000)),
            ("Shift+Right", lambda: self.seek_by(30_000)),
            ("Up", lambda: self.change_volume(self._settings.volume_step)),
            ("Down", lambda: self.change_volume(-self._settings.volume_step)),
            ("M", self.toggle_mute),
            ("G", lambda: self._delay_subs(self._captions.delay - 50)),
            ("H", lambda: self._delay_subs(self._captions.delay + 50)),
            ("F", self.toggle_fullscreen),
            ("Escape", self.exit_fullscreen),
        )
        for sequence, callback in shortcuts:
            shortcut = QShortcut(
                QKeySequence(self._settings.text("keys/" + sequence, sequence)), self
            )
            shortcut.setObjectName(sequence)
            shortcut.activated.connect(callback)
            self._shortcuts.append(shortcut)

    def preferences(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Настройки воспроизведения")
        form = QFormLayout(dialog)
        engine = QComboBox()
        engine.addItem("Qt Multimedia", "qt")
        engine.addItem("libVLC 3 (экспериментальный)", "vlc")
        engine.setCurrentIndex(engine.findData(self._settings.backend))
        form.addRow("После перезапуска", engine)
        current = (
            "Qt Multimedia"
            if isinstance(self._player.backend, QMediaPlayer)
            else "libVLC 3"
        )
        form.addRow(
            QLabel(self._player.backend_warning or f"Сейчас используется {current}")
        )
        seek, volume = QSpinBox(), QSpinBox()
        seek.setRange(1, 120)
        seek.setSuffix(" с")
        seek.setValue(self._settings.seek_seconds)
        volume.setRange(1, 25)
        volume.setSuffix(" %")
        volume.setValue(self._settings.volume_step)
        form.addRow("Шаг перемотки", seek)
        form.addRow("Шаг громкости", volume)
        keys = QPushButton("Клавиши управления…")
        keys.clicked.connect(lambda: self.edit_keys(dialog))
        form.addRow(keys)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec():
            self._settings.save_playback(
                engine.currentData(), seek.value(), volume.value()
            )
        dialog.deleteLater()

    def edit_keys(self, parent):
        dialog = QDialog(parent)
        dialog.setWindowTitle("Клавиши управления")
        form = QFormLayout(dialog)
        edits = {}
        labels = {
            "Left": "Назад",
            "Right": "Вперёд",
            "Shift+Left": "Назад на 30 с",
            "Shift+Right": "Вперёд на 30 с",
            "Up": "Громче",
            "Down": "Тише",
            "M": "Без звука",
            "F": "Полный экран",
            "G": "Субтитры раньше",
            "H": "Субтитры позже",
        }
        for shortcut in self._shortcuts:
            key = shortcut.objectName()
            if key in labels:
                field = QKeySequenceEdit(shortcut.key())
                field.setMaximumSequenceLength(1)
                edits[shortcut] = field
                form.addRow(labels[key], field)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Save
            | QDialogButtonBox.Cancel
            | QDialogButtonBox.RestoreDefaults
        )

        def save():
            used = {
                key.toString()
                for action in self.findChildren(QAction)
                for key in action.shortcuts()
            }
            used.add("Esc")
            for field in edits.values():
                key = field.keySequence().toString()
                if not key or key in used:
                    QMessageBox.warning(
                        dialog,
                        "Клавиши",
                        "Задайте непустые сочетания без повторов и конфликтов с меню.",
                    )
                    return
                used.add(key)
            for shortcut, field in edits.items():
                shortcut.setKey(field.keySequence())
                self._settings.store.setValue(
                    "keys/" + shortcut.objectName(), shortcut.key().toString()
                )
            dialog.accept()

        def reset():
            for shortcut, field in edits.items():
                field.setKeySequence(QKeySequence(shortcut.objectName()))

        buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(reset)
        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        dialog.exec()
        dialog.deleteLater()

    def _connect_player(self) -> None:
        self._player.selected.connect(self._on_selected)
        self._player.appended.connect(self._playlist_widget.addItem)
        self._player.playback_error.connect(self._on_error)
        self._player.reconnecting.connect(self._show_hud)
        self._player.metaDataChanged.connect(self._on_metadata_changed)
        self._player.tracksChanged.connect(self._rebuild_track_menus)

    def open_files(self) -> None:
        self._choose_files("Открыть медиа", "last_directory", str(Path.home()))

    def connect_share(self):
        value, ok = QInputDialog.getText(
            self,
            "Подключение через Finder",
            "Адрес SMB или WebDAV (HTTPS), без логина и пароля.\nПосле подключения: Файл → Открыть сетевой файл.",
            text=self._settings.text("network/share", "smb://"),
        )
        if not ok:
            return
        url = QUrl(value.strip())
        if (
            not url.isValid()
            or not url.host()
            or url.scheme() not in ("smb", "https")
            or "@" in url.authority()
            or url.hasQuery()
            or url.hasFragment()
        ):
            QMessageBox.warning(
                self,
                "Адрес сервера",
                "Введите smb://сервер/папка или https://сервер:порт/папка без данных входа.",
            )
            return
        address = bytes(url.toEncoded()).decode()
        started, _ = QProcess.startDetached("/usr/bin/open", ["-a", "Finder", address])
        if started:
            self._settings.store.setValue("network/share", address)
        else:
            QMessageBox.warning(self, "Сетевая папка", "Не удалось открыть Finder")

    def open_network_files(self) -> None:
        self._choose_files(
            "Открыть файл из подключённой сетевой папки",
            "last_network_directory",
            "/Volumes",
        )

    def _choose_files(self, title: str, key: str, default: str) -> None:
        last_directory = self._settings.text(key, default)
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            title,
            last_directory,
            "Медиафайлы (*.mp4 *.mkv *.avi *.mov *.webm *.mp3 *.flac *.wav *.ogg *.m4a);;Все файлы (*)",
        )
        if not paths:
            return
        self._settings.save_directory(key, str(Path(paths[0]).parent))
        first_index: int | None = None
        for path in paths:
            index = self.add_source(path, autoplay=False)
            if first_index is None and index is not None:
                first_index = index
        if first_index is not None:
            self._player.play_index(first_index)

    def discover_servers(self) -> None:
        self._library.restore_token()
        self._library.search()

    def _show_library(self) -> None:
        self._library.show()
        self._library.raise_()
        if not self._library.rows.count() and self._library.rows.isEnabled():
            self._library.search()

    def _play_network_season(self, entries, url: str) -> None:
        from pyvlc_pro.core.playlist import MediaItem

        self._playlist.extend([MediaItem(e.url, e.title) for e in entries], group=True)
        self._playlist_widget.clear()
        self._playlist_widget.addItems([item.title for item in self._playlist])
        self._player.play_index(self._playlist.sources.index(url))

    def _play_network(self, url: str, title: str) -> None:
        from pyvlc_pro.core.playlist import MediaItem

        index, added = self._playlist.add_item(MediaItem(url, title))
        if added:
            self._playlist_widget.addItem(title)
        self._player.play_index(index)

    def open_url(self) -> None:
        previous_url = self._settings.text("last_network_url")
        source, accepted = QInputDialog.getText(
            self,
            "Открыть сетевой поток",
            "HTTP/HTTPS/RTSP/RTMP URL:",
            text=previous_url,
        )
        if accepted and source.strip():
            if self.add_source(source, autoplay=True) is not None:
                self._settings.remember_url(source.strip())

    def add_source(self, source: str, *, autoplay: bool = True) -> int | None:
        try:
            index, added = self._playlist.add(source)
        except ValueError as error:
            QMessageBox.warning(self, "Невозможно открыть", str(error))
            return None
        if added:
            item = self._playlist.select(index)
            self._playlist_widget.addItem(item.title)
        self._playlist_widget.setCurrentRow(index)
        if autoplay:
            self._player.play_index(index)
        self._save_playlist()
        return index

    def _play_selected(self) -> None:
        self._player.play_index(self._playlist_widget.currentRow())

    def _on_selected(self, index: int, title: str) -> None:
        self._playlist_widget.setCurrentRow(index)
        self.setWindowTitle(f"{title} — PyVLC Pro")
        self._viewing = True
        self._header.hide()
        self.statusBar().hide()
        self._playlist_toggle_action.setChecked(False)
        self._playlist_panel.hide()
        self._save_playlist()

    def toggle_playback(self) -> None:
        if not self._player.toggle():
            self.open_files()

    def play_next(self) -> None:
        self._player.advance(1)

    def play_previous(self) -> None:
        self._player.advance(-1)

    def remove_selected(self) -> None:
        row = self._playlist_widget.currentRow()
        if row < 0:
            return
        was_current = row == self._playlist.current_index
        self._player.remove(row)
        self._playlist_widget.takeItem(row)
        if was_current:
            self._reset_title()
            self._playlist_widget.setCurrentRow(self._playlist.current_index)
        self._save_playlist()

    def _reset_title(self) -> None:
        self._viewing = False
        self._header.setVisible(not self.isFullScreen() and self._pip_geometry is None)
        self.statusBar().setVisible(
            not self.isFullScreen() and self._pip_geometry is None
        )
        self.setWindowTitle("PyVLC Pro")
        self._track_label.setText("Перетащите файл сюда или откройте источник")

    def clear_playlist(self) -> None:
        self.queue_actions.cancel()
        self._player.unload()
        self._playlist.clear()
        self._playlist_widget.clear()
        self._reset_title()
        self.statusBar().showMessage("Плейлист очищен")
        self._save_playlist()

    def seek_by(self, milliseconds: int) -> None:
        actual = self._player.seek_by(milliseconds)
        if actual is None:
            self.statusBar().showMessage(
                "Этот источник не поддерживает перемотку", 2000
            )
            return
        message = f"Перемотка  {actual/1000:+g} сек"
        self.statusBar().showMessage(message, 1500)
        self._show_hud(message)

    def change_volume(self, delta: int) -> None:
        previous = self._player.volume_percent
        self._player.set_volume(previous + delta)
        value = self._player.volume_percent
        self.statusBar().showMessage(f"Громкость: {value}%", 1200)
        self._show_hud(f"Громкость  {value}%   ({value-previous:+d})")

    def toggle_mute(self) -> None:
        muted = self._player.toggle_mute()
        self.statusBar().showMessage(
            "Звук выключен" if muted else f"Громкость: {self._player.volume_percent}%",
            1200,
        )
        self._show_hud(
            "Звук выключен" if muted else f"Громкость  {self._player.volume_percent}%"
        )

    def _position_hud(self) -> None:
        if not self._hud.isVisible():
            return
        if self.isFullScreen():
            origin = self.mapToGlobal(QPoint(0, 0))
            right = origin.x() + self.width()
            top = origin.y()
        else:
            origin = self._video.mapToGlobal(QPoint(0, 0))
            right = origin.x() + self._video.width()
            top = origin.y()
        self._hud.move(right - self._hud.width() - 26, top + 24)

    def _show_hud(self, text: str) -> None:
        self._hud_timer.stop()
        self._hud_animation.stop()
        self._hud_label.setText(text)
        self._hud.adjustSize()
        self._hud_opacity.setOpacity(0.78)
        self._hud.show()
        self._hud.raise_()
        self._position_hud()
        self._hud_timer.start()

    def _fade_hud(self) -> None:
        self._hud_animation.stop()
        self._hud_animation.setStartValue(self._hud_opacity.opacity())
        self._hud_animation.setEndValue(0.0)
        self._hud_animation.start()

    def _finish_hud_fade(self) -> None:
        if self._hud_opacity.opacity() <= 0.01:
            self._hud.hide()

    def toggle_playlist(self) -> None:
        self.set_playlist_visible(not self._playlist_panel.isVisible())

    def set_playlist_visible(self, visible: bool) -> None:
        self._playlist_panel.setVisible(
            visible and not self.isFullScreen() and self._pip_geometry is None
        )
        if self._playlist_toggle_action.isChecked() != visible:
            self._playlist_toggle_action.setChecked(visible)
        if not self._viewing:
            self._settings.show_playlist(visible)

    def _on_metadata_changed(self) -> None:
        metadata = self._player.metaData()
        title = metadata.stringValue(QMediaMetaData.Key.Title)
        artist = metadata.stringValue(QMediaMetaData.Key.ContributingArtist)
        album = metadata.stringValue(QMediaMetaData.Key.AlbumTitle)
        parts = [part for part in (artist, title, album) if part]
        if parts:
            label = " — ".join(parts)
            self.setWindowTitle(f"{label} — PyVLC Pro")

    @staticmethod
    def _track_name(metadata: QMediaMetaData, fallback: str) -> str:
        return (
            metadata.stringValue(QMediaMetaData.Key.Title)
            or metadata.stringValue(QMediaMetaData.Key.Language)
            or fallback
        )

    def _step_speed(self, step: int) -> None:
        index = self._rates.index(self._player.playbackRate())
        self._set_speed(self._rates[max(0, min(len(self._rates) - 1, index + step))])

    def _set_speed(self, rate: float) -> None:
        self._player.setPlaybackRate(rate)
        self._speed_group.actions()[self._rates.index(rate)].setChecked(True)
        self._show_hud(f"Скорость  {rate:g}×")

    def _clear_external(self) -> None:
        self._sub_generation += 1
        self._sidecars = []
        self._pending_ass = None
        self._captions.delay = 0
        self._external = None
        self._captions.select(None)
        self._rebuild_track_menus()
        source = self._player.source()
        if source.isLocalFile() and self._settings.integer("subs/auto", 1):
            task = FindSubtitles(Path(source.toLocalFile()), self._sub_generation)
            task.result.ready.connect(self._found_subs)
            QThreadPool.globalInstance().start(task)

    @Slot(int, object, object)
    def _found_subs(self, generation, paths, track):
        if generation != self._sub_generation or not paths:
            return
        self._sidecars = paths
        if paths[0].suffix.lower() == ".ass":
            self._load_subtitles(paths[0], automatic=True)
        elif track is not None:
            self._external = track
            self._select_subtitle(-2)
        self._rebuild_track_menus()

    def _attach_pending(self):
        if (
            self._pending_ass
            and self._player.mediaStatus() == QMediaPlayer.MediaStatus.BufferedMedia
        ):
            path, self._pending_ass = self._pending_ass, None
            if self._player.backend.attach_ass(path):
                self._captions.select(None)
                self._show_hud("ASS · исходное оформление")
            else:
                self._load_subtitles(path, automatic=True, plain=True)

    def _delay_subs(self, ms):
        ms = max(-10000, min(10000, ms))
        native = getattr(self._player.backend, "subtitle_delay", None)
        if self._captions.track:
            if native:
                native(ms)
        elif not native or not native(ms):
            self._show_hud("Выберите внешние субтитры или libVLC")
            return
        self._captions.delay = ms
        self._captions.refresh()
        self._show_hud(f"Субтитры  {ms:+d} мс")

    def _apply_caption_style(self):
        for field, default, low, high in (
            ("scale", 100, 60, 200),
            ("margin", 24, 0, 150),
            ("background", 155, 0, 255),
        ):
            setattr(
                self._captions,
                field,
                max(low, min(high, self._settings.integer("subs/" + field, default))),
            )
        self._captions.clear()
        self._captions.refresh()

    def _caption_style(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Внешние текстовые субтитры")
        form = QFormLayout(dialog)
        fields = {}
        for key, title, low, high in (
            ("scale", "Размер, %", 60, 200),
            ("margin", "Отступ снизу, пикс.", 0, 150),
            ("background", "Плотность фона", 0, 255),
        ):
            box = QSpinBox()
            box.setRange(low, high)
            box.setValue(getattr(self._captions, key))
            form.addRow(title, box)
            fields[key] = box
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec():
            for key, box in fields.items():
                self._settings.store.setValue("subs/" + key, box.value())
            self._apply_caption_style()
        dialog.deleteLater()

    def _open_subtitles(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Открыть субтитры",
            str(Path(self._player.source().toLocalFile()).parent),
            "Субтитры (*.srt *.ass *.vtt)",
        )
        if path:
            self._load_subtitles(Path(path))

    def _load_subtitles(self, path: Path, automatic=False, plain=False) -> None:
        if self._player.source().isEmpty():
            self._show_hud("Сначала откройте видео")
            return
        self._sub_generation += 1
        self._pending_ass = None
        if (
            path.suffix.lower() == ".ass"
            and not plain
            and hasattr(self._player.backend, "attach_ass")
        ):
            self._pending_ass = path
            self._attach_pending()
            return
        try:
            self._external = Subtitles(path)
        except (OSError, ValueError, IndexError, KeyError, OverflowError) as error:
            if automatic:
                return
            QMessageBox.warning(self, "Не удалось открыть субтитры", str(error))
            return
        self._select_subtitle(-2)
        self._rebuild_track_menus()

    def _select_subtitle(self, index: int) -> None:
        self._sub_generation += 1
        self._pending_ass = None
        self._captions.select(self._external if index == -2 else None)
        self._player.setActiveSubtitleTrack(max(-1, index))

    def _rebuild_track_menus(self) -> None:
        if self._captions.track and self._player.activeSubtitleTrack() >= 0:
            self._player.setActiveSubtitleTrack(-1)
        self._audio_tracks_menu.clear()
        for index, metadata in enumerate(self._player.audioTracks()):
            action = self._audio_tracks_menu.addAction(
                self._track_name(metadata, f"Дорожка {index + 1}")
            )
            action.setCheckable(True)
            action.setChecked(index == self._player.activeAudioTrack())
            action.triggered.connect(
                lambda _checked=False, track=index: self._player.setActiveAudioTrack(
                    track
                )
            )
            self._audio_group.addAction(action)
        self._audio_tracks_menu.setEnabled(bool(self._player.audioTracks()))

        self._subtitle_tracks_menu.clear()
        self._subtitle_tracks_menu.addAction(
            "Открыть файл…", self._open_subtitles, QKeySequence("Ctrl+Shift+S")
        )
        self._subtitle_tracks_menu.addSeparator()
        menu = self._subtitle_tracks_menu
        auto = menu.addAction("Искать рядом с видео при открытии")
        auto.setCheckable(True)
        auto.setChecked(bool(self._settings.integer("subs/auto", 1)))
        auto.toggled.connect(self._toggle_auto_subs)
        menu.addAction("Размер, отступ и фон…", self._caption_style)
        menu.addAction(
            "Раньше на 50 мс (G)", lambda: self._delay_subs(self._captions.delay - 50)
        )
        menu.addAction(
            "Позже на 50 мс (H)", lambda: self._delay_subs(self._captions.delay + 50)
        )
        menu.addAction("Сбросить задержку", lambda: self._delay_subs(0))
        if self._sidecars:
            files = menu.addMenu("Рядом с видео")
            for path in self._sidecars:
                files.addAction(
                    path.name.replace("&", "&&"),
                    lambda checked=False, p=path: self._load_subtitles(p),
                )
        menu.addSeparator()
        disabled_action = self._subtitle_tracks_menu.addAction("Выключены")
        disabled_action.setCheckable(True)
        disabled_action.setChecked(
            self._player.activeSubtitleTrack() < 0 and self._captions.track is None
        )
        disabled_action.triggered.connect(lambda: self._select_subtitle(-1))
        self._subtitle_group.addAction(disabled_action)
        if self._external:
            external = self._subtitle_tracks_menu.addAction(self._external.name)
            external.setCheckable(True)
            external.setChecked(self._captions.track is not None)
            external.triggered.connect(lambda: self._select_subtitle(-2))
            self._subtitle_group.addAction(external)
        for index, metadata in enumerate(self._player.subtitleTracks()):
            action = self._subtitle_tracks_menu.addAction(
                self._track_name(metadata, f"Субтитры {index + 1}")
            )
            action.setCheckable(True)
            action.setChecked(
                self._captions.track is None
                and index == self._player.activeSubtitleTrack()
            )
            action.triggered.connect(
                lambda _checked=False, track=index: self._select_subtitle(track)
            )
            self._subtitle_group.addAction(action)

    def _toggle_auto_subs(self, enabled):
        self._settings.store.setValue("subs/auto", int(enabled))
        if not enabled:
            self._sub_generation += 1
            self._pending_ass = None

    def _on_error(self, _error: QMediaPlayer.Error, message: str) -> None:
        logger.error("Media playback error: %s", message)
        self.statusBar().showMessage(f"Ошибка: {message}")
        QMessageBox.warning(self, "Ошибка воспроизведения", message)

    def toggle_pip(self):
        if self._pip_geometry is not None:
            self.exit_pip()
            return
        if self.isFullScreen():
            self.exit_fullscreen()
        self._pip_geometry = self.saveGeometry()
        self._video_menu.pip.setChecked(True)
        bounds = self.screen().availableGeometry()
        for panel in (
            self._header,
            self._playlist_panel,
            self._compact,
            self.statusBar(),
        ):
            panel.hide()
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._stage.setMinimumSize(240, 135)
        self.setMinimumSize(240, 135)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.showNormal()
        self.resize(416, 234)
        self.move(
            bounds.right() - self.width() - 20,
            bounds.bottom() - self.frameGeometry().height() - 20,
        )
        self.raise_()

    def exit_pip(self):
        geometry = self._pip_geometry
        if geometry is None:
            return
        self._pip_geometry = None
        self._video_menu.pip.setChecked(False)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, False)
        self.setMinimumSize(820, 520)
        self._stage.setMinimumSize(480, 270)
        self._root_layout.setContentsMargins(10, 8, 10, 8)
        self._header.setVisible(not self._viewing)
        self.statusBar().setVisible(not self._viewing)
        self._playlist_panel.setVisible(self._playlist_toggle_action.isChecked())
        self._compact.show()
        self.restoreGeometry(geometry)
        self.show()

    def toggle_fullscreen(self) -> None:
        if self._pip_geometry is not None:
            self.exit_pip()
            return
        if self.isFullScreen():
            self.exit_fullscreen()
            return
        self._header.hide()
        self._playlist_panel.hide()
        self.menuBar().hide()
        self.statusBar().hide()
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.setSpacing(0)
        self._compact.hide()
        self._fullscreen_controls.hide()
        self.showFullScreen()
        self.unsetCursor()
        QTimer.singleShot(0, self._position_fullscreen_controls)
        self._controls_hide_timer.start()

    def exit_fullscreen(self) -> None:
        if self._pip_geometry is not None:
            self.exit_pip()
            return
        if self.isFullScreen():
            self.showNormal()
            self._header.setVisible(not self._viewing)
            self._playlist_panel.setVisible(self._playlist_toggle_action.isChecked())
            self.menuBar().show()
            self.statusBar().setVisible(not self._viewing)
            self._root_layout.setContentsMargins(10, 8, 10, 8)
            self._root_layout.setSpacing(8)
            self._compact.show()
            self._fullscreen_controls.hide()
            self.unsetCursor()
            self._controls_hide_timer.stop()

    def _position_fullscreen_controls(self) -> None:
        if not self.isFullScreen():
            return
        origin = self.mapToGlobal(QPoint(0, 0))
        self._fullscreen_controls.setFixedWidth(self.width())
        self._fullscreen_controls.move(
            origin.x(),
            origin.y() + self.height() - self._fullscreen_controls.height(),
        )

    def _show_fullscreen_controls(self) -> None:
        if not self.isFullScreen():
            return
        self._position_fullscreen_controls()
        self._fullscreen_controls.show()
        self._fullscreen_controls.raise_()
        self.unsetCursor()
        self._controls_hide_timer.start()

    def _hide_fullscreen_controls(self) -> None:
        if self.isFullScreen():
            self._fullscreen_controls.hide()
            self.setCursor(Qt.CursorShape.BlankCursor)

    def _reset_scroll(self) -> None:
        self._scroll_axis = None
        self._scroll_x = self._scroll_y = 0
        self._scroll_pixels = None

    def _handle_scroll(self, event: QWheelEvent) -> None:
        phase = event.phase()
        if phase in (Qt.ScrollPhase.ScrollEnd, Qt.ScrollPhase.ScrollMomentum):
            self._reset_scroll()
            return
        pixels = not event.pixelDelta().isNull()
        delta = event.pixelDelta() if pixels else event.angleDelta()
        if phase == Qt.ScrollPhase.ScrollBegin or (
            not delta.isNull() and pixels != self._scroll_pixels
        ):
            self._reset_scroll()
        if delta.isNull():
            return
        self._scroll_pixels = pixels
        self._scroll_reset.start(250)
        self._scroll_x += delta.x()
        self._scroll_y += delta.y()
        if self._scroll_axis is None:
            x, y = abs(self._scroll_x), abs(self._scroll_y)
            if max(x, y) < (8 if pixels else 12):
                return
            self._scroll_axis = "x" if x > y else "y"

        horizontal = self._scroll_axis == "x"
        distance = self._scroll_x if horizontal else self._scroll_y
        # Trackpads report pixels; a conventional wheel notch is 120 units.
        threshold = (80 if horizontal else 20) if pixels else 120
        steps = int(distance / threshold)
        if not steps:
            return
        if horizontal:
            self._scroll_x -= steps * threshold
            self.seek_by(steps * self._settings.seek_seconds * 1000)
        else:
            self._scroll_y -= steps * threshold
            self.change_volume(steps * (1 if pixels else self._settings.volume_step))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        fullscreen_controls = getattr(self, "_fullscreen_controls", None)
        is_overlay_widget = (
            fullscreen_controls is not None
            and isinstance(watched, QWidget)
            and (
                watched is fullscreen_controls
                or fullscreen_controls.isAncestorOf(watched)
            )
        )
        if event.type() == QEvent.Type.MouseMove and self.isFullScreen():
            self.unsetCursor()
            self._controls_hide_timer.start()
            if is_overlay_widget:
                self._fullscreen_controls.show()
                self._fullscreen_controls.raise_()

        if watched in (self._video, self._stage):
            if event.type() == QEvent.Type.MouseButtonDblClick:
                self.toggle_fullscreen()
                return True
            if event.type() == QEvent.Type.Wheel:
                self._handle_scroll(cast(QWheelEvent, event))
                event.accept()
                return True
            if event.type() == QEvent.Type.MouseMove and self.isFullScreen():
                mouse_event = cast(QMouseEvent, event)
                cursor_position = mouse_event.position().toPoint()
                if watched is self._video:
                    cursor_position = self._video.mapTo(self._stage, cursor_position)
                if cursor_position.y() >= self._stage.height() - 140:
                    self._show_fullscreen_controls()
        return super().eventFilter(watched, event)

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            "О PyVLC Pro",
            "PyVLC Pro 1.0.0\n\nМедиаплеер на PySide6.",
        )

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        urls = event.mimeData().urls()
        self.open_sources(
            [u.toLocalFile() if u.isLocalFile() else u.toString() for u in urls]
        )
        event.acceptProposedAction()

    def open_sources(self, sources):
        captions = []
        first = None
        for source in sources:
            path = Path(source)
            if path.is_absolute() and path.suffix.lower() in FORMATS:
                captions.append(path)
            elif path.is_absolute() and path.suffix.lower() in (".m3u", ".m3u8"):
                self.queue_actions.start(path, False)
            else:
                index = self.add_source(source, autoplay=False)
                if first is None:
                    first = index
        if first is not None:
            self._player.play_index(first)
        if captions:
            self._load_subtitles(captions[0])

    def _restore_settings(self) -> None:
        if self._settings.geometry:
            self.restoreGeometry(self._settings.geometry)
        self._player.set_volume(self._settings.volume)
        self.set_playlist_visible(self._settings.playlist_visible)

    def _restore_playlist(self) -> None:
        skipped = self._settings.restore(self._playlist)
        for item in self._playlist:
            self._playlist_widget.addItem(item.title)
        if self._playlist.current is not None:
            self._playlist_widget.setCurrentRow(self._playlist.current_index)
        if skipped:
            logger.info("Skipped %d unavailable playlist entries", len(skipped))

    def _save_playlist(self) -> None:
        self._settings.save_queue(self._playlist)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_fullscreen_controls") and self.isFullScreen():
            self._position_fullscreen_controls()
        if hasattr(self, "_hud") and self._hud.isVisible():
            self._position_hud()

    def closeEvent(self, event: QCloseEvent) -> None:
        for bar in self._bars:
            bar.preview.hide()
        self.queue_actions.cancel()
        self._library.close()
        if self.isFullScreen():
            self.exit_fullscreen()
        self._save_playlist()
        self._player.unload()
        self._settings.save_window(
            self._pip_geometry or self.saveGeometry(), self._player.volume_percent
        )
        self._fullscreen_controls.close()
        self._hud.close()
        event.accept()
