#!/bin/bash
set -eu
export PATH="/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/3.12/bin:/usr/bin:/bin:/usr/sbin:/sbin"
cd "$(dirname "$0")"
target="$HOME/Applications/PyVLC Pro.app"
support="$HOME/Library/Application Support/PyVLC Pro/SourceBuilds"
if [[ -e "$target" || -L "$target" ]]; then
    echo "Уже существует $target. Установка отменена."
    exit 1
fi
if ! command -v python3.12 >/dev/null; then
    export PATH="$HOME/.pyenv/shims:$HOME/.pyenv/bin:$PATH"
fi
python3.12 --version
xcrun --find clang
echo "PyVLC Pro • GPL-3.0-or-later • см. LICENSE и THIRD_PARTY_NOTICES.md"
echo "Для libVLC нужен VLC 3 в /Applications. Для миниатюр нужен FFmpeg."
echo "Исходники и окружение останутся в $support. Не удаляйте их после установки."
read -r -p "Загрузить зависимости из PyPI, собрать и установить в $target? [y/N] " reply
[[ "$reply" == y ]] || exit 0
mkdir -p "$support" "$HOME/Applications"
work=$(mktemp -d "$support/release.XXXXXXXX")
cp -R src macos pyproject.toml LICENSE THIRD_PARTY_NOTICES.md "$work/"
cd "$work"
python3.12 -m venv .venv
.venv/bin/python -m pip install '.[vlc]'
.venv/bin/python macos/build.py
codesign --verify --strict "dist/PyVLC Pro.app"
mkdir "$target"
ditto "dist/PyVLC Pro.app" "$target"
echo "Готово: $target"
