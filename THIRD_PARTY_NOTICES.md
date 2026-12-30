# Сторонние компоненты

Лицензия [GPL-3.0-or-later](LICENSE) применяется к собственному коду проекта.
Логотип TMDB в `src/pyvlc_pro/ui/tmdb.svg` принадлежит TMDB, не входит в лицензию
на код и используется для атрибуции сервиса.

Этот перечень описывает зависимости проекта. Он не заменяет лицензии, уведомления или соответствующий исходный код для распространения бинарных файлов.

| Компонент | Назначение | Проект |
| --- | --- | --- |
| CPython | Среда исполнения | [Python](https://docs.python.org/3/license.html) |
| PySide6 и Qt | Интерфейс и резервный движок | [Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html) |
| python-vlc, libVLC и плагины VLC | Воспроизведение | [VideoLAN](https://www.videolan.org/legal.html) |
| FFmpeg из imageio-ffmpeg | Миниатюры и самопроверка | [FFmpeg](https://ffmpeg.org/legal.html) |
| PyInstaller | Упаковка | [PyInstaller](https://pyinstaller.org/en/stable/license.html) |
| pysubs2, keyring, defusedxml | Субтитры, связка ключей и XML | [Зависимости](pyproject.toml) |

Локальная сборка использует FFmpeg с `--enable-gpl`. Перед распространением автономного DMG необходимо проверить все включённые плагины и библиотеки, приложить применимые тексты лицензий, уведомления и соответствующие исходники.

TMDB — необязательный сервис. This product uses the TMDB API but is not endorsed or certified by TMDB.
