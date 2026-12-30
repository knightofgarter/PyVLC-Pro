"""Build selected VLC 3 plugins in a fresh VLC build tree."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

root = Path(__file__).resolve().parents[1]
source = Path(sys.argv[1]).resolve()
work = source.parent / "media-deps"
work.mkdir(exist_ok=True)
prefix = work / "install"
manifest = json.loads((root / "macos/upstream.json").read_text())
env = dict(
    os.environ,
    MACOSX_DEPLOYMENT_TARGET="14.0",
    PKG_CONFIG_LIBDIR=str(prefix / "lib/pkgconfig"),
    PKG_CONFIG_PATH="",
)


def run(*args, cwd=work):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def build(recipe, *options):
    entry = next(x for x in manifest if x.get("recipe") == recipe)
    archive = root / "build/license-sources/verified" / entry["filename"]
    if hashlib.sha512(archive.read_bytes()).hexdigest() != entry["sha512"]:
        raise ValueError(recipe)
    src = work / archive.name[:-7]
    if not src.exists():
        with tarfile.open(archive) as tar:
            tar.extractall(work, filter="data")
    if recipe == "upnp":
        for patch in ("libtool-nostdlib-workaround", "miniserver"):
            marker = work / (patch + ".done")
            if not marker.exists():
                run(
                    "patch",
                    "-p1",
                    "-i",
                    source / "contrib/src/upnp" / (patch + ".patch"),
                    cwd=src,
                )
                marker.touch()
    target = work / recipe
    run(
        "cmake",
        "-S",
        src,
        "-B",
        target,
        "-DCMAKE_BUILD_TYPE=Release",
        "-DFETCHCONTENT_FULLY_DISCONNECTED=ON",
        "-DBUILD_SHARED_LIBS=OFF",
        "-DBUILD_TESTING=OFF",
        "-DCMAKE_OSX_DEPLOYMENT_TARGET=14.0",
        f"-DCMAKE_INSTALL_PREFIX={prefix}",
        f"-DCMAKE_PREFIX_PATH={prefix}",
        "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/usr/local",
        *options,
    )
    run("cmake", "--build", target, "--parallel", "6", "--target", "install")


def plugin(name, key, *libs, flags=""):
    paths = [prefix / "lib" / ("lib" + lib + ".a") for lib in libs]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    run(
        "make",
        "-C",
        source / "modules",
        "-j6",
        f"lib{name}_plugin.la",
        (
            f"{key}_CFLAGS=-I{prefix}/include {flags}"
            if key != "mkv"
            else f"CFLAGS_mkv=-I{prefix}/include"
        ),
        (key + "_LIBS=" if key != "mkv" else "LIBS_mkv=") + " ".join(map(str, paths)),
    )
    if not (source / "modules/.libs" / f"lib{name}_plugin.dylib").exists():
        raise RuntimeError(name)


if "mkv" in sys.argv[2:]:
    build("utfcpp", "-DUTF8_TESTS=OFF", "-DUTF8_SAMPLES=OFF")
    build("ebml")
    build("matroska")
    plugin("mkv", "mkv", "matroska", "ebml")
if "audio" in sys.argv[2:]:
    build("ogg")
    plugin("mux_ogg", "OGG", "ogg")
    build("opus", "-DOPUS_BUILD_PROGRAMS=OFF")
    plugin(
        "opus",
        "OPUS",
        "opus",
        "ogg",
        flags=f"-I{prefix}/include/opus -DOPUS_HAVE_OPUS_PROJECTION_H",
    )
    build("flac", "-DBUILD_PROGRAMS=OFF", "-DBUILD_EXAMPLES=OFF", "-DBUILD_CXXLIBS=OFF")
    plugin("flac", "FLAC", "FLAC", "ogg")
    build("vorbis")
    plugin("vorbis", "VORBIS", "vorbisenc", "vorbis", "ogg")
    plugin("ogg", "OGG", "vorbis", "ogg", flags="-DHAVE_LIBVORBIS")
    plugin("oggspots", "OGGSPOTS", "ogg")
if "upnp" in sys.argv[2:]:
    build(
        "upnp",
        "-DUPNP_BUILD_SHARED=OFF",
        "-DUPNP_BUILD_SAMPLES=OFF",
        "-DUPNP_ENABLE_IPV6=ON",
    )
    plugin("upnp", "UPNP", "upnp", "ixml", flags=f"-I{prefix}/include/upnp")
