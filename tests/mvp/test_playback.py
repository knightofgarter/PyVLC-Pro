import os
import wave

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings, QEventLoop, QTimer
from PySide6.QtTest import QTest
from pyvlc_pro.core.engine import PlaybackEngine
from pyvlc_pro.core.settings import Settings
from pyvlc_pro.core.episodes import nearby


def test_episodes(tmp_path):
    from pyvlc_pro.core.episodes import successor

    assert successor("Show.S01E02") == ("show", 1, 3)
    for name in [
        "MobLand 01x02 - release.mkv",
        "Other 01x02.mp4",
        "MobLand 02x02.mkv",
        "MobLand 01x02.srt",
    ]:
        (tmp_path / name).touch()
    assert nearby(tmp_path / "MobLand 01x01.mkv").title == "MobLand 01x02 - release.mkv"
    assert nearby(tmp_path / "MobLand 01x03.mkv") is None


def wait_until(predicate):
    for _ in range(200):
        if predicate():
            return
        loop = QEventLoop()
        QTimer.singleShot(20, loop.quit)
        loop.exec()
    raise AssertionError("Playback timeout")


def test_manual_next_in_mounted_folder(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    player = PlaybackEngine(
        app, Settings(QSettings(str(tmp_path / "test.ini"), QSettings.Format.IniFormat))
    )
    first, second = [tmp_path / f"Show.S01E0{i}.mkv" for i in (1, 2)]
    first.touch()
    second.touch()
    player.queue.add(str(first))
    player._active = player.queue.current
    played = []
    monkeypatch.setattr(player, "play_index", played.append)
    player.advance(1)
    wait_until(lambda: played)
    assert played == [1]
    assert player.queue.current.source == str(second.resolve())


def test_resume_and_finish(tmp_path):
    app = QApplication.instance() or QApplication([])
    settings = Settings(
        QSettings(str(tmp_path / "test.ini"), QSettings.Format.IniFormat)
    )
    first = tmp_path / "Show.S01E01.mkv"
    second = tmp_path / "Show.S01E02.mkv"
    # FFmpeg probes the WAV contents independently of the episode filename.
    for path in [first, second]:
        with wave.open(str(path), "wb") as stream:
            stream.setparams((1, 2, 16000, 0, "NONE", ""))
            stream.writeframes(bytes(160000))
    engine = PlaybackEngine(app, settings)
    engine.audio.setMuted(True)
    engine.queue.add(str(first))
    engine.play_index(0)
    wait_until(lambda: engine.position() > 0)
    engine.setPosition(2500)
    engine.unload()
    assert settings.position(str(first.resolve())) >= 2400
    player = PlaybackEngine(app, settings)
    player.audio.setMuted(True)
    player.queue.add(str(first))
    player.play_index(0)
    QTest.qWait(600)
    assert player.position() >= 2400
    player.setPosition(4600)
    wait_until(lambda: player.queue.current_index == 1)
    assert player.queue.current.title == second.name
    assert settings.position(str(first.resolve())) == 0
    player.unload()


def test_preferences_persist_and_fallback(tmp_path, monkeypatch):
    import sys
    from PySide6.QtMultimedia import QMediaPlayer

    app = QApplication.instance() or QApplication([])
    path = str(tmp_path / "prefs.ini")
    settings = Settings(QSettings(path, QSettings.Format.IniFormat))
    assert (settings.backend, settings.seek_seconds, settings.volume_step) == (
        "qt",
        5,
        5,
    )
    settings.save_playback("vlc", 15, 2)
    restored = Settings(QSettings(path, QSettings.Format.IniFormat))
    assert (restored.backend, restored.seek_seconds, restored.volume_step) == (
        "vlc",
        15,
        2,
    )
    monkeypatch.setitem(sys.modules, "vlc", None)
    engine = PlaybackEngine(app, restored)
    assert isinstance(engine.backend, QMediaPlayer)
    assert engine.backend_warning
    assert restored.backend == "vlc"
    engine.deleteLater()


def test_vlc_track_ids(monkeypatch, tmp_path):
    import sys
    from unittest.mock import MagicMock

    app = QApplication.instance() or QApplication([])
    vlc = MagicMock()
    vlc.libvlc_get_version.return_value = b"3.0.21"
    monkeypatch.setitem(sys.modules, "vlc", vlc)
    settings = Settings(
        QSettings(str(tmp_path / "vlc.ini"), QSettings.Format.IniFormat)
    )
    settings.save_playback("vlc", 10, 3)
    engine = PlaybackEngine(app, settings)
    player = vlc.Instance.return_value.media_player_new.return_value
    player.get_state.return_value = vlc.State.Playing
    player.get_length.return_value = 12000
    player.get_time.return_value = 300
    player.audio_get_track_description.return_value = [(-1, b"Off"), (7, b"English")]
    player.video_get_spu_description.return_value = [(42, b"Russian")]
    engine.backend.poll()
    assert engine.duration() == 12000
    assert len(engine.audioTracks()) == 1
    engine.setActiveAudioTrack(0)
    player.audio_set_track.assert_called_with(7)
    engine.setActiveSubtitleTrack(0)
    player.video_set_spu.assert_called_with(42)
    engine.setActiveSubtitleTrack(-1)
    player.video_set_spu.assert_called_with(-1)
    engine.deleteLater()
