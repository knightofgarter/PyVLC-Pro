"""Lightweight application smoke tests."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from pyvlc_pro.core.engine import PlaybackEngine
from PySide6.QtWidgets import QApplication

from pyvlc_pro.app.main.main import configure_application
from pyvlc_pro.ui.mvp_window import MainWindow
from pyvlc_pro.ui.controls import format_time


def test_scroll_gestures(tmp_path, monkeypatch):
    from PySide6.QtGui import QWheelEvent

    app = QApplication.instance() or QApplication([])
    configure_application(app)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path)
    )
    window = MainWindow()
    volume, seek = [], []
    monkeypatch.setattr(window, "change_volume", volume.append)
    monkeypatch.setattr(window, "seek_by", seek.append)
    phase = Qt.ScrollPhase

    def scroll(x, y, state=phase.ScrollUpdate, angle=0):
        event = QWheelEvent(
            QPoint(),
            QPoint(),
            QPoint(x, y),
            QPoint(0, angle),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            state,
            False,
        )
        app.sendEvent(window._video, event)

    scroll(0, 0, phase.ScrollBegin)
    scroll(0, 12)
    assert not volume
    scroll(0, 8)
    scroll(0, -20)
    scroll(0, -120, phase.ScrollMomentum)
    scroll(0, 0, phase.ScrollEnd)
    scroll(40, 2, phase.ScrollBegin)
    scroll(40, 30)
    scroll(-80, 0)
    scroll(0, 0, phase.ScrollEnd)
    assert seek == [5000, -5000]
    assert volume == [1, -1]
    scroll(0, 0, phase.NoScrollPhase, 120)
    assert volume[-1] == 5
    window.close()


def test_capture_shortcut_and_buttons(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from pyvlc_pro.ui.video import VideoMenu

    app = QApplication.instance() or QApplication([])
    configure_application(app)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path)
    )
    capture = Mock()
    monkeypatch.setattr(VideoMenu, "snapshot", lambda self: capture())
    window = MainWindow()
    window.show()
    window.activateWindow()
    app.processEvents()
    QTest.keyClick(window, Qt.Key_F8)
    QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier | Qt.AltModifier)
    for bar in window._bars:
        bar.capture.click()
    assert capture.call_count == 4
    window.close()


def test_dlna_season_queue(tmp_path):
    from pyvlc_pro.core.catalog import catalog
    from pyvlc_pro.core.dlna import Entry

    app = QApplication.instance() or QApplication([])
    configure_application(app)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path)
    )
    window = MainWindow()
    library = window._library
    series = catalog(
        [Entry(f"Show.S01E{n:02d}", str(n), f"https://nas/{n}") for n in (10, 2, 1)]
    )[0]
    library.groups = [series, series.children[0]]
    library.enqueue_season.click()
    assert window._playlist.sources == [
        "https://nas/1",
        "https://nas/2",
        "https://nas/10",
    ]
    assert window._player.source().isEmpty()
    window.queue_actions.move(1)
    assert window._playlist.current_index == 1
    assert window._playlist_widget.item(1).text() == window._playlist.current.title
    window.close()


def test_finder_selection(tmp_path, monkeypatch):
    from unittest.mock import Mock

    app = QApplication.instance() or QApplication([])
    configure_application(app)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path)
    )
    window = MainWindow()
    play = Mock()
    load = Mock()
    monkeypatch.setattr(window._player, "play_index", play)
    monkeypatch.setattr(window, "_load_subtitles", load)
    files = [tmp_path / name for name in ("a.mkv", "a.srt", "b.mkv")]
    for path in files:
        path.touch()
    window.open_sources([str(f) for f in files])
    assert len(window._playlist) == 2
    play.assert_called_once_with(0)
    load.assert_called_once_with(files[1])
    window.close()


def test_format_time() -> None:
    assert format_time(-1) == "00:00"
    assert format_time(65_000) == "01:05"
    assert format_time(3_665_000) == "1:01:05"


def test_library_filtered_playback():
    from pyvlc_pro.ui.library import Library, Entry
    from PySide6.QtWidgets import QWidget

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    library = Library(host)
    library.path = [Entry("NAS", "0")]
    library.receive(
        0,
        (
            [
                Entry("Film", "1", "http://nas/1"),
                Entry("Show S01E02", "2", "http://nas/2"),
            ],
            None,
        ),
        "",
    )
    played = []
    library.play.connect(lambda url, title: played.append(url))
    library.query.setText("show")
    for _ in range(3):
        library.rows.setCurrentRow(0)
        library.activate()
    assert played == ["http://nas/2"]
    library.close()


def test_synology_season_next(tmp_path, monkeypatch):
    from pyvlc_pro.ui.library import Entry

    app = QApplication.instance() or QApplication([])
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path)
    )
    window = MainWindow()
    library = window._library
    library.path = [Entry("NAS", "0")]
    entries = [
        Entry(f"Show S01E{i:02d}", str(i), f"http://nas/{i}/stream") for i in (3, 1, 2)
    ]
    library.receive(0, (entries, None), "")
    monkeypatch.setattr(window._player, "play_index", window._playlist.select)
    for row in (0, 0, 1):
        library.rows.setCurrentRow(row)
        library.activate()
    assert window._playlist.current.title == "Show S01E02"
    window._compact.next_button.click()
    assert window._playlist.current.title == "Show S01E03"
    window.close()


def test_engine_remove_current(tmp_path):
    from PySide6.QtCore import QUrl

    app = QApplication.instance() or QApplication([])
    engine = PlaybackEngine(app)
    path = tmp_path / "sample.wav"
    path.touch()
    engine.queue.add(str(path))
    engine.setSource(QUrl.fromLocalFile(str(path)))
    engine.remove(0)
    assert engine.source().isEmpty()
    assert not engine.toggle()
    engine.deleteLater()


def test_main_window_can_be_constructed(tmp_path) -> None:
    app = QApplication.instance() or QApplication([])
    configure_application(app)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path),
    )
    window = MainWindow()
    assert window.windowTitle() == "PyVLC Pro"
    assert window.centralWidget() is not None
    window._step_speed(1)
    assert window._player.playbackRate() == 1.25
    window._step_speed(-1)
    assert window._player.playbackRate() == 1
    window.close()


def test_standard_volume_controls(tmp_path) -> None:
    app = QApplication.instance() or QApplication([])
    configure_application(app)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path),
    )
    window = MainWindow()
    window._compact.volume.setValue(50)
    window.change_volume(5)
    assert window._compact.volume.value() == 55
    assert window._hud.isVisible()
    assert window._fullscreen_controls.volume.value() == 55
    window._fullscreen_controls.volume.setValue(42)
    assert window._compact.volume.value() == 42
    assert round(window._player.audio.volume() * 100) == 42
    assert "55%" in window._hud_label.text()
    assert "(+5)" in window._hud_label.text()
    assert window._hud_timer.interval() == 2300
    window.change_volume(-100)
    assert window._compact.volume.value() == 0
    window.toggle_mute()
    assert window._player.audio.isMuted() is True
    window.close()


def test_keyboard_and_fullscreen_gestures(tmp_path) -> None:
    app = QApplication.instance() or QApplication([])
    configure_application(app)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path),
    )
    window = MainWindow()
    window.show()
    window.activateWindow()
    app.processEvents()
    assert window._compact.isVisible()
    assert window._compact.parent() is not window._video
    previous_size = window.size()
    window._video_menu.pip.trigger()
    app.processEvents()
    assert window.width() < previous_size.width()
    assert window.windowFlags() & Qt.WindowStaysOnTopHint
    assert not window._compact.isVisible()
    window.exit_fullscreen()
    app.processEvents()
    assert window.size() == previous_size
    assert not window._video_menu.pip.isChecked()
    assert window._compact.isVisible()
    assert window._compact.preview.hover.isActive()
    assert not window._fullscreen_controls.preview.hover.isActive()
    assert window._fullscreen_controls.isWindow()

    window._compact.volume.setValue(50)
    QTest.keyClick(window, Qt.Key.Key_Up)
    assert window._compact.volume.value() == 55
    window._playlist_toggle_action.trigger()
    assert not window._playlist_panel.isVisible()
    window._playlist_toggle_action.trigger()
    assert window._playlist_panel.isVisible()
    window._on_selected(0, "Movie.mkv")
    assert not window._header.isVisible()
    assert not window._playlist_panel.isVisible()
    assert not window.statusBar().isVisible()
    assert window._compact.isVisible()
    window._playlist_toggle_action.trigger()
    assert window._playlist_panel.isVisible()
    window._playlist_toggle_action.trigger()
    QTest.mouseDClick(window._video, Qt.MouseButton.LeftButton)
    assert window.isFullScreen()
    assert not window._header.isVisible()
    assert not window._playlist_panel.isVisible()
    assert not window._compact.isVisible()
    assert not window._fullscreen_controls.isVisible()
    assert window.cursor().shape() != Qt.CursorShape.BlankCursor
    QTest.mouseMove(
        window._video,
        QPoint(window._video.width() // 2, window._video.height() - 10),
    )
    assert window._fullscreen_controls.isVisible()
    assert window._fullscreen_controls.width() == window.width()
    assert window._fullscreen_controls.preview.hover.isActive()
    assert not window._compact.preview.hover.isActive()
    window._hide_fullscreen_controls()
    assert not window._fullscreen_controls.isVisible()
    assert window.cursor().shape() == Qt.CursorShape.BlankCursor
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert not window.isFullScreen()
    assert window._compact.preview.hover.isActive()
    assert not window._fullscreen_controls.preview.hover.isActive()
    assert not window._header.isVisible()
    assert not window._playlist_panel.isVisible()
    assert window._compact.isVisible()
    window.clear_playlist()
    assert window._header.isVisible()
    window.close()


def test_seek_drag_is_local_to_active_bar(tmp_path) -> None:
    app = QApplication.instance() or QApplication([])
    configure_application(app)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path)
    )
    window = MainWindow()
    window._player.durationChanged.emit(60000)
    slider = window._fullscreen_controls.position
    slider.setSliderDown(True)
    slider.setValue(35000)
    window._player.positionChanged.emit(12000)
    assert slider.value() == 35000
    assert window._compact.position.value() == 12000
    slider.setSliderDown(False)
    window._player.positionChanged.emit(36000)
    assert slider.value() == window._compact.position.value() == 36000
    assert window._compact.time_label.text() == "00:36 / 01:00"
    window.close()
