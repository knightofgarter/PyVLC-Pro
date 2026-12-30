"""Route macOS MediaPlayer events onto the Qt GUI thread."""

import ctypes as c
import sys
from PySide6.QtCore import QObject, Signal, Qt, QTimer
from PySide6.QtMultimedia import QMediaPlayer

Callback = c.CFUNCTYPE(None, c.c_int, c.c_double)


class Remote(QObject):
    command = Signal(int, float)

    def __init__(self, window):
        super().__init__(window)
        self.player = window._player
        self.window = window
        self.active = False
        self.previous = None
        self.native = None
        if sys.platform != "darwin":
            return
        native = c.CDLL(
            sys._MEIPASS + "/remote.dylib" if getattr(sys, "frozen", False) else None
        )
        if not hasattr(native, "remoteStart"):
            return
        self.native = native
        native.remoteStart.argtypes = [Callback]
        native.remoteInfo.argtypes = [
            c.c_char_p,
            c.c_double,
            c.c_double,
            c.c_double,
            c.c_int,
            c.c_int,
        ]
        native.remoteStop.argtypes = []
        for func in (native.remoteStart, native.remoteInfo, native.remoteStop):
            func.restype = None
        self.callback = Callback(self.command.emit)
        self.command.connect(self.dispatch, Qt.QueuedConnection)
        self.timer = QTimer(self, interval=500)
        self.timer.timeout.connect(self.update)
        self.player.playbackStateChanged.connect(self.update)
        self.player.sourceChanged.connect(self.update)

    def dispatch(self, code, seconds):
        p = self.player
        if not self.active:
            return
        if code == 0 and not p.isPlaying():
            p.play()
        elif code == 1 and p.isPlaying():
            p.pause()
        elif code == 2:
            p.toggle()
        elif code in (3, 4) and len(p.queue) > 1:
            p.advance(1 if code == 3 else -1)
        elif code == 5 and p.isSeekable():
            p.setPosition(max(0, min(p.duration(), round(seconds * 1000))))
        elif code == 6:
            p.stop()
        self.previous = None

    def clear(self):
        if self.active:
            self.active = False
            self.native.remoteStop()
            self.previous = None

    def update(self):
        p = self.player
        if (
            p.source().isEmpty()
            or p.playbackState() == QMediaPlayer.PlaybackState.StoppedState
        ):
            self.clear()
            self.timer.stop()
            return
        if not self.active:
            self.timer.start()
            self.native.remoteStart(self.callback)
            self.active = True
        title = self.window.windowTitle().removesuffix(" — PyVLC Pro")
        position = p.position() / 1000
        rate = p.playbackRate() if p.isPlaying() else 0
        state = (title, p.duration(), rate, p.isSeekable(), len(p.queue) > 1)
        if self.previous == state and abs(position - self.last_position) < (
            5 if rate else 0.01
        ):
            return
        self.previous = state
        self.last_position = position
        self.native.remoteInfo(
            title.encode(),
            position,
            p.duration() / 1000,
            rate,
            p.isSeekable(),
            len(p.queue) > 1,
        )
