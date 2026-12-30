"""Assemble an ad-hoc signed Apple Silicon app from a fresh freeze directory."""

import plistlib
import shutil
import subprocess
import sys
from pathlib import Path
from bundle_info import info
from release_audit import audit, collect
from check_native import check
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
    "-mmacosx-version-min=14.0",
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
        # VLC desktop UI and legacy notifications require Sparkle and Growl.
        ignore=shutil.ignore_patterns(
            "*.jar", "libmacosx_plugin.dylib", "libosx_notifications_plugin.dylib"
        ),
    )
shutil.copytree(
    vlc / "share", resources / "VLCShare", symlinks=True, dirs_exist_ok=True
)
ffmpeg = root / "build/target14/ffmpeg-8.1.2/ffmpeg"
if not ffmpeg.is_file():
    raise SystemExit("Build the preview tool first; see docs/BUILD.md")
(libs / "tools").mkdir(exist_ok=True)
shutil.copyfile(ffmpeg, libs / "tools/ffmpeg")
(libs / "tools/ffmpeg").chmod(0o755)
run("codesign", "--force", "--sign", "-", libs / "tools/ffmpeg")
binary = contents / "MacOS/PyVLC Pro"
rpath = "@executable_path/../Frameworks/VLC/lib"
if rpath not in subprocess.check_output(["otool", "-l", binary], text=True):
    run("install_name_tool", "-add_rpath", rpath, binary)
if sys.version_info[:3] != (3, 12, 8):
    raise SystemExit("Use CPython 3.12.8 for the matching frozen standard library")
runtime = root / "build/target14/runtime/Python_Framework.pkg/Payload/Versions/3.12"
extensions = libs / "python3__dot__12/lib-dynload"
if not extensions.is_dir():
    raise SystemExit("Cannot locate Python extension modules")
for target in [
    libs / "libpython3.12.dylib",
    libs / "libssl.3.dylib",
    libs / "libcrypto.3.dylib",
    *extensions.glob("*.so"),
]:
    if target.is_symlink() or not target.is_file():
        raise SystemExit(f"Unexpected extension layout: {target}")
    source = runtime / "lib" / target.name
    if target.suffix == ".so":
        source = runtime / "lib/python3.12/lib-dynload" / target.name
    run("lipo", source, "-thin", "arm64", "-output", target)
    if target.suffix == ".dylib":
        run("install_name_tool", "-id", "@rpath/" + target.name, target)
    for dep in ("libcrypto.3.dylib", "libssl.3.dylib"):
        if target.name != dep:
            run(
                "install_name_tool",
                "-change",
                "/Library/Frameworks/Python.framework/Versions/3.12/lib/" + dep,
                "@executable_path/../Frameworks/" + dep,
                target,
            )
# python.org statically links liblzma in _lzma.
if (libs / "liblzma.5.dylib").is_file():
    shutil.move(libs / "liblzma.5.dylib", stage / "unused-liblzma.5.dylib")
    if (resources / "liblzma.5.dylib").is_symlink():
        shutil.move(resources / "liblzma.5.dylib", stage / "unused-lzma-link")
collect(contents, vlc, libs / "tools/ffmpeg")
run("codesign", "--force", "--deep", "--sign", "-", app)
run("codesign", "--verify", "--strict", "--deep", app)
audit(app)
check(app)
print(app)
