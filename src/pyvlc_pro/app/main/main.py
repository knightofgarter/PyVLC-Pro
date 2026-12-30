"""Executable entry point for the PyVLC Pro MVP."""

from __future__ import annotations

import logging
import sys
from collections.abc import Sequence

from PySide6.QtCore import QCoreApplication, QEvent, QTimer
from PySide6.QtWidgets import QApplication

from pyvlc_pro.ui.mvp_window import MainWindow
from pyvlc_pro.app.main.remote import Remote
from pyvlc_pro import __version__


class PlayerApplication(QApplication):
    def __init__(self, args):
        self.pending = []
        self.window = None
        super().__init__(args)
        self.batch = QTimer(self, singleShot=True, interval=100)
        self.batch.timeout.connect(self.flush_files)

    def event(self, event):
        if event.type() == QEvent.FileOpen and event.file():
            self.pending.append(event.file())
            if self.window is not None:
                self.batch.start()
            return True
        return super().event(event)

    def flush_files(self):
        paths, self.pending = self.pending, []
        if paths:
            self.window.open_sources(list(dict.fromkeys(paths)))
            if self.window.isMinimized():
                self.window.showNormal()
            self.window.raise_()
            self.window.activateWindow()


def configure_application(app: QApplication) -> None:
    """Configure stable application metadata used by QSettings."""
    QCoreApplication.setApplicationName("PyVLC Pro")
    QCoreApplication.setApplicationVersion(__version__)
    QCoreApplication.setOrganizationName("PyVLC Pro")
    QCoreApplication.setOrganizationDomain("pyvlc-pro.local")
    app.setQuitOnLastWindowClosed(True)


def main(argv: Sequence[str] | None = None) -> int:
    """Create the Qt application and enter its event loop."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    app = PlayerApplication(list(argv) if argv is not None else sys.argv)
    configure_application(app)
    if sys.platform == "darwin" and app.applicationFilePath().endswith(
        "/Contents/MacOS/PyVLC Pro"
    ):
        from PySide6.QtCore import QSettings
        from pathlib import Path

        settings = QSettings()
        if not settings.contains("playback/backend") and (
            getattr(sys, "frozen", False) or Path("/Applications/VLC.app").is_dir()
        ):
            settings.setValue("playback/backend", "vlc")
    window = MainWindow()
    app.window = window
    app.remote = Remote(window)
    app.aboutToQuit.connect(app.remote.clear)
    app.pending.extend(path for path in app.arguments()[1:] if not path.startswith("-"))
    app.batch.start()
    window.show()
    window.discover_servers()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
