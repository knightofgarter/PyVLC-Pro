"""libVLC 3 audio controls. Device IDs belong to VLC, not Qt."""

from .settings import Settings

PRESETS = {
    "Ровный": (0,) * 11,
    "Диалоги": (-3, -4, -3, -2, -1, 1, 3, 3, 1, 0, -1),
    "Кино": (-4, 4, 3, 1, 0, -1, 2, 3, 2, 1, 1),
    "Бас": (-5, 5, 4, 3, 1, 0, 0, 0, 0, 0, 0),
}


class Sound:
    def __init__(self, settings: Settings, vlc, player):
        self.settings = settings
        self.vlc = vlc
        self.player = player
        self.delay = 0
        self.enabled = settings.integer("sound/enabled", 0) == 1
        self.levels = tuple(
            max(-12, min(12, settings.integer(f"sound/band{i}", 0))) for i in range(11)
        )
        if self.enabled:
            self.equalize(True, self.levels)

    def equalize(self, enabled, levels):
        if len(levels) != 11 or any(abs(n) > 12 for n in levels):
            raise ValueError("Недопустимые уровни эквалайзера")
        v = self.vlc
        eq = v.libvlc_audio_equalizer_new() if enabled else None
        if enabled and not eq:
            return False
        try:
            if enabled:
                if v.libvlc_audio_equalizer_set_preamp(eq, levels[0]) != 0:
                    return False
                for i, level in enumerate(levels[1:]):
                    if v.libvlc_audio_equalizer_set_amp_at_index(eq, level, i) != 0:
                        return False
            if self.player.set_equalizer(eq) != 0:
                return False
        finally:
            if eq:
                v.libvlc_audio_equalizer_release(eq)
        self.enabled, self.levels = enabled, tuple(levels)
        self.settings.store.setValue("sound/enabled", int(enabled))
        for i, n in enumerate(levels):
            self.settings.store.setValue(f"sound/band{i}", n)
        return True

    def set_delay(self, ms):
        ms = max(-5000, min(5000, ms))
        if self.player.audio_set_delay(ms * 1000) != 0:
            return False
        self.delay = ms
        return True

    def devices(self):
        result = []
        head = self.player.audio_output_device_enum()
        node = head
        try:
            while node:
                item = node.contents
                if item.device:
                    result.append(
                        (
                            (item.description or item.device).decode(errors="replace"),
                            item.device.decode(),
                        )
                    )
                node = item.next
        finally:
            if head:
                self.vlc.libvlc_audio_output_device_list_release(head)
        return result

    def current_device(self):
        value = self.player.audio_output_device_get()
        return value.decode() if isinstance(value, bytes) else value

    def choose_device(self, device):
        self.player.audio_output_device_set(None, device)
