import pytest
from pyvlc_pro.core.subtitles import Subtitles, companions


def test_sidecars_prefer_russian_and_skip_other_episodes(tmp_path):
    for name in (
        "Show.S01E01.en.srt",
        "show.s01e01.RU.ASS",
        "Show.S01E01.vtt",
        "Show.S01E02.srt",
        "Show.S01E01.extra.ass",
    ):
        (tmp_path / name).touch()
    assert [p.name for p in companions(tmp_path / "Show.S01E01.mkv")] == [
        "show.s01e01.RU.ASS",
        "Show.S01E01.vtt",
        "Show.S01E01.en.srt",
    ]


@pytest.mark.parametrize(
    "extension,data",
    [
        ("srt", "1\n00:00:01,000 --> 00:00:03,000\nПривет\n"),
        ("vtt", "WEBVTT\n\n00:01.000 --> 00:03.000\nПривет\n"),
        (
            "ass",
            "[Script Info]\nScriptType: v4.00+\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\nDialogue: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,{\\i1}Привет\n",
        ),
    ],
)
def test_timeline(tmp_path, extension, data):
    path = tmp_path / f"show.{extension}"
    path.write_text(data, encoding="cp1251" if extension == "srt" else "utf-8")
    subs = Subtitles(path)
    assert subs.at(999) == ""
    assert subs.at(1000) == "Привет"
    assert subs.at(3000) == ""
    assert subs.at(2000) == "Привет"
