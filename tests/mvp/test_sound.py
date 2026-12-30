from unittest.mock import Mock
from PySide6.QtCore import QSettings
from pyvlc_pro.core.settings import Settings
from pyvlc_pro.core.sound import PRESETS, Sound


def make_sound(tmp_path):
    settings = Settings(QSettings(str(tmp_path / "audio.ini"), QSettings.IniFormat))
    vlc, player = Mock(), Mock()
    vlc.libvlc_audio_equalizer_set_preamp.return_value = 0
    vlc.libvlc_audio_equalizer_set_amp_at_index.return_value = 0
    player.set_equalizer.return_value = 0
    player.audio_set_delay.return_value = 0
    return Sound(settings, vlc, player)


def test_sync_units_and_failure(tmp_path):
    sound = make_sound(tmp_path)
    assert sound.set_delay(-150)
    sound.player.audio_set_delay.assert_called_with(-150000)
    sound.player.audio_set_delay.return_value = -1
    assert not sound.set_delay(500)
    assert sound.delay == -150
    assert make_sound(tmp_path).delay == 0


def test_profile_restore_and_bypass(tmp_path):
    sound = make_sound(tmp_path)
    assert sound.equalize(True, PRESETS["Диалоги"])
    assert sound.vlc.libvlc_audio_equalizer_set_amp_at_index.call_count == 10
    sound.vlc.libvlc_audio_equalizer_release.assert_called_once()
    restored = make_sound(tmp_path)
    assert restored.enabled and restored.levels == PRESETS["Диалоги"]
    assert restored.equalize(False, restored.levels)
    restored.player.set_equalizer.assert_called_with(None)
    assert not make_sound(tmp_path).enabled


def test_failed_apply_releases_and_keeps_previous_profile(tmp_path):
    sound = make_sound(tmp_path)
    sound.player.set_equalizer.return_value = -1
    assert not sound.equalize(True, PRESETS["Бас"])
    sound.vlc.libvlc_audio_equalizer_release.assert_called_once()
    assert not sound.enabled
    assert sound.levels == PRESETS["Ровный"]
