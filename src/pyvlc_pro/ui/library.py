"""In-player DLNA library, with background network requests."""

from collections.abc import Callable
from urllib.parse import urlsplit
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot, Qt, QSize
from PySide6.QtGui import (
    QImage,
    QIcon,
    QPixmap,
    QPainter,
    QColor,
    QLinearGradient,
    QFont,
)
from functools import partial
from pyvlc_pro.core.catalog import Card, catalog
from pyvlc_pro.core.credentials import Credentials, MACOS
from PySide6.QtWidgets import QMessageBox
from pyvlc_pro.core.tmdb import Info, lookup, search_key
from PySide6.QtWidgets import QTextBrowser, QDialogButtonBox
from PySide6.QtSvgWidgets import QSvgWidget
from pathlib import Path
from html import escape
import os
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QListWidget,
    QInputDialog,
    QWidget,
    QLineEdit,
    QListView,
    QListWidgetItem,
)
from pyvlc_pro.core.dlna import (
    Server,
    Entry,
    discover,
    describe,
    browse,
    checked,
    fetch,
)


def artwork(url: str) -> tuple[str, QImage]:
    image = QImage.fromData(fetch(url))
    return url, image.scaled(
        288,
        400,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )


def placeholder(card: Card) -> QIcon:
    pix = QPixmap(144, 200)
    paint = QPainter(pix)
    gradient = QLinearGradient(0, 0, 144, 200)
    gradient.setColorAt(
        0, QColor.fromHsv(185 + sum(map(ord, card.title)) % 100, 130, 152)
    )
    gradient.setColorAt(1, QColor("#161c31"))
    paint.fillRect(pix.rect(), gradient)
    paint.setPen(QColor("#d8e8ff"))
    paint.setFont(QFont("Helvetica", 32))
    paint.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, card.title[:2].upper())
    paint.setFont(QFont("Helvetica", 10))
    paint.drawText(12, 179, card.kind.upper())
    paint.end()
    return QIcon(pix)


class Events(QObject):
    done = Signal(int, object, str)


class Request(QRunnable):
    def __init__(self, serial: int, work: Callable[[], object]) -> None:
        super().__init__()
        self.events = Events()
        self.serial = serial
        self.work = work

    def run(self) -> None:
        try:
            data = self.work()
        except Exception as error:
            self.events.done.emit(self.serial, None, str(error))
        else:
            self.events.done.emit(self.serial, data, "")


