"""Video menu and live image adjustments."""

from pathlib import Path
from datetime import datetime
from PySide6.QtCore import Qt, QStandardPaths, QTimer, QSignalBlocker
from PySide6.QtGui import QActionGroup, QKeySequence, QImageReader
from PySide6.QtWidgets import QMenu, QDialog, QGridLayout, QSlider, QLabel, QPushButton
from ..core.video import DEFAULTS


class VideoMenu(QMenu):
    def __init__(self, window):
        super().__init__("&Видео", window)
        self.owner = window
        self.video = getattr(window._player.backend, "video", None)
        self.dialog = None
        self.pip = self.addAction(
            "Картинка в картинке", window.toggle_pip, QKeySequence("Ctrl+Shift+P")
        )
        self.pip.setCheckable(True)
        self.capture_action = self.addAction("Сохранить кадр в PNG", self.snapshot)
        self.capture_action.setShortcuts(
            [QKeySequence("F8"), QKeySequence("Ctrl+Alt+S")]
        )
        for bar in window._bars:
            bar.capture.clicked.connect(self.snapshot)
        self.addSeparator()
        if not self.video:
            self.addAction("Для фильтров и пропорций выберите libVLC").setEnabled(False)
            return
        for kind, title in (("aspect", "Пропорции"), ("crop", "Обрезка")):
            menu = self.addMenu(title)
            group = QActionGroup(menu)
            for label, ratio in (
                ("Исходные", None),
                ("16:9", "16:9"),
                ("4:3", "4:3"),
                ("16:10", "16:10"),
                ("21:9", "21:9"),
                ("2,35:1", "235:100"),
                ("1:1", "1:1"),
            ):
                action = menu.addAction(label)
                group.addAction(action)
                action.setCheckable(True)
                action.setChecked(ratio is None)
                action.triggered.connect(
                    lambda checked=False, k=kind, r=ratio: self.video.geometry(k, r)
                )
        self.addAction(
            "Настроить изображение…", self.effects, QKeySequence("Ctrl+Shift+I")
        )

    def effects(self):
        if not self.dialog:
            self.dialog = Effects(self.owner, self.video)
        self.dialog.show()
        self.dialog.raise_()

    def snapshot(self):
        folder = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
        if not folder:
            self.owner._show_hud("Папка изображений недоступна")
            return
        path = (
            Path(folder)
            / "PyVLC Pro"
            / datetime.now().strftime("Frame-%Y%m%d-%H%M%S-%f.png")
        )
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if self.video:
                ok = self.video.capture(path)
            else:
                frame = self.owner._video.videoSink().videoFrame()
                ok = frame.isValid() and frame.toImage().save(str(path))
        except OSError:
            ok = False
        if ok:
            self.verify(path, 30)
        else:
            self.owner._show_hud("Не удалось сохранить кадр")

    def verify(self, path, retries):
        if path.exists() and not QImageReader(str(path)).read().isNull():
            self.owner._show_hud(f"Сохранено · {path.name}")
        elif retries:
            QTimer.singleShot(100, self, lambda: self.verify(path, retries - 1))
        else:
            self.owner._show_hud("Не удалось сохранить кадр")


class Effects(QDialog):
    def __init__(self, parent, video):
        super().__init__(parent)
        self.video = video
        self.setWindowTitle("Изображение")
        self.setMinimumWidth(390)
        grid = QGridLayout(self)
        self.rows = {}
        for i, (name, label) in enumerate(
            zip(DEFAULTS, ("Яркость", "Контраст", "Насыщенность", "Гамма"))
        ):
            slider = QSlider(Qt.Horizontal)
            slider.setRange(10 if name == "Gamma" else 0, 200)
            slider.setValue(video.levels[name])
            value = QLabel(f"{slider.value()} %")
            self.rows[name] = (slider, value)
            for j, widget in enumerate((QLabel(label), slider, value)):
                grid.addWidget(widget, i, j)
            slider.valueChanged.connect(self.apply)
        reset = QPushButton("Сбросить фильтры")
        reset.clicked.connect(self.reset)
        grid.addWidget(reset, 4, 1)

    def reset(self):
        for slider, _ in self.rows.values():
            with QSignalBlocker(slider):
                slider.setValue(100)
        self.apply()

    def apply(self):
        for slider, label in self.rows.values():
            label.setText(f"{slider.value()} %")
        self.video.adjust({name: s.value() for name, (s, _) in self.rows.items()})
