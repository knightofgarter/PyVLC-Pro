"""Isolated Launch Services smoke test. Only included in a --smoke build."""

import sys
from tempfile import TemporaryDirectory
from PySide6.QtCore import QSettings, QTimer
from pyvlc_pro.app.main.main import (
    PlayerApplication,
    configure_application,
    MainWindow,
    Remote,
)

with TemporaryDirectory() as folder:
    app = PlayerApplication(sys.argv)
    configure_application(app)
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, folder)
    QSettings().setValue("playback/backend", "vlc")
    w = MainWindow()
    w._player.set_volume(0)
    app.window = w
    r = Remote(w)
    w.show()
    app.batch.start()

    def check():
        print(
            "check",
            type(w._player.backend).__name__,
            w.windowTitle(),
            r.active,
            w._player.position(),
            flush=True,
        )
        if r.active:
            r.callback(1, 0)

    def paused():
        print("paused", w._player.playbackState(), flush=True)
        if r.active:
            r.callback(0, 0)

    QTimer.singleShot(2400, check)
    QTimer.singleShot(3200, paused)

    def second():
        import subprocess
        from pathlib import Path

        bundle = Path(app.applicationFilePath()).parents[2]
        source = Path(w._player.source().toLocalFile())
        if source.name == "chapters.mkv" and source.with_name("next.mkv").is_file():
            subprocess.Popen(
                ["open", "-a", str(bundle), str(source.with_name("next.mkv"))]
            )

    QTimer.singleShot(4000, second)
    QTimer.singleShot(5600, check)
    QTimer.singleShot(6800, w.close)
    app.exec()
