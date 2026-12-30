# Сборка на macOS

Активируйте окружение из README. Для проверки: `python -m pip install -e '.[dev,vlc]'`, затем `python -m pytest -q`.

## Сборка DMG

На Mac с Apple Silicon, Python 3.12, Xcode Command Line Tools и VLC 3
в /Applications, из корня проекта:

1. `python -m pip install -e '.[vlc]'`
2. `python -m pip install --target build/packaging pyinstaller==6.22.3 imageio-ffmpeg==0.8.2`
3. `python macos/freeze.py` выводит путь к новой папке сборки.
4. `python macos/package.py ПАПКА` добавляет библиотеки, значок и подпись.
5. `python macos/dmg.py ПАПКА` создаёт образ и проверяет его. Ранее
   собранные файлы этой версии нужно предварительно переместить.

Автономный тест: `"dist/1.0.0/PyVLC Pro.app/Contents/MacOS/PyVLC Pro" --self-test`.
Тест использует временные настройки, создаёт видео и переключает полный экран.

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
