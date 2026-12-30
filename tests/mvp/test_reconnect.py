import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from PySide6.QtMultimedia import QMediaPlayer
from pyvlc_pro.core.settings import Settings
from pyvlc_pro.core.engine import PlaybackEngine
from pyvlc_pro.core.playlist import MediaItem


def test_retries_are_bounded_and_cancelled(tmp_path):
    app = QApplication.instance() or QApplication([])
    settings = Settings(QSettings(str(tmp_path / "test.ini"), QSettings.IniFormat))
    engine = PlaybackEngine(app, settings)
    engine._active = MediaItem("http://nas/test.mkv", "test")
    engine._last_good = 23000
    errors = []
    engine.playback_error.connect(lambda _, message: errors.append(message))
    for seconds in (1, 2, 4):
        engine._failed(QMediaPlayer.Error.NetworkError, "offline")
        assert engine._retry.interval() == seconds * 1000
        assert settings.position(engine._active.source) == 23000
        engine._retry.stop()
    engine._failed(QMediaPlayer.Error.NetworkError, "offline")
    assert errors == ["offline"]
    engine.stop()
    engine._failed(QMediaPlayer.Error.NetworkError, "offline")
    assert engine._retry.isActive()
    engine.unload()
    assert not engine._retry.isActive()
    engine.deleteLater()
