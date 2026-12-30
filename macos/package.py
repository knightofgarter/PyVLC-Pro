"""Assemble an ad-hoc signed Apple Silicon app from a fresh freeze directory."""

import plistlib
import shutil
import subprocess
import sys
from pathlib import Path
from bundle_info import info
from release_audit import audit, collect
from qt_inventory import inventory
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
source_build = Path(sys.argv[2]).resolve()
if (source_build / "src/revision.txt").read_text().strip() != (
    root / "build/target14/vlc-3.0.24/src/revision.txt"
).read_text().strip():
    raise SystemExit("Wrong VLC revision")
if (
    plistlib.loads((vlc.parent / "Info.plist").read_bytes())[
        "CFBundleShortVersionString"
    ]
    != "3.0.24"
):
    raise SystemExit("Expected matching VLC 3.0.24 plugins")
# Keep excluded files outside the signed bundle for inspection.
for folder in (libs, resources):
    for name in (
        "QtPdf",
        "QtPdf.framework",
        "PySide6/Qt/plugins/imageformats/libqpdf.dylib",
    ):
        path = folder / name
        if path.is_symlink() or path.exists():
            shutil.move(path, stage / ("excluded-" + folder.name + "-" + path.name))
native = libs / "VLC/lib"
native.mkdir(parents=True)
for module, name, major in (("lib", "libvlc", 5), ("src", "libvlccore", 9)):
    filename = f"{name}.{major}.dylib"
    shutil.copyfile(source_build / module / ".libs" / filename, native / filename)
    (native / (name + ".dylib")).symlink_to(filename)
plugins = libs / "VLC/plugins"
plugins.mkdir()
excluded = {"macosx", "osx_notifications", "x264", "x26410b", "x265"}
origins = {}
for installed in sorted((vlc / "plugins").glob("lib*_plugin.dylib")):
    if installed.name[3 : -len("_plugin.dylib")] in excluded:
        continue
    built = source_build / "modules/.libs" / installed.name
    # The minimal build lacks optional crypto support for these modules.
    local = built.is_file() and (
        (source_build / "streams-built").is_file()
        or installed.name
        not in {
            "libadaptive_plugin.dylib",
            "librtp_plugin.dylib",
            "libstream_out_rtp_plugin.dylib",
        }
    )
    if (
        installed.name == "libavcodec_plugin.dylib"
        and "--vendor-avcodec" in sys.argv[3:]
    ):
        local = False
    origins[installed.name] = "source" if local else "VLC.app"
    shutil.copyfile(built if local else installed, plugins / installed.name)
if not origins or "source" not in origins.values():
    raise SystemExit("Missing source-built plugins")
if "--require-source" in sys.argv[3:] and (
    len(origins) != 330 or set(origins.values()) != {"source"}
):
    raise SystemExit("Incomplete VLC source build")
share = resources / "VLCShare"
luac = source_build.parent / "media-deps/lua-5.1.5/src/luac"
for item in (vlc / "share").rglob("*"):
    if not item.is_file():
        continue
    relative = item.relative_to(vlc / "share")
    target = share / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    original = source_build / "share" / relative
    if item.suffix == ".luac":
        run(luac, "-s", "-o", target, original.with_suffix(".lua"))
    elif item.suffix == ".mo":
        shutil.copyfile(source_build / "po" / (relative.parts[1] + ".gmo"), target)
    else:
        shutil.copyfile(original, target)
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
collect(contents, vlc, libs / "tools/ffmpeg", origins)
inventory(contents, resources / "Legal")
run("codesign", "--force", "--deep", "--sign", "-", app)
run("codesign", "--verify", "--strict", "--deep", app)
audit(app)
check(app)
print(app)
