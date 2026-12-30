# Сборка на macOS

Активируйте окружение из README. Для проверки: `python -m pip install -e '.[dev,vlc]'`, затем `python -m pytest -q`.

## Сборка DMG

На Mac с Apple Silicon, Python 3.12, Xcode Command Line Tools и VLC 3
в /Applications, из корня проекта:

1. `python -m pip install -e '.[vlc]'`
2. `python -m pip install --target build/packaging pyinstaller==6.22.3`. Установите `python -m pip install --target build/target14/qt PySide6==6.9.3`. Поместите архивы VLC 3.0.24 и FFmpeg 8.1.2 из `macos/upstream.json` в `build/license-sources/verified`, сверьте SHA-256 до распаковки. Распакуйте оба в build/target14. В build/target14/ffmpeg-8.1.2 выполните:

   ```sh
   export MACOSX_DEPLOYMENT_TARGET=14.0
   ./configure --disable-autodetect --disable-network --disable-doc --disable-ffplay --disable-ffprobe --disable-debug --disable-encoders --enable-encoder=png,mpeg4,wrapped_avframe --enable-zlib --enable-videotoolbox --disable-gpl --disable-nonfree
   make -j8 ffmpeg
   ```

   Вернитесь в корень проекта и подготовьте runtime и licenses по инструкции ниже.
3. `python macos/freeze.py` выводит путь к новой папке сборки.
4. Установите Meson и Ninja, положите dav1d-1.5.4.tar.xz и ffmpeg-7.1.1.tar.xz из манифеста в build/license-sources/verified.
   Запустите `python macos/build_vlc.py`. Последняя строка — путь VLC_BUILD к дереву сборки. Сохраните его до завершения упаковки.
   Установите CMake 3.31.6. Для MKV, звука и UPnP поместите архивы utfcpp,
   ebml, matroska, ogg, opus, flac, vorbis и upnp из манифеста в
   build/license-sources/verified. В свежем дереве сборки выполните
   `python macos/build_media.py VLC_BUILD mkv audio upnp`. Патчи UPnP
   берутся из contrib/src/upnp дерева VLC. При смене параметров сборки
   начните со свежего дерева VLC, чтобы исключить повторное использование старых объектов.
   `PYTHONPATH=build/target14/qt python macos/package.py ПАПКА VLC_BUILD` добавляет библиотеки, значок, каталог
   `Contents/Resources/Legal` и локальную подпись. Отчёт `native.json` проверяет минимальную версию arm64 и наличие обязательных зависимостей, но не доступность API на Sonoma.
5. `python macos/dmg.py ПАПКА` создаёт образ и проверяет его. Ранее
   собранные файлы этой версии нужно предварительно переместить.

Автономный тест: `"ПАПКА/PyVLC Pro.app/Contents/MacOS/PyVLC Pro" --self-test`.
Тест использует временные настройки, создаёт видео и переключает полный экран.

### Внутренний образ и проверка зависимостей

Сборка создаёт только тестовый образ в `ПАПКА/internal`. Он не предназначен
для публикации. Для каждой попытки используйте новую папку из шага 3.
Проверка ищет путь текущего домашнего каталога в обычных файлах, но не
проверяет содержимое вложенных архивов. Контрольные суммы: `ПАПКА/bundle-sha256.json`.

Используйте CPython 3.12.8 и python-3.12.8-macos11.pkg с python.org
(SHA-256 c411b5372d563532f5e6b589af7eb16e95613d61bd5af7bfe78563467130bbff).
Проверьте `pkgutil --check-signature python-3.12.8-macos11.pkg` (Python Software Foundation),
затем `pkgutil --expand-full python-3.12.8-macos11.pkg build/target14/runtime`.
В build/target14/licenses нужны тексты лицензий Qt Base 6.9.3 (GPLv3, LGPLv3),
PySide 6.9.3 (LGPLv3), OpenSSL 3.0.15 и FFmpeg 7.1.1 (LGPL 2.1).
В `macos/upstream.json` перечислены архивы Qt/PySide 6.9.3 и кандидаты из рецептов VLC 3.0.24.
Сохраните их в `build/license-sources/verified` под именем filename или последней частью URL.
Сверяйте sha256 для Qt, VLC и FFmpeg, sha512 для архивов из contrib.
Проверьте статусы missing в Legal/review.json. Совпадение хеша не доказывает состав бинарного плагина.
Ядро libVLC и базовые плагины собираются из архива 3.0.24. Для остальных
плагинов и ресурсов используется VLC.app 3.0.24. Происхождение каждого
плагина указано в vlc_origin в Legal/review.json. Для adaptive и RTP
сохраняются готовые модули из-за отключённого libgcrypt в базовой сборке.
Исключены QtPdf, macosx, osx_notifications и кодировщики x264, x26410b, x265.
Список vlc-contrib-candidates.json не подтверждает статическую линковку.
До сверки зависимостей готовых модулей этот гибридный образ не публикуйте.

Для сравнения с avcodec из VLC.app добавьте `--vendor-avcodec` после VLC_BUILD
при упаковке. Завершающий шаг build_vlc.py пересобирает swscale с FFmpeg 7.1.1
для снижения пикового расхода памяти. Это не подтверждает происхождение бинарных файлов Qt.
Плагин avcodec (включая avformat) использует статические библиотеки
FFmpeg 8.1.2 из шага 2. Эта конфигурация ограничивает кодирование и сетевые
протоколы FFmpeg. Не считать её эквивалентной VLC.app без проверки потоков.
Для AV1 используется dav1d 1.5.4. В Legal/qt-inventory.json перечислены
фреймворки и плагины Qt, предполагаемые пакеты исходников и уведомления.
Отдельно проверяйте Qt Virtual Keyboard (в архиве есть GPL-3.0-only,
не считать весь Qt пакетом LGPL), PySide, Shiboken и FFmpeg Qt 7.1.1.
Сверьте сборки с исходниками и протестируйте замену библиотек перед выпуском.

Перед релизом проверьте review.json в каталоге Legal, дополните лицензии
PySide6, Shiboken, Qt и нативных зависимостей. Сверьте плагины и ресурсы
VLC 3.0.24, FFmpeg 8.1.2 и отдельный FFmpeg 7.1.1
в Qt Multimedia. Подготовьте соответствующие исходники и инструкции сборки
для всех компонентов, которым это требуется. Наличие отчёта не означает
готовность к распространению.

## Приложение macOS для разработки

После установки зависимостей выполните `python macos/build.py` с установленными
Xcode Command Line Tools. Запустите `open "dist/PyVLC Pro.app"` для регистрации
в Finder. Доступны «Открыть в приложении», управление через MediaPlayer
и «Настройки → Клавиши управления». Сборка с локальной подписью использует
абсолютные пути текущего Mac. После переноса проекта или Python пересоберите её.
Запуск через Python без .app не подключает системные медиакоманды.

Рабочий код расположен в `src/pyvlc_pro`. Движок Qt Multimedia и очередь
находятся в `core/engine.py` и `core/playlist.py`, настройки в `core/settings.py`,
виджеты в `ui/`. Архивные реализации для сборки не нужны.
Ссылки с учётными данными, параметрами запроса или фрагментом доступны
в текущем сеансе и не сохраняются в истории и очереди при выходе.

Образ для локального тестирования подписан ad hoc, не заверен Apple. Перед распространением проверьте [сторонние компоненты](../THIRD_PARTY_NOTICES.md).
