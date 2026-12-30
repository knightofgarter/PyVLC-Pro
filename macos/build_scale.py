"""Build only the static scaling libraries for VLC, independently of the decoder."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

root = Path(__file__).resolve().parents[1]
source = Path(sys.argv[1]).resolve()
name = "ffmpeg-7.1.1.tar.xz"
archive = root / "build/license-sources/verified" / name
manifest = json.loads((root / "macos/upstream.json").read_text())
digest = next(i["sha256"] for i in manifest if i["url"].endswith("/" + name))
if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
    raise ValueError(name)
ff = source.parent / "ffmpeg-7.1.1"
if ff.exists():
    raise FileExistsError(ff)
with tarfile.open(archive) as src:
    src.extractall(source.parent, filter="data")
env = dict(os.environ, MACOSX_DEPLOYMENT_TARGET="14.0")
subprocess.run(
    [
        "./configure",
        "--disable-autodetect",
        "--disable-network",
        "--disable-programs",
        "--disable-doc",
        "--disable-debug",
        "--disable-everything",
        "--disable-avcodec",
        "--disable-avformat",
        "--disable-avdevice",
        "--disable-avfilter",
        "--disable-swresample",
        "--disable-postproc",
        "--enable-swscale",
    ],
    cwd=ff,
    env=env,
    check=True,
)
subprocess.run(["make", "-j6"], cwd=ff, env=env, check=True)
subprocess.run(
    [
        "make",
        "-C",
        source / "modules",
        "-j6",
        "libswscale_plugin.la",
        "-W",
        "video_chroma/swscale.c",
        "-W",
        "codec/avcodec/chroma.c",
        f"SWSCALE_CFLAGS=-I{ff}",
        f"SWSCALE_LIBS={ff}/libswscale/libswscale.a {ff}/libavutil/libavutil.a",
    ],
    env=env,
    check=True,
)
