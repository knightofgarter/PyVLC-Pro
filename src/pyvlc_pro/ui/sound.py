"""Sound menu and live equalizer."""

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QLabel,
    QSlider,
    QComboBox,
    QCheckBox,
    QPushButton,
    QSpinBox,
    QMenu,
    QVBoxLayout,
    QHBoxLayout,
)
from PySide6.QtMultimedia import QMediaDevices
from ..core.sound import PRESETS


class SoundMenu(QMenu):
    def __init__(self, window, engine, notify):
        super().__init__("&Звук", window)
        self.engine = engine
        self.sound = getattr(engine.backend, "sound", None)
        self.notify = notify
        self.outputs = self.addMenu("Устройство вывода")
        self.outputs.aboutToShow.connect(self.devices)
        if not self.sound:
            self.addAction("Для эффектов выберите libVLC в настройках").setEnabled(
                False
            )
            return
        self.addAction("Эквалайзер…", self.equalizer, QKeySequence("Ctrl+Shift+E"))
        self.dialog = None
        normalize = self.addAction("Нормализация громкости (после перезапуска)")
        normalize.setCheckable(True)
        normalize.setChecked(engine.settings.integer("sound/normalize", 0) == 1)
        normalize.toggled.connect(
            lambda checked: engine.settings.store.setValue(
                "sound/normalize", int(checked)
            )
        )
        self.addSeparator()
        self.addAction(
            "Звук раньше на 50 мс",
            lambda: self.delay(self.sound.delay - 50),
            QKeySequence("J"),
        )
        self.addAction(
            "Звук позже на 50 мс",
            lambda: self.delay(self.sound.delay + 50),
            QKeySequence("K"),
        )
        self.addAction(
            "Сбросить задержку", lambda: self.delay(0), QKeySequence("Shift+K")
        )
        self.addAction("Точная синхронизация…", self.equalizer)

    def delay(self, value):
        if self.engine.source().isEmpty() or not self.sound.set_delay(value):
            self.notify("Запустите воспроизведение со звуком")
        else:
            self.notify(f"Звук  {self.sound.delay:+d} мс")
        if self.dialog:
            self.dialog.update_delay()

    def devices(self):
        menu = self.outputs
        menu.clear()
        if self.sound:
            entries = self.sound.devices()
            current = self.sound.current_device()
            choose = self.sound.choose_device
        else:
            entries = [(d.description(), d) for d in QMediaDevices.audioOutputs()]
            current = self.engine.audio.device()
            choose = self.engine.audio.setDevice
        for label, device in entries:
            action = menu.addAction(label.replace("&", "&&"))
            action.setCheckable(True)
            action.setChecked(device == current)
            action.triggered.connect(lambda checked=False, d=device: choose(d))
        if not entries:
            menu.addAction("Системное устройство").setEnabled(False)

    def equalizer(self):
        if not self.dialog:
            self.dialog = Equalizer(self)
            self.engine.sourceChanged.connect(self.dialog.update_delay)
        self.dialog.show()
        self.dialog.raise_()


class Equalizer(QDialog):
    def __init__(self, menu):
        super().__init__(menu.parentWidget())
        self.sound = menu.sound
        self.setWindowTitle("Звук · PyVLC Pro")
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        layout.addLayout(top)
        self.enabled = QCheckBox("Эквалайзер")
        self.enabled.setChecked(self.sound.enabled)
        top.addWidget(self.enabled)
        top.addStretch()
        self.preset = QComboBox()
        self.preset.addItems([*PRESETS, "Свой"])
        self.preset.setCurrentText(
            next((k for k, v in PRESETS.items() if v == self.sound.levels), "Свой")
        )
        top.addWidget(self.preset)
        grid = QGridLayout()
        layout.addLayout(grid)
        self.bands = []
        for i, label in enumerate(
            ("Усил.", "60", "170", "310", "600", "1к", "3к", "6к", "12к", "14к", "16к")
        ):
            slider = QSlider(Qt.Vertical)
            slider.setRange(-12, 12)
            slider.setMinimumHeight(155)
            slider.setAccessibleName(label)
            slider.setValue(self.sound.levels[i])
            slider.valueChanged.connect(self.manual)
            value = QLabel()
            self.bands.append((slider, value))
            for row, widget in enumerate((value, slider, QLabel(label))):
                grid.addWidget(widget, row, i, Qt.AlignCenter)
        self.message = QLabel()
        layout.addWidget(self.message)
        self.refresh()
        self.enabled.toggled.connect(self.apply)
        self.preset.activated.connect(self.select)
        sync = QHBoxLayout()
        layout.addLayout(sync)
        sync.addWidget(QLabel("Задержка звука · текущий файл"))
        self.offset = QSpinBox()
        self.offset.setRange(-5000, 5000)
        self.offset.setSuffix(" мс")
        self.offset.setSingleStep(50)
        self.offset.setKeyboardTracking(False)
        self.update_delay()
        self.offset.valueChanged.connect(menu.delay)
        sync.addWidget(self.offset)
        reset = QPushButton("Сбросить")
        reset.clicked.connect(lambda: menu.delay(0))
        sync.addWidget(reset)

    def update_delay(self):
        with QSignalBlocker(self.offset):
            self.offset.setValue(self.sound.delay)

    def select(self):
        levels = PRESETS.get(self.preset.currentText())
        if levels:
            for (slider, _), level in zip(self.bands, levels):
                with QSignalBlocker(slider):
                    slider.setValue(level)
            self.activate()

    def manual(self):
        self.preset.setCurrentText("Свой")
        self.activate()

    def activate(self):
        if self.enabled.isChecked():
            self.apply()
        else:
            self.enabled.setChecked(True)

    def refresh(self):
        for slider, label in self.bands:
            label.setText(f"{slider.value():+d}")
        self.message.setText("Усиление в дБ  ·  Частоты в Гц")

    def apply(self):
        self.refresh()
        if not self.sound.equalize(
            self.enabled.isChecked(), [s.value() for s, _ in self.bands]
        ):
            self.message.setText("libVLC не применил эквалайзер")
