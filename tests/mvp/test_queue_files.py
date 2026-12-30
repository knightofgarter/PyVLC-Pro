from PySide6.QtCore import QSettings
from pyvlc_pro.core.playlist import MediaItem, Playlist
from pyvlc_pro.core.queue_files import read_queue, write_queue, season_items
from pyvlc_pro.core.settings import Settings


def test_m3u_round_trip(tmp_path):
    media = tmp_path / "серия 1.mkv"
    media.touch()
    path = tmp_path / "queue.m3u8"
    path.write_text(
        "#EXTM3U\n#EXTINF:-1,Первая\nсерия 1.mkv\nabsent.mkv\nhttps://example.com/2\nhttps://example.org/3?token=secret",
        encoding="utf-8-sig",
    )
    items, skipped = read_queue(path)
    assert skipped == 1
    assert items[0] == MediaItem(str(media.resolve()), "Первая")
    assert write_queue(path, items) == 1
    assert "secret" not in path.read_text()
    assert read_queue(path) == (items[:2], 0)


def test_hls_is_single_source(tmp_path):
    path = tmp_path / "live.m3u8"
    path.write_text("#EXTM3U\n#EXT-X-TARGETDURATION:10\npart.ts")
    assert read_queue(path) == ([MediaItem.from_source(str(path))], 0)


def test_season_and_cursor(tmp_path):
    for name in [
        "A.S01E10.mkv",
        "A.S01E02.mp4",
        "A.S01E01.mkv",
        "A.S02E01.mkv",
        "B.S01E02.mp4",
        "A.S01E02.srt",
    ]:
        (tmp_path / name).touch()
    path = tmp_path / "A.S01E02.mp4"
    q = Playlist()
    q.add(str(path))
    q.extend(season_items(path), True)
    assert [i.title for i in q] == ["A.S01E01.mkv", "A.S01E02.mp4", "A.S01E10.mkv"]
    assert q.current_index == 1
    q.move(0, 2)
    assert q.current_index == 0 and q.current.title == path.name


def test_shuffle_cycle_and_history():
    q = Playlist()
    q.extend([MediaItem(str(i), str(i)) for i in range(4)])
    visited = [q.current_index]
    for _ in range(3):
        q.select(q.shuffled())
        visited.append(q.current_index)
    assert len(set(visited)) == 4
    assert q.shuffled() is None
    assert q.shuffled(back=True) == visited[-2]


def test_network_queue_persists_titles(tmp_path):
    settings = Settings(QSettings(str(tmp_path / "q.ini"), QSettings.IniFormat))
    q = Playlist()
    item = MediaItem("https://example.org/5", "Серия 5")
    q.extend([item, MediaItem("https://example.org/6?key=abc", "Secret")])
    settings.save_queue(q)
    restored = Playlist()
    settings.restore(restored)
    assert restored.ordered and list(restored) == [item]
