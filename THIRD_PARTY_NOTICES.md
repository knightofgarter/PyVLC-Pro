# Сторонние компоненты

This software is based in part on the work of the Independent JPEG Group.

Code from FAAD2 is copyright (c) Nero AG, www.nero.com

Лицензия [GPL-3.0-or-later](LICENSE) применяется к собственному коду проекта.
Логотип TMDB в `src/pyvlc_pro/ui/tmdb.svg` принадлежит TMDB, не входит в лицензию
на код и используется для атрибуции сервиса.

Этот перечень описывает зависимости проекта. Он не заменяет лицензии, уведомления или соответствующий исходный код для распространения бинарных файлов.

| Компонент | Назначение | Проект |
| --- | --- | --- |
| CPython | Среда исполнения | [Python](https://docs.python.org/3/license.html) |
| PySide6 и Qt | Интерфейс и резервный движок | [Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html) |
| python-vlc, libVLC и плагины VLC | Воспроизведение | [VideoLAN](https://www.videolan.org/legal.html) |
| FFmpeg 8.1.2 (LGPL-2.1-or-later) | Миниатюры и самопроверка | [FFmpeg](https://ffmpeg.org/legal.html) |
| PyInstaller | Упаковка | [PyInstaller](https://pyinstaller.org/en/stable/license.html) |
| pysubs2, keyring, defusedxml | Субтитры, связка ключей и XML | [Зависимости](pyproject.toml) |

This software uses code of FFmpeg licensed under the LGPLv2.1 or later. Отдельная утилита миниатюр собрана без изменений исходников, с отключёнными GPL и nonfree. Эта характеристика не распространяется на библиотеки Qt Multimedia или плагины VLC.

Каталог Legal/Upstream содержит материалы исходных пакетов (включая варианты лицензирования и уведомления компонентов, которые могли не попасть в сборку). Это не перечень применимых лицензий для каждого бинарного файла. Проверка соответствия сборок Qt, VLC и сторонних зависимостей исходникам не завершена.

TMDB — необязательный сервис. This product uses the TMDB API but is not endorsed or certified by TMDB.
