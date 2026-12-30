"""Shared transport controls for embedded and floating playback."""

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QWidget,
    QStyle,
)
from .theme import GLASS_STYLESHEET


def format_time(milliseconds: int) -> str:
    """Format a non-negative millisecond duration as H:MM:SS or MM:SS."""
    total_seconds = max(0, milliseconds) // 1000
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


class PlaybackBar(QFrame):
    def __init__(
        self, parent: QWidget, player: QMediaPlayer, *, floating: bool = False
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        if floating:
            self.setWindowFlags(
                Qt.WindowType.Tool
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.NoDropShadowWindowHint
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setObjectName("fullscreenControlOverlay")
            self.setFixedHeight(92)
            self.setStyleSheet(GLASS_STYLESHEET)
        else:
            self.setObjectName("controlOverlay")
            self.setFixedHeight(76)
            self.setMinimumWidth(420)
            self.setMaximumWidth(760)
        self.position = QSlider(Qt.Orientation.Horizontal, self)
        self.position.setRange(0, 0)
        self.position.sliderReleased.connect(
            lambda: player.setPosition(self.position.value())
        )
        self.time_label = QLabel("00:00 / 00:00", self)
        self.play_button = QPushButton("▶", self)
        self.play_button.setToolTip("Воспроизвести / пауза (Пробел)")
        self.stop_button = QPushButton("■", self)
        self.stop_button.clicked.connect(player.stop)
        self.previous = QPushButton("‹", self)
        self.next_button = QPushButton("›", self)
        self.volume = QSlider(Qt.Orientation.Horizontal, self)
        self.volume.setRange(0, 100)
        self.volume.setValue(80)
        self.volume.setMaximumWidth(140)
        for button in (
            self.previous,
            self.play_button,
            self.stop_button,
            self.next_button,
        ):
            button.setFixedSize(34, 32)

        progress_layout = QHBoxLayout()
        progress_layout.setContentsMargins(4, 1, 4, 0)
        progress_layout.setSpacing(8)
        progress_layout.addWidget(self.position, 1)
        progress_layout.addWidget(self.time_label)

        controls_layout = QHBoxLayout()
        controls_layout.setContentsMargins(4, 0, 4, 2)
        controls_layout.setSpacing(5)
        controls_layout.addWidget(self.previous)
        controls_layout.addWidget(self.play_button)
        controls_layout.addWidget(self.stop_button)
        controls_layout.addWidget(self.next_button)
        self.capture = QPushButton(self)
        self.capture.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        self.capture.setFixedSize(34, 32)
        self.capture.setToolTip("Сохранить кадр в Изображения / PyVLC Pro (F8)")
        self.capture.setAccessibleName("Сохранить кадр")
        controls_layout.addWidget(self.capture)
        controls_layout.addStretch()
        volume_icon = QLabel("◖", self)
        volume_icon.setObjectName("secondaryLabel")
        controls_layout.addWidget(volume_icon)
        controls_layout.addWidget(self.volume)

        overlay_layout = QVBoxLayout(self)
        overlay_layout.setContentsMargins(12, 7, 12, 7)
        overlay_layout.setSpacing(2)
        overlay_layout.addLayout(progress_layout)
        overlay_layout.addLayout(controls_layout)

        player.positionChanged.connect(self.update_position)
        player.durationChanged.connect(self.update_duration)
        player.playbackStateChanged.connect(self.update_state)

    def set_volume(self, value: int) -> None:
        with QSignalBlocker(self.volume):
            self.volume.setValue(value)

    def update_duration(self, duration: int) -> None:
        self.position.setRange(0, max(0, duration))
        self.update_position(self.position.value())

    def update_position(self, position: int) -> None:
        if not self.position.isSliderDown():
            self.position.setValue(position)
        self.time_label.setText(
            f"{format_time(position)} / {format_time(self.position.maximum())}"
        )

    def update_state(self, state: QMediaPlayer.PlaybackState) -> None:
        self.play_button.setText(
            "Ⅱ" if state == QMediaPlayer.PlaybackState.PlayingState else "▶"
        )
