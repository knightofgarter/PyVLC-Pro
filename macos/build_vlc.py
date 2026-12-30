"""Build the VLC core and dependency-free plugins, never install system-wide."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import sys

root = Path(__file__).resolve().parents[1]
name = "vlc-3.0.24.tar.xz"
archive = root / "build/license-sources/verified" / name
manifest = json.loads((root / "macos/upstream.json").read_text())
digest = next(i["sha256"] for i in manifest if i["url"].endswith("/" + name))
if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
    raise SystemExit("VLC source checksum mismatch")
work = Path(tempfile.mkdtemp(prefix="pyvlc-vlc.", dir="/private/tmp"))
with tarfile.open(archive) as src:
    src.extractall(work, filter="data")
source = work / "vlc-3.0.24"
print(source, flush=True)
env = dict(
    os.environ,
    MACOSX_DEPLOYMENT_TARGET="14.0",
    VLC_COMPILE_BY="PyVLC-Pro",
    VLC_COMPILE_HOST="build.invalid",
    PKG_CONFIG_LIBDIR="/nonexistent",
    lt_cv_sys_max_cmd_len="131072",
)
options = "--prefix=/opt/pyvlc --with-macosx-version-min=14.0 --disable-macosx --disable-osx-notifications --disable-qt --disable-skins2 --disable-xcb --disable-nls --disable-lua --disable-update-check --disable-avcodec --disable-avformat --disable-swscale --disable-postproc --disable-libgcrypt --disable-dbus --disable-dvdread --disable-dvdnav --disable-a52 --disable-mad --disable-dca --disable-live555 --disable-chromecast --disable-srt --disable-libplacebo --disable-archive --disable-sparkle --disable-maintainer-mode -C"
ff = work / "ffmpeg"
ff.symlink_to(root / "build/target14/ffmpeg-8.1.2", target_is_directory=True)
subprocess.run(["make", "libavutil/libavutil.pc"], cwd=ff, check=True)
env["PKG_CONFIG_PATH"] = str(ff / "libavutil")
archives = [ff / f"lib{x}/lib{x}.a" for x in ("avformat", "avcodec", "swresample", "avutil")]
frameworks = "-lz -framework VideoToolbox -framework CoreFoundation -framework CoreMedia -framework CoreVideo -framework CoreServices"
for key, libs in {
    "AVCODEC": archives[1:],
    "AVFORMAT": archives,
    "SWSCALE": [ff / "libswscale/libswscale.a", archives[-1]],
}.items():
    env[key + "_CFLAGS"] = f"-I{ff}"
    env[key + "_LIBS"] = " ".join(map(str, libs)) + " " + frameworks
    options = options.replace("--disable-" + key.lower(), "--enable-" + key.lower())
options += " --enable-merge-ffmpeg"
subprocess.run(["./configure", *options.split()], cwd=source, env=env, check=True)
for component in ("compat", "src", "lib", "modules"):
    subprocess.run(["make", "-j6", "-C", component], cwd=source, env=env, check=True)
item = next(i for i in manifest if i.get("recipe") == "dav1d")
dav = archive.parent / item["filename"]
if hashlib.sha512(dav.read_bytes()).hexdigest() != item["sha512"]:
    raise SystemExit("dav1d checksum mismatch")
with tarfile.open(dav) as src:
    src.extractall(work, filter="data")
headers = work / "dav1d-1.5.4"
out = work / "dav-build"
subprocess.run(["meson", "setup", out, headers, "--default-library", "static",
                "--buildtype", "release", "-Denable_tools=false", "-Denable_tests=false"],
               env=env, check=True)
subprocess.run(["meson", "compile", "-C", out, "-j6"], env=env, check=True)
subprocess.run(["make", "-C", "modules", "libdav1d_plugin.la",
                f"DAV1D_CFLAGS=-I{headers}/include -I{out}/include",
                f"DAV1D_LIBS={out}/src/libdav1d.a"], cwd=source, env=env, check=True)
for plugin in ("avcodec", "swscale", "dav1d"):
    if not (source / "modules/.libs" / f"lib{plugin}_plugin.dylib").is_file():
        raise SystemExit(f"Missing source-built {plugin}")
subprocess.run([sys.executable, root / "macos/build_scale.py", source], check=True)
print(source)
