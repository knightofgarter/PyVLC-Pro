# Сборка на macOS

Активируйте окружение из README. Для проверки: `python -m pip install -e '.[dev,vlc]'`, затем `python -m pytest -q`.

## Сборка DMG

В архиве upstream для 1.0.0 папку verified поместите в build/license-sources,
licenses — в build/target14. Для libmysofa 1.2.1 комплект содержит только
исходники, без тестовых данных и правил установки демонстрационных SOFA.
Изменение описано в macos/source_kit.py. Код библиотеки не изменялся.
Для модулей VLC применяются патчи из contrib/src дерева VLC 3.0.24;
конкретные команды и флаги приведены в macos/build_media.py.
При замене динамических библиотек используйте копию .app, совместимую ABI
arm64 и сохраните относительные пути. Локально переподпишите изменённую
копию командой `codesign --force --deep --sign - "PyVLC Pro.app"`.
Проверьте подпись и выполните --self-test. Не отключайте Gatekeeper.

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
   Установите CMake 3.31.6, autoconf и pkg-config. Поместите архивы из манифеста
   и automake-1.16.5.tar.gz, libtool-2.6.2.tar.gz, gettext-0.22.tar.gz с ftp.gnu.org
   в build/license-sources/verified. Проверка инструментов — по extras/tools/SHA512SUMS.
   Замените VLC_BUILD и ПАПКА абсолютными путями без пробелов. Каждый вызов
   изолирует параметры компилятора. Начинайте с чистого дерева VLC.

   ```sh
   python macos/build_autotools.py VLC_BUILD automake libtool gettext
   python macos/build_media.py VLC_BUILD mkv audio upnp
   python macos/build_media.py VLC_BUILD speex speexdsp samplerate dvdread dvdnav twolame mpg123 nfs mad taglib theora
   python macos/build_media.py VLC_BUILD png jpeg faad2 gme dvbpsi kate libxml2 ncurses
   python macos/build_media.py VLC_BUILD crypto streams ssh2 modplug goom fribidi freetype2 harfbuzz ass
   python macos/build_media.py VLC_BUILD tls
   python macos/build_media.py VLC_BUILD protobuf bluray librist srt aom mpcdec libarchive lua live555 vpx
   python macos/build_media.py VLC_BUILD shout chromaprint spatialaudio postproc asdcplib sidplay2 zvbi
   PYTHONPATH=build/target14/qt python macos/package.py ПАПКА VLC_BUILD --require-source
   python macos/check_qt.py ПАПКА
   ```

   Упаковка добавляет библиотеки, значок, каталог
   `Contents/Resources/Legal` и локальную подпись. Отчёт `native.json` проверяет минимальную версию arm64 и наличие обязательных зависимостей, но не доступность API на Sonoma.
5. `python macos/dmg.py ПАПКА` создаёт образ и проверяет его. Ранее
   собранные файлы этой версии нужно предварительно переместить.

Автономный тест: `"ПАПКА/PyVLC Pro.app/Contents/MacOS/PyVLC Pro" --self-test`.
Тест использует временные настройки, создаёт видео и переключает полный экран.

### Внутренний образ и проверка зависимостей

По умолчанию создаётся тестовый образ в `ПАПКА/internal`. Для кандидата
используйте `python macos/dmg.py ПАПКА --candidate`: проверяются также
идентификаторы файлов Qt и происхождение плагинов. Для каждой попытки
используйте новую папку из шага 3. Сборка архива зависимостей:
`python macos/source_kit.py ПАПКА`. Для этого дополнительно положите в
verified архивы из macos/python_sources.json и qt-n7.1.1.tar.gz из
https://github.com/FFmpeg/FFmpeg/archive/refs/tags/n7.1.1.tar.gz.
Сценарии Qt из qt/ архива upstream поместите в dist/release-1.0/review/qt/.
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
VLC.app 3.0.24 задаёт список файлов. В строгом режиме оба ядра, все 330
плагинов и ресурсы берутся из дерева исходников. Lua компилируется локально.
Происхождение плагинов указано в vlc_origin в Legal/review.json.
Исключены QtPdf, macosx, osx_notifications и кодировщики x264, x26410b, x265.
Список vlc-contrib-candidates.json не подтверждает статическую линковку.
Режим без --require-source допускает готовые модули только для разработки.
Для postproc отдельно собирается FFmpeg 7.1.1 с --enable-gpl.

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
