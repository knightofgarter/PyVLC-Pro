from unittest.mock import Mock
from pyvlc_pro.core.video import Video, DEFAULTS


def test_adjust_and_restore_after_new_output():
    player = Mock()
    video = Video(Mock(), player)
    video.geometry("aspect", "4:3")
    video.geometry("crop", "16:9")
    video.adjust(dict(DEFAULTS, Brightness=125))
    player.video_set_adjust_float.assert_any_call(video.options.Brightness, 1.25)
    player.reset_mock()
    video.refresh()
    video.refresh()
    player.video_set_aspect_ratio.assert_called_once_with("4:3")
    player.video_set_crop_geometry.assert_called_once_with("16:9")
    video.adjust(DEFAULTS)
    player.video_set_adjust_int.assert_called_with(video.options.Enable, 0)


def test_snapshot_requires_video_output(tmp_path):
    player = Mock()
    video = Video(Mock(), player)
    path = tmp_path / "frame.png"
    player.has_vout.return_value = 0
    assert not video.capture(path)
    player.video_take_snapshot.assert_not_called()
    player.has_vout.return_value = 1
    player.video_take_snapshot.return_value = 0
    assert video.capture(path)
    player.video_take_snapshot.assert_called_once_with(0, str(path), 0, 0)
