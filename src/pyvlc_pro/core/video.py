"""Video adjustments and frame capture for libVLC 3."""

from pathlib import Path

DEFAULTS = {"Brightness": 100, "Contrast": 100, "Saturation": 100, "Gamma": 100}


class Video:
    def __init__(self, vlc, player):
        self.player = player
        self.options = vlc.VideoAdjustOption
        self.aspect = None
        self.crop = None
        self.levels = DEFAULTS.copy()
        self.ready = False

    def refresh(self):
        if not self.player.has_vout():
            self.ready = False
        elif not self.ready:
            self.ready = True
            if self.aspect:
                self.player.video_set_aspect_ratio(self.aspect)
            if self.crop:
                self.player.video_set_crop_geometry(self.crop)
            if self.levels != DEFAULTS:
                self.adjust(self.levels)

    def geometry(self, kind, value):
        if kind == "aspect":
            self.aspect = value
            self.player.video_set_aspect_ratio(value)
        else:
            self.crop = value
            self.player.video_set_crop_geometry(value)

    def adjust(self, levels):
        enabled = levels != DEFAULTS
        if (
            not enabled
            or self.levels == DEFAULTS
            or not self.player.video_get_adjust_int(self.options.Enable)
        ):
            self.player.video_set_adjust_int(self.options.Enable, int(enabled))
        self.levels = levels.copy()
        if enabled:
            for name, value in levels.items():
                self.player.video_set_adjust_float(
                    getattr(self.options, name), value / 100
                )

    def capture(self, path: Path):
        return (
            bool(self.player.has_vout())
            and self.player.video_take_snapshot(0, str(path), 0, 0) == 0
        )
