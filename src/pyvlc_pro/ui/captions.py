from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtWidgets import QLabel, QWidget
from PySide6.QtMultimedia import QMediaPlayer
from pyvlc_pro.core.subtitles import Subtitles


class Captions(QLabel):
    """Separate, click-through surface above native video on macOS."""

    def __init__(
        self, parent: QWidget, video: QWidget, controls: QWidget, player: QMediaPlayer
    ) -> None:
        flags = Qt.WindowType
        super().__init__(
            "",
            parent,
            flags.Tool
            | flags.FramelessWindowHint
            | flags.WindowDoesNotAcceptFocus
            | flags.WindowTransparentForInput
            | flags.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.host = parent
        self.video = video
        self.controls = controls
        self.player = player
        self.track: Subtitles | None = None
        self.delay = 0
        self.scale = 100
        self.margin = 24
        self.background = 155
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.refresh)
        self.hide()

    def select(self, track: Subtitles | None) -> None:
        self.track = track
        if track:
            self.timer.start()
        else:
            self.timer.stop()
        self.refresh()

    def refresh(self) -> None:
        line = self.track.at(self.player.position() - self.delay) if self.track else ""
        if (
            not line
            or not self.video.isVisible()
            or self.host.isMinimized()
            or self.player.playbackState() == QMediaPlayer.PlaybackState.StoppedState
        ):
            self.hide()
            return
        width = int(self.video.width() * 0.88)
        if line != self.text() or width != self.width():
            size = max(18, min(42, width // 43)) * self.scale // 100
            self.setStyleSheet(
                f"color:white;background:rgba(0,0,0,{self.background});font-size:{size}px;font-weight:600;padding:4px;"
            )
            self.setText(line)
            self.setFixedSize(width, self.heightForWidth(width) + 8)
        bottom = self.video.height() - self.margin
        if self.controls.isVisible():
            bottom -= self.controls.height()
        point = self.video.mapToGlobal(
            QPoint((self.video.width() - width) // 2, max(0, bottom - self.height()))
        )
        if self.pos() != point:
            self.move(point)
        if not self.isVisible():
            self.show()
            self.raise_()
