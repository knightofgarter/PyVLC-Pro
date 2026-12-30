"""Tests for the MVP's UI-independent playlist."""

from pathlib import Path

import pytest

from pyvlc_pro.core.playlist import MediaItem, Playlist


def test_local_media_item(tmp_path: Path) -> None:
    media = tmp_path / "track.mp3"
    media.touch()
    item = MediaItem.from_source(str(media))
    assert item.source == str(media.resolve())
    assert item.title == "track.mp3"
    assert item.is_url is False


def test_file_url_is_normalized_to_local_path(tmp_path: Path) -> None:
    media = tmp_path / "track with spaces.mp3"
    media.touch()
    item = MediaItem.from_source(media.as_uri())
    assert item.source == str(media.resolve())
    assert item.title == media.name
    assert item.is_url is False


@pytest.mark.parametrize(
    ("source", "title"),
    [
        ("https://example.com/live/stream.m3u8", "stream.m3u8"),
        ("rtsp://camera.local/feed", "feed"),
        ("https://example.com", "example.com"),
    ],
)
def test_network_media_item(source: str, title: str) -> None:
    item = MediaItem.from_source(source)
    assert item.title == title
    assert item.is_url is True


@pytest.mark.parametrize(
    "source", ["", "ftp://example.com/file", "https:///missing-host"]
)
def test_invalid_source_is_rejected(source: str) -> None:
    with pytest.raises(ValueError):
        MediaItem.from_source(source)


def test_smb_url_explains_mount_requirement() -> None:
    with pytest.raises(ValueError, match="/Volumes"):
        MediaItem.from_source("smb://synology/video/movie.mkv")


def test_playlist_navigation_wraps(tmp_path: Path) -> None:
    first = tmp_path / "first.mp3"
    second = tmp_path / "second.mp3"
    first.touch()
    second.touch()
    playlist = Playlist()
    playlist.add(str(first))
    playlist.add(str(second))

    assert playlist.current == MediaItem(str(second), "second.mp3")
    assert playlist.next() == MediaItem(str(first), "first.mp3")
    assert playlist.previous() == MediaItem(str(second), "second.mp3")


def test_playlist_deduplicates_and_selects_existing(tmp_path: Path) -> None:
    media = tmp_path / "track.mp3"
    media.touch()
    playlist = Playlist()
    first_index, first_added = playlist.add(str(media))
    second_index, second_added = playlist.add(str(media))
    assert (first_index, first_added) == (0, True)
    assert (second_index, second_added) == (0, False)
    assert len(playlist) == 1


def test_remove_keeps_cursor_valid(tmp_path: Path) -> None:
    paths = [tmp_path / f"{index}.mp3" for index in range(3)]
    for path in paths:
        path.touch()
    playlist = Playlist()
    for path in paths:
        playlist.add(str(path))
    playlist.select(1)

    playlist.remove(1)
    assert playlist.current is not None
    assert playlist.current.title == "2.mp3"
    playlist.clear()
    assert playlist.current is None
    assert playlist.current_index == -1


def test_restore_skips_missing_local_files(tmp_path: Path) -> None:
    media = tmp_path / "available.mp3"
    media.touch()
    playlist = Playlist()
    skipped = playlist.restore(
        [str(tmp_path / "missing.mp3"), str(media), "https://example.com/live"],
        current_index=1,
    )
    assert skipped == [str(tmp_path / "missing.mp3")]
    assert playlist.sources == [str(media.resolve()), "https://example.com/live"]
    assert playlist.current_index == 0
    assert playlist.current is not None
    assert playlist.current.source == str(media.resolve())