class Library(QDialog):
    play = Signal(str, str)
    play_season = Signal(object, str)
    season_requested = Signal(object)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Сетевая медиатека · DLNA")
        self.resize(970, 670)
        self.groups: list[Card] = []
        self.cards: list[Card] = []
        self.visible_cards: list[Card] = []
        self.cache: dict[str, QIcon] = {}
        self.images = QThreadPool(self)
        self.images.setMaxThreadCount(4)
        self.revision = 0
        self.token = os.getenv("TMDB_READ_TOKEN", "").strip()
        self.credentials = Credentials()
        self.metadata: dict[tuple[str, str, str], Info | None] = {}
        self.jobs = QThreadPool(self)
        self.jobs.setMaxThreadCount(2)
        self.failed = ""
        self.config_id = 0
        self.pending: set[tuple[str, str, str]] = set()
        self.setStyleSheet(
            """QDialog {background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #263950,stop:0.55 #121923,stop:1 #241e34);}
            QLineEdit,QListWidget {background:rgba(255,255,255,12);border:1px solid rgba(255,255,255,32);border-radius:16px;padding:9px;color:white;}
            QListWidget::item {padding:6px;margin:4px;border-radius:14px;background:rgba(255,255,255,12);}
            QListWidget::item:hover {background:rgba(255,255,255,30);}
            QListWidget::item:selected {background:rgba(110,170,240,90);border:1px solid #97caff;}
            QScrollBar:vertical {background:transparent;width:7px;}
            QScrollBar::handle:vertical {background:rgba(222,235,255,80);border-radius:3px;min-height:28px;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
            QLabel {color:#cad8eb;}"""
        )
        self.serial = 0
        self.servers: list[Server] = []
        self.entries: list[Entry] = []
        self.path: list[Entry] = []
        self.server: Server | None = None
        self.offset: int | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        heading = QLabel("Сетевая медиатека")
        heading.setStyleSheet("font-size:23px;font-weight:600;color:white")
        layout.addWidget(heading)
        toolbar = QHBoxLayout()
        layout.addLayout(toolbar)
        self.back = QPushButton("‹ Назад")
        self.back.clicked.connect(self.go_back)
        toolbar.addWidget(self.back)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Поиск в папке и сериях")
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self.refresh_cards)
        toolbar.addWidget(self.query, 1)
        configure = QPushButton("TMDB")
        configure.clicked.connect(self.configure_tmdb)
        toolbar.addWidget(configure)
        manual = QPushButton("По адресу…")
        manual.clicked.connect(self.manual)
        toolbar.addWidget(manual)
        refresh = QPushButton("Найти серверы")
        refresh.clicked.connect(self.search)
        toolbar.addWidget(refresh)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.rows = QListWidget()
        self.details = QTextBrowser()
        self.details.setFixedHeight(142)
        self.details.setStyleSheet(
            "background:rgba(255,255,255,14);border:1px solid rgba(255,255,255,35);border-radius:14px;padding:9px;color:#e7eef9;"
        )
        self.details.hide()
        self.rows.currentRowChanged.connect(self.show_details)
        self.rows.setViewMode(QListView.ViewMode.IconMode)
        self.rows.setResizeMode(QListView.ResizeMode.Adjust)
        self.rows.setMovement(QListView.Movement.Static)
        self.rows.setIconSize(QSize(144, 200))
        self.rows.setGridSize(QSize(176, 268))
        self.rows.setWordWrap(True)
        self.rows.itemActivated.connect(self.activate)
        layout.addWidget(self.rows)
        layout.addWidget(self.details)
        self.enqueue_season = QPushButton("Добавить загруженные серии сезона в очередь")
        self.enqueue_season.clicked.connect(self.queue_season)
        layout.addWidget(self.enqueue_season)
        self.enqueue_season.hide()
        self.more = QPushButton("Загрузить ещё")
        self.more.clicked.connect(self.load)
        layout.addWidget(self.more)
        self.more.hide()
        self.back.setEnabled(False)

    def restore_token(self) -> None:
        if MACOS:
            try:
                self.token = self.credentials.read() or self.token
            except Exception:
                self.status.setToolTip("Нет доступа к связке ключей macOS")
                if not self.token:
                    self.failed = "Нет доступа к связке ключей macOS"

    def configure_tmdb(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("О данных TMDB")
        dialog.setStyleSheet("QDialog {background:#192332;}")
        layout = QVBoxLayout(dialog)
        logo = QSvgWidget(str(Path(__file__).with_name("tmdb.svg")))
        logo.setFixedSize(154, 20)
        layout.addWidget(logo)
        note = QLabel(
            'This product uses the TMDB API but is not endorsed or certified by TMDB.<br><br>Для автоматической загрузки введите <a href="https://www.themoviedb.org/settings/api">API Read Access Token</a>.<br>В TMDB отправляются названия и год фильмов и сериалов.'
        )
        note.setOpenExternalLinks(True)
        layout.addWidget(note)
        layout.addWidget(
            QLabel(
                "Токен сохранится в связке ключей macOS. Очистите поле и нажмите OK для удаления."
                if MACOS
                else "Токен действует до закрытия приложения."
            )
        )
        if self.failed:
            layout.addWidget(QLabel(self.failed))
        field = QLineEdit(self.token)
        field.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addWidget(field)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec():
            value = field.text().strip()
            if MACOS:
                try:
                    self.credentials.save(value)
                except Exception:
                    QMessageBox.warning(
                        self,
                        "TMDB",
                        "Не удалось изменить запись в связке ключей. Проверьте доступ и повторите попытку.",
                    )
                    field.clear()
                    dialog.deleteLater()
                    return
            self.token = value
            self.config_id += 1
            self.jobs.clear()
            self.pending.clear()
            self.metadata.clear()
            self.failed = ""
            self.refresh_cards()
        field.clear()
        dialog.deleteLater()

    def show_details(self) -> None:
        row = self.rows.currentRow()
        self.details.hide()
        if row < 0 or row >= len(self.visible_cards) or not self.token:
            return
        card = self.groups[0] if self.groups else self.visible_cards[row]
        key = search_key(card.title, card.kind)
        if not key:
            return
        info = self.metadata.get(key)
        if info:
            self.details.setHtml(
                f"<b>{escape(info.title)} · {escape(info.year)}　{info.rating} TMDB</b><p>{escape(info.overview)}</p>В ролях — {escape(info.cast or 'нет данных')}"
            )
        else:
            self.details.setPlainText(
                self.failed
                or (
                    "Нет совпадений в TMDB"
                    if key in self.metadata
                    else "Загрузка TMDB…"
                )
            )
        self.details.show()

    def enqueue(self) -> None:
        if not self.token or self.failed or not self.query.isEnabled():
            return
        for card in self.groups[:1] or self.visible_cards + self.cards:
            if len(self.pending) >= 2:
                break
            key = search_key(card.title, card.kind)
            if key and key not in self.pending and key not in self.metadata:
                self.pending.add(key)
                task = Request(self.config_id, partial(metadata_job, self.token, key))
                task.events.done.connect(self.metadata_ready)
                self.jobs.start(task)

    @Slot(int, object, str)
    def metadata_ready(self, serial: int, data: object, error: str) -> None:
        if serial != self.config_id:
            return
        if not isinstance(data, tuple):
            self.failed = (
                "Проверьте API Read Access Token"
                if "401" in error
                else "TMDB недоступен. Повторите подключение через кнопку TMDB."
            )
        else:
            key, info = data
            self.pending.discard(key)
            self.metadata[key] = info
            if info:
                query = self.query.text().strip().casefold()
                if (
                    query
                    and query in (info.title + " " + info.cast).casefold()
                    and not self.groups
                ):
                    self.refresh_cards()
                    return
                for i, card in enumerate(self.visible_cards):
                    if (
                        search_key(card.title, card.kind) == key
                        and i < self.rows.count()
                    ):
                        self.decorate(i, card, info)
        self.show_details()
        self.enqueue()

    def decorate(self, i: int, card: Card, info: Info) -> None:
        row = self.rows.item(i)
        row.setText(info.title + "  " + info.year)
        if info.poster:
            if info.poster in self.cache:
                row.setIcon(self.cache[info.poster])
            else:
                task = Request(self.revision, partial(artwork, info.poster))
                task.events.done.connect(self.poster_ready)
                self.images.start(task)

    def request(self, work: Callable[[], object]) -> None:
        self.revision += 1
        self.images.clear()
        self.query.setEnabled(False)
        self.serial += 1
        self.rows.setEnabled(False)
        self.more.hide()
        self.back.setEnabled(bool(self.path))
        task = Request(self.serial, work)
        task.events.done.connect(self.receive)
        QThreadPool.globalInstance().start(task)

    def search(self) -> None:
        self.groups.clear()
        self.query.setEnabled(False)
        self.query.clear()
        self.offset = None
        self.path.clear()
        self.rows.clear()
        self.servers.clear()
        self.status.setText("Поиск медиасерверов в локальной сети…")
        self.request(discover)

    def manual(self) -> None:
        value, ok = QInputDialog.getText(
            self, "Добавить сервер", "HTTP(S) URL описания устройства UPnP (XML)"
        )
        if not ok:
            return
        url = value.strip()

        def resolve() -> list[Server]:
            return [describe(checked(url, urlsplit(url).hostname or ""))]

        self.path.clear()
        self.rows.clear()
        self.status.setText("Подключение…")
        self.groups.clear()
        self.query.setEnabled(False)
        self.query.clear()
        self.offset = None
        self.request(resolve)

    def load(self) -> None:
        server = self.server
        if not server or not self.path:
            return
        folder = self.path[-1].identifier
        offset = self.offset or 0
        if not offset:
            self.rows.clear()
            self.entries.clear()
        self.status.setText("Загрузка…")
        self.request(lambda: browse(server, folder, offset))

    def go_back(self) -> None:
        if self.groups:
            self.groups.pop()
            self.query.clear()
            self.refresh_cards()
            return
        self.serial += 1
        self.query.setEnabled(False)
        self.query.clear()
        self.path.pop()
        self.offset = None
        if self.path:
            self.load()
        else:
            self.rows.clear()
            self.receive(self.serial, self.servers, "")

    @Slot(int, object, str)
    def receive(self, serial: int, data: object, error: str) -> None:
        if serial != self.serial:
            return
        self.rows.setEnabled(True)
        self.back.setEnabled(bool(self.path))
        self.more.hide()
        if error:
            self.status.setText("Ошибка подключения · " + error)
            if self.path:
                self.more.setText("Повторить")
                self.more.show()
            return
        if isinstance(data, list):
            self.servers = data
            self.cards = [
                Card(
                    s.name + " · " + str(urlsplit(s.control).hostname),
                    "Сервер",
                    order=i,
                )
                for i, s in enumerate(data)
            ]
            self.status.setText(
                "Выберите сервер двойным щелчком"
                if data
                else "Серверы не найдены. Проверьте Media Server на Synology и доступ к локальной сети."
            )
            if not data:
                return
        elif isinstance(data, tuple):
            entries, self.offset = data
            self.entries.extend(entries)
            self.cards = catalog(self.entries)
        self.query.setEnabled(True)
        self.refresh_cards()

    def refresh_cards(self) -> None:
        self.enqueue_season.setVisible(
            bool(self.groups and self.groups[-1].kind == "Сезон")
        )
        if not self.query.isEnabled():
            return
        self.revision += 1
        self.images.clear()
        self.rows.clear()
        source = self.groups[-1].children if self.groups else self.cards
        query = self.query.text().strip().casefold()

        def matches(c: Card) -> bool:
            key = search_key(c.title, c.kind)
            info = self.metadata.get(key) if key else None
            return (
                not query
                or c.matches(query)
                or bool(info and query in (info.title + " " + info.cast).casefold())
            )

        self.visible_cards = [c for c in source if matches(c)]
        pending = set()
        for card in self.visible_cards:
            icon = self.cache.get(card.poster) or placeholder(card)
            row = QListWidgetItem(icon, card.title)
            row.setToolTip(card.title)
            self.rows.addItem(row)
            key = search_key(card.title, card.kind)
            info = self.metadata.get(key) if key else None
            if info:
                self.decorate(self.rows.count() - 1, card, info)
                if info.poster:
                    continue
            if (
                card.poster
                and card.poster not in self.cache
                and card.poster not in pending
            ):
                pending.add(card.poster)
                task = Request(self.revision, partial(artwork, card.poster))
                task.events.done.connect(self.poster_ready)
                self.images.start(task)
        self.enqueue()
        path = (
            "  ›  ".join([e.title for e in self.path] + [g.title for g in self.groups])
            or "Медиасерверы"
        )
        self.status.setText(
            path
            + "   ·   "
            + (
                str(len(self.visible_cards))
                if self.visible_cards
                else "Ничего не найдено"
            )
        )
        self.more.setText("Загрузить ещё")
        self.more.setVisible(
            bool(self.path) and not self.groups and self.offset is not None
        )

    @Slot(int, object, str)
    def poster_ready(self, revision: int, data: object, error: str) -> None:
        if revision != self.revision or not isinstance(data, tuple):
            return
        url, image = data
        if image.isNull():
            return
        icon = QIcon(
            QPixmap.fromImage(
                image.copy(
                    (image.width() - 288) // 2, (image.height() - 400) // 2, 288, 400
                )
            )
        )
        if len(self.cache) >= 128:
            self.cache.pop(next(iter(self.cache)))
        self.cache[url] = icon
        for i, card in enumerate(self.visible_cards):
            key = search_key(card.title, card.kind)
            info = self.metadata.get(key) if key else None
            if (
                info.poster if info and info.poster else card.poster
            ) == url and i < self.rows.count():
                self.rows.item(i).setIcon(icon)

    def queue_season(self):
        if self.groups and self.groups[-1].kind == "Сезон":
            entries = [
                c.item for c in self.groups[-1].children if c.item and c.item.url
            ]
            if entries:
                self.season_requested.emit(entries)
                self.hide()

    def activate(self) -> None:
        row = self.rows.currentRow()
        if row < 0:
            return
        card = self.visible_cards[row]
        if card.children:
            self.groups.append(card)
            self.query.clear()
            self.refresh_cards()
            return
        if not self.path:
            self.server = self.servers[card.order]
            self.path.append(Entry(self.server.name, "0"))
        else:
            item = card.item
            if item is None:
                return
            if item.url:
                self.hide()
                if self.groups and self.groups[-1].kind == "Сезон":
                    entries = [
                        c.item
                        for c in self.groups[-1].children
                        if c.item and c.item.url
                    ]
                    if len(entries) > 1:
                        self.play_season.emit(entries, item.url)
                        return
                self.play.emit(item.url, item.title)
                return
            self.path.append(item)
        self.offset = None
        self.query.clear()
        self.load()


def metadata_job(
    token: str, key: tuple[str, str, str]
) -> tuple[tuple[str, str, str], Info | None]:
    return key, lookup(token, key)
