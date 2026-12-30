from PySide6.QtCore import QSettings
from pyvlc_pro.core.settings import Settings
from pyvlc_pro.core.playlist import Playlist


def test_restore_corrupt_values(tmp_path):
    store = QSettings(str(tmp_path / "test.ini"), QSettings.Format.IniFormat)
    store.setValue("volume", "bad")
    store.setValue("playlist_current_index", "bad")
    store.setValue("playlist_sources", "https://example.org/live")
    settings = Settings(store)
    queue = Playlist()
    assert settings.volume == 80
    assert not settings.restore(queue)
    assert queue.current_index == 0


def test_session_only_urls(tmp_path):
    store = QSettings(str(tmp_path / "test.ini"), QSettings.Format.IniFormat)
    settings = Settings(store)
    queue = Playlist()
    for url in [
        "https://example.org/a",
        "https://user:pass@example.org",
        "https://example.org/b?token=test",
        "https://example.org/c",
    ]:
        queue.add(url)
    settings.remember_url(queue.sources[2])
    settings.save_queue(queue)
    restored = Playlist()
    settings.restore(restored)
    assert not settings.text("last_network_url")
    assert restored.sources == [queue.sources[0], queue.sources[3]]
    assert restored.current == queue.current
