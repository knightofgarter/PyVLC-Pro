import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QSettings, QUrl
from PySide6.QtWidgets import QApplication
from pyvlc_pro.core.settings import Settings
from pyvlc_pro.core.engine import PlaybackEngine
from pyvlc_pro.ui.controls import PlaybackBar
from pyvlc_pro.ui.preview import Preview
from unittest.mock import Mock


def test_private_history(tmp_path):
    settings = Settings(QSettings(str(tmp_path / "history.ini"), QSettings.IniFormat))
    for x in range(35):
        settings.record(str(x))
    settings.record("10")
    settings.record("https://name:secret@host/movie")
    settings.record("https://host/movie?token=secret")
    assert len(settings.history) == 30
    assert settings.history[:2] == ["10", "34"]
    assert settings.history.count("10") == 1
    settings.clear_history()
    assert not settings.history


def test_loop_and_sleep(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    engine = PlaybackEngine(
        app, Settings(QSettings(str(tmp_path / "loop.ini"), QSettings.IniFormat))
    )
    for name in ("isPlaying", "isSeekable"):
        monkeypatch.setattr(engine, name, lambda: True)
    monkeypatch.setattr(engine, "position", Mock(side_effect=[1000, 1200, 2000]))
    monkeypatch.setattr(engine, "setPosition", Mock())
    monkeypatch.setattr(engine, "pause", Mock())
    assert engine.mark(False)
    assert not engine.mark(True)
    assert engine.mark(True)
    engine._loop(2100)
    assert engine.setPosition.call_count == 2
    engine.setPosition.assert_called_with(1000)
    engine.sleep_timer.start(0)
    app.processEvents()
    engine.pause.assert_called_once()
    engine.stop()
    assert engine.loop_end is None
    engine.deleteLater()


def test_remote_preview_never_starts_decoder(tmp_path):
    app = QApplication.instance() or QApplication([])
    engine = PlaybackEngine(
        app, Settings(QSettings(str(tmp_path / "preview.ini"), QSettings.IniFormat))
    )
    bar = PlaybackBar(None, engine)
    preview = Preview(bar, engine)
    engine.source = lambda: QUrl("https://example.org/video?token=private")
    preview.show_at(65000, 50)
    assert preview.time.text() == "01:05"
    assert not preview.delay.isActive()
    preview.reset()
    assert not preview.popup.isVisible()
    bar.deleteLater()
    engine.deleteLater()
