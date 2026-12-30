"""Assemble an ad-hoc signed Apple Silicon app from a fresh freeze directory."""

import plistlib
import shutil
import subprocess
import sys
from pathlib import Path
from bundle_info import info
from release_audit import audit, collect
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtGui import QImage, QPainter

root = Path(__file__).resolve().parents[1]
stage = Path(sys.argv[1]).resolve()
app = stage / "PyVLC Pro.app"
contents = app / "Contents"
libs = contents / "Frameworks"
resources = contents / "Resources"


def run(*args):
    subprocess.run(args, check=True)


meta = plistlib.loads((contents / "Info.plist").read_bytes())
meta.update(info)
meta["CFBundleIconFile"] = "Player.icns"
meta["LSMinimumSystemVersion"] = "14.0"
(contents / "Info.plist").write_bytes(plistlib.dumps(meta))
icons = stage / "Player.iconset"
icons.mkdir(exist_ok=True)
renderer = QSvgRenderer(str(root / "macos/icon.svg"))
assert renderer.isValid()
for n in (16, 32, 128, 256, 512):
    for mult, suffix in ((1, ""), (2, "@2x")):
        image = QImage(n * mult, n * mult, QImage.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        assert image.save(str(icons / f"icon_{n}x{n}{suffix}.png"))
run("iconutil", "-c", "icns", icons, "-o", resources / "Player.icns")
run(
    "xcrun",
    "clang",
    "-dynamiclib",
    "-Wl,-install_name,@rpath/remote.dylib",
    "-DREMOTE_ONLY",
    "-fobjc-arc",
    "-framework",
    "Foundation",
    "-framework",
    "MediaPlayer",
    root / "macos/player.m",
    "-o",
    libs / "remote.dylib",
)
vlc = Path("/Applications/VLC.app/Contents/MacOS")
for name in ("lib", "plugins"):
    shutil.copytree(
        vlc / name,
        libs / "VLC" / name,
        symlinks=True,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("*.jar"),
    )
shutil.copytree(
    vlc / "share", resources / "VLCShare", symlinks=True, dirs_exist_ok=True
)
ffmpeg = next(
    (root / "build/packaging/imageio_ffmpeg/binaries").glob("ffmpeg-macos-aarch64-*")
)
(libs / "tools").mkdir(exist_ok=True)
shutil.copyfile(ffmpeg, libs / "tools/ffmpeg")
(libs / "tools/ffmpeg").chmod(0o755)
run("codesign", "--force", "--sign", "-", libs / "tools/ffmpeg")
binary = contents / "MacOS/PyVLC Pro"
rpath = "@executable_path/../Frameworks/VLC/lib"
if rpath not in subprocess.check_output(["otool", "-l", binary], text=True):
    run("install_name_tool", "-add_rpath", rpath, binary)
if len(sys.argv) == 3:
    replacement = Path(sys.argv[2]).resolve()
    library = libs / f"libpython{sys.version_info.major}.{sys.version_info.minor}.dylib"
    if (
        replacement.name != library.name
        or not library.is_file()
        or library.is_symlink()
    ):
        raise SystemExit("Expected a matching CPython shared library")
    shutil.copyfile(replacement, library)
    run("install_name_tool", "-id", "@rpath/" + library.name, library)
collect(contents, vlc, libs / "tools/ffmpeg")
run("codesign", "--force", "--deep", "--sign", "-", app)
run("codesign", "--verify", "--strict", "--deep", app)
audit(app)
print(app)
