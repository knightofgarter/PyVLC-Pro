GLASS_STYLESHEET = """
QMainWindow, QWidget#root {
    background: #080a0f;
    color: #f5f5f7;
}
QFrame#glassHeader, QFrame#playlistPanel {
    background: rgba(34, 37, 45, 205);
    border: 1px solid rgba(255, 255, 255, 32);
    border-radius: 14px;
}
QFrame#controlOverlay {
    background: rgba(28, 30, 36, 135);
    border: 1px solid rgba(255, 255, 255, 35);
    border-radius: 18px;
}
QFrame#fullscreenControlOverlay {
    background: rgba(20, 22, 27, 138);
    border-top: 1px solid rgba(255, 255, 255, 40);
}
QFrame#hudOverlay {
    background: rgba(28, 30, 35, 105);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 12px;
}
QFrame#hudOverlay QLabel {
    color: rgba(220, 222, 226, 180);
    font-size: 13px;
    padding: 7px 12px;
}
QLabel {
    color: #f5f5f7;
}
QLabel#secondaryLabel {
    color: rgba(245, 245, 247, 165);
}
QPushButton, QToolButton {
    background: rgba(255, 255, 255, 22);
    color: #f5f5f7;
    border: 1px solid rgba(255, 255, 255, 24);
    border-radius: 10px;
    padding: 6px 11px;
}
QPushButton:hover, QToolButton:hover {
    background: rgba(255, 255, 255, 45);
}
QPushButton:pressed, QToolButton:pressed {
    background: rgba(255, 255, 255, 65);
}
QListWidget {
    background: transparent;
    color: #f5f5f7;
    border: none;
    outline: none;
}
QListWidget::item {
    background: rgba(255, 255, 255, 15);
    border: 1px solid rgba(255, 255, 255, 18);
    border-radius: 10px;
    padding: 8px 14px;
    margin: 3px;
}
QListWidget::item:hover {
    background: rgba(255, 255, 255, 32);
}
QListWidget::item:selected {
    background: rgba(88, 166, 255, 100);
    border-color: rgba(130, 190, 255, 150);
}
QSlider::groove:horizontal {
    height: 4px;
    border-radius: 2px;
    background: rgba(255, 255, 255, 35);
}
QSlider::sub-page:horizontal {
    background: #8ab4ff;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #ffffff;
    width: 12px;
    margin: -4px 0;
    border-radius: 6px;
}
QMenuBar {
    background: #080a0f;
    color: #f5f5f7;
}
QMenuBar::item:selected, QMenu {
    background: #242730;
}
QMenu {
    color: #f5f5f7;
    border: 1px solid rgba(255, 255, 255, 35);
}
QMenu::item:selected {
    background: rgba(88, 166, 255, 100);
}
QStatusBar {
    background: #080a0f;
    color: rgba(245, 245, 247, 150);
}
"""
