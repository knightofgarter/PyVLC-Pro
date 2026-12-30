"""Non-blocking timeline thumbnail, independent of the playback decoder."""

from shutil import which
from PySide6.QtCore import QEvent, QObject, QPoint, QProcess, QTimer, Qt
from PySide6.QtGui import QCursor, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QStyle, QStyleOptionSlider
from .controls import format_time


class Preview(QObject):
    def __init__(self, bar, player):
        super().__init__(bar)
        self.player = player
        self.slider = bar.position
        self.slider.setMouseTracking(True)
        self.slider.installEventFilter(self)
        self.popup = QFrame(
            bar.window().parentWidget() if bar.isWindow() else bar.window(),
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus
            | Qt.WindowStaysOnTopHint,
        )
        self.popup.setAttribute(Qt.WA_ShowWithoutActivating)
        self.popup.setStyleSheet(
            "QFrame {background:rgba(24,27,34,235);color:white;border-radius:9px;}"
        )
        layout = QVBoxLayout(self.popup)
        layout.setContentsMargins(6, 6, 6, 6)
        self.image = QLabel()
        self.time = QLabel()
        for label in (self.image, self.time):
            label.setAlignment(Qt.AlignCenter)
            layout.addWidget(label)
        self.ffmpeg = which("ffmpeg")
        self.job = QProcess(self)
        self.job.finished.connect(self.finished)
        self.delay = QTimer(self, singleShot=True, interval=120)
        self.delay.timeout.connect(self.extract)
        self.limit = QTimer(self, singleShot=True, interval=4000)
        self.limit.timeout.connect(self.job.kill)
        self.cache = {}
        self.target = self.running = None
        # Native macOS video surfaces can swallow hover events after changing Spaces.
        self.hover = QTimer(self, interval=60)
        self.hover.timeout.connect(self.check_cursor)
        player.sourceChanged.connect(self.reset)
        bar.destroyed.connect(self.job.kill)

    def reset(self):
        self.hide()
        self.cache.clear()

    def hide(self):
        self.delay.stop()
        self.target = None
        self.popup.hide()
        if self.job.state() != QProcess.NotRunning:
            self.job.kill()

    def check_cursor(self):
        slider = self.slider
        point = slider.mapFromGlobal(QCursor.pos())
        if (
            not slider.isVisible()
            or not slider.rect().contains(point)
            or slider.isSliderDown()
            or not slider.maximum()
        ):
            if self.target is not None:
                self.hide()
            return
        if self.target is None or self.anchor != slider.mapToGlobal(
            QPoint(point.x(), 0)
        ):
            self.preview_x(point.x())

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Show:
            self.hover.start()
        elif event.type() == QEvent.Hide:
            self.hover.stop()
            self.hide()
        elif event.type() in (QEvent.Leave, QEvent.MouseButtonPress):
            self.hide()
        elif (
            event.type() == QEvent.MouseMove
            and not obj.isSliderDown()
            and obj.maximum()
        ):
            self.preview_x(int(event.position().x()))
        return False

    def preview_x(self, x):
        obj = self.slider
        opt = QStyleOptionSlider()
        obj.initStyleOption(opt)
        handle = obj.style().pixelMetric(QStyle.PM_SliderLength, opt, obj)
        ms = QStyle.sliderValueFromPosition(
            0,
            obj.maximum(),
            x - handle // 2,
            max(1, obj.width() - handle),
            opt.upsideDown,
        )
        self.show_at(ms, x)

    def show_at(self, ms, x):
        self.anchor = self.slider.mapToGlobal(QPoint(x, 0))
        self.time.setText(format_time(ms))
        key = (self.player.source().toLocalFile(), ms // 1000)
        if key != self.target:
            self.target = key
            self.image.hide()
            if key in self.cache:
                self.display(self.cache[key])
            elif key[0] and self.ffmpeg:
                self.delay.start()
        self.place()
        self.popup.show()
        self.popup.raise_()

    def place(self):
        self.popup.adjustSize()
        bounds = self.slider.screen().availableGeometry()
        x = min(
            bounds.right() - self.popup.width(),
            self.anchor.x() - self.popup.width() // 2,
        )
        self.popup.move(
            max(bounds.left(), x), self.anchor.y() - self.popup.height() - 6
        )

    def extract(self):
        if (
            not self.target
            or self.job.state() != QProcess.NotRunning
            or self.target in self.cache
        ):
            return
        self.running = self.target
        path, second = self.running
        self.job.start(
            self.ffmpeg,
            [
                "-nostdin",
                "-loglevel",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-ss",
                str(second),
                "-i",
                path,
                "-frames:v",
                "1",
                "-vf",
                "scale=224:126:force_original_aspect_ratio=decrease",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "pipe:1",
            ],
        )
        self.limit.start()

    def finished(self, code, status):
        self.limit.stop()
        data = self.job.readAllStandardOutput()
        if not self.target:
            return
        if self.running != self.target:
            if not self.delay.isActive():
                self.delay.start()
            return
        pix = QPixmap()
        if code == 0 and pix.loadFromData(data):
            if len(self.cache) >= 40:
                self.cache.pop(next(iter(self.cache)))
            self.cache[self.target] = pix
            self.display(pix)
            self.place()

    def display(self, pix):
        self.image.setPixmap(pix)
        self.image.show()
