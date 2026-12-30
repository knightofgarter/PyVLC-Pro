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
    PKG_CONFIG_PATH=str(root / "macos/sdk"),
)


def run(*args, cwd=work):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def build(recipe, *options):
    entry = next(x for x in manifest if x.get("recipe") == recipe)
    archive = root / "build/license-sources/verified" / entry["filename"]
    data = archive.read_bytes()
    code_only = (
        recipe == "mysofa"
        and hashlib.sha256(data).hexdigest()
        == "3d2cea020472426e88bbdd9f40796d4a0a9b428912c64960ba932771cac3c5c0"
    )
    if not code_only and hashlib.sha512(data).hexdigest() != entry["sha512"]:
        raise ValueError(recipe)
    with tarfile.open(archive) as tar:
        folder = Path(tar.next().name).parts[0]
    if folder in ("/", ".."):
        raise ValueError(folder)
    src = work / folder
    if not src.exists() or (
        recipe == "live555" and not (work / "live-extracted").exists()
    ):
        with tarfile.open(archive) as tar:
            if recipe == "live555":
                tar.extractall(
                    work,
                    members=(x for x in tar if x.isfile() or x.isdir()),
                    filter="data",
                )
                (work / "live-extracted").touch()
            else:
                tar.extractall(work, filter="data")
    if recipe in {"sidplay2", "asdcplib", "zvbi"}:
        import re

        tools = source.parent / "gnu/tools"
        env["LIBTOOLIZE"] = str(tools / "bin/libtoolize")
        env.update(
            PATH=f"{tools}/bin:" + env["PATH"],
            ACLOCAL_PATH=f"{tools}/share/aclocal:/opt/homebrew/share/aclocal",
        )
        patches = source / "contrib/src" / recipe
        for name in re.findall(
            r"/" + recipe + r"/([^\s]+\.patch)", (patches / "rules.mak").read_text()
        ):
            if "win32" in name or recipe == "zvbi":
                continue
            marker = work / (name + ".done")
            if not marker.exists():
                run("patch", "-p1", "-i", patches / name, cwd=src)
                marker.touch()
        dirs = (
            [
                ".",
                "libsidplay",
                "resid",
                "builders/resid-builder",
                "builders/hardsid-builder",
                "libsidutils",
            ]
            if recipe == "sidplay2"
            else ["."]
        )
        for sub in dirs:
            run(
                "autoreconf",
                "-fiv",
                *(["-I", "unix"] if recipe == "sidplay2" else []),
                cwd=src / sub,
            )
        run(
            "./configure",
            f"--prefix={prefix}",
            "--disable-shared",
            "--enable-static",
            *options,
            cwd=src,
        )
        params = ["bin_PROGRAMS="] if recipe == "asdcplib" else []
        run("make", "-j5", *params, cwd=src)
        run("make", "install", *params, cwd=src)
        return
    if recipe in {"live555", "lua"}:
        patches = {
            "live555": ["expose_server_string", "file-offset-bits-64"],
            "lua": [
                "0004-Fix-stack-overflow-in-vararg-functions",
                "lua-noreadline",
                "no-dylibs",
                "luac-32bits",
                "no-localeconv",
            ],
        }
        for name in patches[recipe]:
            marker = work / (recipe + name + ".done")
            if not marker.exists():
                run(
                    "patch",
                    "-p1",
                    "-i",
                    source / f"contrib/src/{recipe}/{name}.patch",
                    cwd=src,
                )
                marker.touch()
        if recipe == "lua":
            run(
                "make",
                "-C",
                "src",
                "-j5",
                "liblua.a",
                "MYCFLAGS=-DLUA_USE_MACOSX",
                cwd=src,
            )
            run("make", "-C", "src", "luac", cwd=src)
            run("cp", src / "src/liblua.a", prefix / "lib")
            plugin("lua", "LUA", "lua", flags=f"-I{src}/src")
        else:
            run("sh", "genMakefiles", "macosx-catalina", cwd=src)
            dirs = [
                "liveMedia",
                "groupsock",
                "BasicUsageEnvironment",
                "UsageEnvironment",
            ]
            for sub in dirs:
                run(
                    "make",
                    "-j6",
                    "EXTRA_LDFLAGS=-DNO_OPENSSL=1",
                    "LIBRARY_LINK=ar rcs ",
                    cwd=src / sub,
                )
            flags = " ".join(f"-I{src}/{x}/include" for x in dirs)
            libs = " ".join(str(src / x / f"lib{x}.a") for x in dirs)
            run(
                "make",
                "-C",
                source / "modules",
                "liblive555_plugin.la",
                f"CXXFLAGS_live555={flags} -std=c++20 -DNO_OPENSSL=1",
                f"LIBS_live555={libs}",
            )
        return
    if recipe == "vpx":
        run(
            "./configure",
            "--target=arm64-darwin24-gcc",
            "--disable-examples",
            "--disable-tools",
            "--disable-unit-tests",
            "--enable-vp9-highbitdepth",
            "--disable-docs",
            f"--prefix={prefix}",
            cwd=src,
        )
        run("make", "-j6", cwd=src)
        run("make", "install", cwd=src)
        plugin("vpx", "VPX", "vpx")
        return
    if recipe == "aribb24":
        files = ["aribb24", "decoder", "parser", "md5", "drcs"]
        run(
            "cc",
            "-O2",
            "-fvisibility=hidden",
            "-DHAVE_PNG",
            "-DHAVE_VASPRINTF",
            "-Isrc",
            f"-I{prefix}/include",
            "-c",
            *(f"src/{x}.c" for x in files),
            cwd=src,
        )
        run(
            "ar",
            "rcs",
            prefix / "lib/libaribb24.a",
            *(f"{x}.o" for x in files),
            cwd=src,
        )
        run("cp", "-R", src / "src/aribb24", prefix / "include")
        return
    if (src / "configure").exists() and recipe in {
        "speex",
        "speexdsp",
        "dvdread",
        "dvdnav",
        "samplerate",
        "theora",
        "twolame",
        "mpg123",
        "dvbpsi",
        "jpeg",
        "kate",
        "aribb24",
        "gpg-error",
        "gcrypt",
        "ssh2",
        "modplug",
        "goom",
        "fribidi",
        "ass",
        "gmp",
        "nettle",
        "gnutls",
        "shout",
        "bluray",
    }:
        run(
            "./configure",
            f"--prefix={prefix}",
            "--disable-shared",
            "--enable-static",
            *options,
            cwd=src,
        )
        if recipe == "goom":
            run("make", "-C", "src", "install", cwd=src)
            return
        run("make", "-j5", cwd=src)
        run("make", "install", cwd=src)
        return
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
    if recipe == "mpcdec":
        import re

        patches = source / "contrib/src/mpcdec"
        for name in re.findall(
            r"/mpcdec/([^\s]+\.patch)", (patches / "rules.mak").read_text()
        ):
            marker = work / (name + ".done")
            if not marker.exists():
                run("patch", "-p1", "-i", patches / name, cwd=src)
                marker.touch()
    target = work / recipe
    if recipe == "protobuf":
        src = src / "cmake"
    if recipe in {"librist", "bluray"}:
        run(
            "meson",
            "setup",
            "--reconfigure" if target.exists() else "--buildtype=release",
            "--default-library=static",
            "--wrap-mode=nodownload",
            f"--prefix={prefix}",
            *options,
            target,
            src,
        )
        run("meson", "compile", "-j5", "-C", target)
        run("meson", "install", "-C", target)
        return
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


def plugin(name, key, *libs, flags="", extra=()):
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
        *extra,
        f"am_lib{name}_plugin_la_rpath=-rpath /opt/pyvlc/lib/vlc/plugins",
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

for recipe in sys.argv[2:]:
    if recipe == "asdcplib":
        build(
            recipe,
            "--enable-freedist",
            "--enable-dev-headers",
            f"--with-nettle={prefix}",
        )
        plugin(
            "dcp",
            "ASDCP",
            "asdcp",
            "kumu",
            "nettle",
            "gcrypt",
            "gpg-error",
            extra=(
                f"libdcp_plugin_la_CPPFLAGS=$(AM_CPPFLAGS) -I{prefix}/include -DASDCPLIB_FACTORY=1",
                f"libdcp_plugin_la_LIBADD=-L{prefix}/lib -lasdcp -lkumu -lnettle -lgmp -lgcrypt -lgpg-error",
            ),
        )
    if recipe == "sidplay2":
        build(recipe, "CXXFLAGS=-O2 -std=c++98")
        plugin(
            "sid",
            "SID",
            "sidplay2",
            extra=(
                f"CPPFLAGS=-I../include -I{prefix}/include",
                f"LIBS_sid=-L{prefix}/lib -L{prefix}/lib/sidplay/builders -lsidplay2 -lresid-builder",
            ),
        )
    if recipe == "zvbi":
        build(
            recipe,
            "--disable-nls",
            "--without-x",
            "--disable-proxy",
            "--disable-dvb",
            "--disable-v4l",
        )
        plugin("zvbi", "ZVBI", "zvbi", "png16", extra=("LIBS=-lz -liconv",))
    if recipe == "spatialaudio":
        build("mysofa", "-DBUILD_TESTS=OFF", "-DBUILD_LIBMYSOFA_SHARED=OFF")
        build(recipe, f"-DMYSOFA_ROOT_DIR={prefix}", "-DHAVE_MIT_HRTF=OFF")
        plugin(
            "spatialaudio",
            "SPATIALAUDIO",
            "spatialaudio",
            "mysofa",
            extra=("LIBS=-lz",),
        )
    if recipe == "postproc":
        item = next(x for x in manifest if x["url"].endswith("/ffmpeg-7.1.1.tar.xz"))
        archive = root / "build/license-sources/verified/ffmpeg-7.1.1.tar.xz"
        if hashlib.sha256(archive.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(recipe)
        ff = work / "ffmpeg-7.1.1"
        if not ff.exists():
            with tarfile.open(archive) as tar:
                tar.extractall(work, filter="data")
        run(
            "./configure",
            "--disable-autodetect",
            "--disable-programs",
            "--disable-doc",
            "--disable-debug",
            "--disable-everything",
            "--enable-gpl",
            "--enable-postproc",
            cwd=ff,
        )
        run("make", "-j6", "libpostproc/libpostproc.a", "libavutil/libavutil.a", cwd=ff)
        run(
            "make",
            "-C",
            source / "modules",
            "libpostproc_plugin.la",
            f"POSTPROC_CFLAGS=-I{ff}",
            f"POSTPROC_LIBS={ff}/libpostproc/libpostproc.a {ff}/libavutil/libavutil.a",
        )
    if recipe == "protobuf":
        build(
            recipe,
            "-Dprotobuf_BUILD_TESTS=OFF",
            "-DCMAKE_CXX_STANDARD=14",
            "-DCMAKE_CXX_FLAGS=-include algorithm -include cstdint -include limits",
        )
        for name in ("stream_out_chromecast", "demux_chromecast"):
            plugin(
                name,
                "CHROMECAST",
                "protobuf-lite",
                extra=(
                    f"PROTOC={prefix}/bin/protoc",
                    f"CPPFLAGS=-I../include -I{prefix}/include",
                    "LIBS=-lz",
                ),
            )
    if recipe == "bluray":
        build(
            recipe,
            "-Dfreetype=enabled",
            "-Dlibxml2=enabled",
            "-Dfontconfig=disabled",
            "-Denable_tools=false",
        )
        plugin(
            "libbluray",
            "BLURAY",
            "bluray",
            "freetype",
            "png16",
            "xml2",
            extra=(
                "LIBS=-lz -liconv -framework CoreFoundation -framework DiskArbitration",
            ),
        )
    if recipe in {"srt", "librist"}:
        if recipe == "srt":
            build(
                recipe,
                "-DENABLE_SHARED=OFF",
                "-DUSE_ENCLIB=gnutls",
                "-DENABLE_APPS=OFF",
            )
        else:
            build(
                recipe,
                "-Dbuilt_tools=false",
                "-Dtest=false",
                "-Duse_nettle=true",
                "-Duse_mbedtls=false",
            )
        for name in (
            ("access_srt", "access_output_srt")
            if recipe == "srt"
            else ("rist", "access_output_rist")
        ):
            plugin(
                name,
                recipe.upper(),
                "srt" if recipe == "srt" else "rist",
                "gnutls",
                "hogweed",
                "nettle",
                "gmp",
                extra=(
                    "LIBS=-lc++ -lz -liconv -framework Security -framework CoreFoundation",
                ),
            )
    if recipe in {"live555", "lua", "vpx"}:
        build(recipe)
    if recipe == "tls":
        env.update(CPPFLAGS=f"-I{prefix}/include", LDFLAGS=f"-L{prefix}/lib")
        build("gmp", "--disable-assembly")
        build("nettle", "--disable-documentation")
        build(
            "gnutls",
            "--without-p11-kit",
            "--disable-cxx",
            "--disable-guile",
            "--disable-nls",
            "--disable-doc",
            "--disable-tools",
            "--disable-tests",
            "--with-included-libtasn1",
            "--with-included-unistring",
            "--without-idn",
        )
        env.pop("CPPFLAGS")
        env.pop("LDFLAGS")
        plugin(
            "gnutls",
            "GNUTLS",
            "gnutls",
            "hogweed",
            "nettle",
            "gmp",
            extra=("LIBS=-lz -liconv -framework Security -framework CoreFoundation",),
        )
    if recipe == "shout":
        build(
            recipe,
            "--disable-examples",
            "CFLAGS=-O2 -include stdlib.h -include stdio.h -include string.h",
        )
        plugin(
            "access_output_shout",
            "SHOUT",
            "shout",
            "vorbis",
            "theora",
            "ogg",
            "speex",
            "opus",
        )
    if recipe == "chromaprint":
        build(recipe, "-DFFT_LIB=vdsp", "-DBUILD_TOOLS=OFF")
        plugin(
            "stream_out_chromaprint",
            "CHROMAPRINT",
            "chromaprint",
            extra=("LIBS=-lc++ -framework Accelerate",),
        )
    if recipe == "aom":
        build(
            recipe,
            *[
                f"-DENABLE_{x}=OFF"
                for x in ("DOCS", "APPS", "EXAMPLES", "TOOLS", "TESTS")
            ],
        )
        plugin("aom", "AOM", "aom")
    if recipe == "mpcdec":
        build(recipe)
        plugin(
            "mpc",
            "MPC",
            "mpcdec",
            extra=(
                f"CPPFLAGS=-I../include -I{prefix}/include -DHAVE_MPC_MPCDEC_H",
                f"LIBS_mpc={prefix}/lib/libmpcdec.a",
            ),
        )
    if recipe == "libarchive":
        build(
            recipe,
            "-DENABLE_TEST=OFF",
            "-DENABLE_TAR=OFF",
            "-DENABLE_CPIO=OFF",
            "-DENABLE_CAT=OFF",
            "-DENABLE_OPENSSL=OFF",
            "-DENABLE_LIBXML2=OFF",
            "-DENABLE_ICONV=ON",
            "-DENABLE_ZSTD=OFF",
            "-DENABLE_LZ4=OFF",
        )
        plugin(
            "archive",
            "ARCHIVE",
            "archive",
            extra=("LIBS=-lz -lbz2 -llzma -liconv -lexpat",),
        )
    if recipe == "png":
        build(recipe, "-DPNG_SHARED=OFF", "-DPNG_TESTS=OFF", "-DPNG_TOOLS=OFF")
        plugin(
            "png",
            "PNG",
            "png16",
            extra=(
                f"CPPFLAGS=-I../include -I{prefix}/include",
                f"libpng_plugin_la_LIBADD={prefix}/lib/libpng16.a -lz",
            ),
        )
    if recipe == "jpeg":
        build(recipe)
        plugin(
            "jpeg",
            "JPEG",
            "jpeg",
            extra=(
                f"CPPFLAGS=-I../include -I{prefix}/include",
                f"libjpeg_plugin_la_LIBADD={prefix}/lib/libjpeg.a",
            ),
        )
    if recipe == "faad2":
        build(recipe, "-DFAAD_BUILD_CLI=OFF")
        plugin(
            "faad",
            "FAAD",
            "faad",
            extra=(
                f"CPPFLAGS_faad=-I{prefix}/include",
                f"LIBS_faad={prefix}/lib/libfaad.a",
            ),
        )
    if recipe == "gme":
        build(recipe, "-DGME_BUILD_TESTING=OFF")
        plugin(
            "gme",
            "GME",
            "gme",
            extra=(
                f"CPPFLAGS=-I../include -I{prefix}/include",
                f"LIBS_gme={prefix}/lib/libgme.a -lc++ -lz",
            ),
        )
    if recipe == "dvbpsi":
        if not (prefix / "lib/libdvbpsi.a").is_file():
            build(recipe)
        plugin("mux_ts", "DVBPSI", "dvbpsi")
        build("aribb24")
        plugin(
            "aribsub",
            "ARIBB24",
            "aribb24",
            "png16",
            flags="-DHAVE_ARIBB24",
            extra=("LIBS=-lz",),
        )
        plugin(
            "ts",
            "DVBPSI",
            "dvbpsi",
            "aribb24",
            "png16",
            flags="-DHAVE_ARIBB24",
            extra=("LIBS=-lz",),
        )
    if recipe == "kate":
        build(recipe, "--disable-doc", "--disable-examples")
        plugin("kate", "KATE", "kate", "ogg")
    if recipe == "libxml2":
        build(
            recipe,
            "-DLIBXML2_WITH_PYTHON=OFF",
            "-DLIBXML2_WITH_TESTS=OFF",
            "-DLIBXML2_WITH_PROGRAMS=OFF",
        )
        plugin(
            "xml",
            "LIBXML2",
            "xml2",
            flags=f"-I{prefix}/include/libxml2",
            extra=(f"libxml_plugin_la_LIBADD={prefix}/lib/libxml2.a -lz -liconv",),
        )
    if recipe == "ncurses":
        run(
            "make",
            "-C",
            source / "modules",
            "libncurses_plugin.la",
            "NCURSES_LIBS=-lncurses",
            "am_libncurses_plugin_la_rpath=-rpath /opt/pyvlc/lib/vlc/plugins",
        )
    if recipe == "crypto":
        build("gpg-error", "--disable-nls", "--disable-doc", "--disable-tests")
        build("gcrypt", f"--with-libgpg-error-prefix={prefix}", "--disable-doc")
        plugin("access_output_livehttp", "GCRYPT", "gcrypt", "gpg-error")
    if recipe == "modplug":
        build(recipe)
        plugin(
            "mod",
            "MOD",
            "modplug",
            extra=(
                f"CFLAGS_mod=-I{prefix}/include",
                f"LIBS_mod={prefix}/lib/libmodplug.a -lc++",
            ),
        )
    if recipe == "goom":
        build(recipe, "--without-x")
        plugin("goom", "GOOM", "goom2", flags=f"-I{prefix}/include/goom")
    if recipe == "fribidi":
        build(recipe, "--disable-docs")
    if recipe == "freetype2":
        build(
            recipe,
            "-DFT_DISABLE_BZIP2=ON",
            "-DFT_DISABLE_BROTLI=ON",
            "-DFT_DISABLE_HARFBUZZ=ON",
        )
    if recipe == "harfbuzz":
        build(
            recipe,
            "-DHB_BUILD_UTILS=OFF",
            "-DHB_HAVE_CORETEXT=ON",
            "-DHB_HAVE_FREETYPE=ON",
        )
    if recipe == "ass":
        env.update(
            FREETYPE_CFLAGS=f"-I{prefix}/include/freetype2",
            FREETYPE_LIBS=f"-L{prefix}/lib -lfreetype -lpng16 -lz",
            HARFBUZZ_CFLAGS=f"-I{prefix}/include/harfbuzz",
            HARFBUZZ_LIBS=f"-L{prefix}/lib -lharfbuzz -lc++",
        )
        build(recipe, "--enable-coretext", "--disable-fontconfig", "--disable-asm")
        libs = ["fribidi", "harfbuzz", "freetype", "png16"]
        flags = " ".join(
            f"-I{prefix}/include/{x}" for x in ("fribidi", "harfbuzz", "freetype2")
        )
        extra = (
            "LIBS=-lz -liconv -lc++ -framework CoreText -framework CoreFoundation -framework CoreGraphics -framework ApplicationServices",
        )
        plugin("libass", "LIBASS", "ass", *libs, flags=flags, extra=extra)
        plugin(
            "freetype",
            "FREETYPE",
            *libs,
            flags=flags + " -DHAVE_FRIBIDI -DHAVE_HARFBUZZ",
            extra=extra,
        )
    if recipe == "ssh2":
        build(
            recipe,
            "--with-crypto=libgcrypt",
            "--disable-examples-build",
            "--disable-tests",
        )
        plugin("sftp", "SFTP", "ssh2", "gcrypt", "gpg-error", extra=("LIBS=-lz",))
    if recipe == "streams":
        plugin("remoteosd", "GCRYPT", "gcrypt", "gpg-error")
        cflags = f"-I{prefix}/include -DHAVE_GCRYPT"
        libs = f"-L{prefix}/lib -lgcrypt -lgpg-error"
        args = [
            "make",
            "-C",
            source / "modules",
            "-j6",
            f"GCRYPT_CFLAGS={cflags}",
            f"GCRYPT_LIBS={libs}",
        ]
        run(*args, "-W", "access/rtp/srtp.c", "libvlc_srtp.la")
        run(
            *args,
            "-W",
            "demux/adaptive/encryption/CommonEncryption.cpp",
            "-W",
            "demux/adaptive/adaptive.cpp",
            f"am__append_123={cflags}",
            f"am__append_124={libs}",
            "libadaptive_plugin.la",
        )
        run(
            *args,
            "-W",
            "access/rtp/rtp.h",
            "-W",
            "access/rtp/rtp.c",
            "-W",
            "access/rtp/input.c",
            "-W",
            "stream_out/rtp.c",
            "am__append_46=-DHAVE_SRTP",
            f"am__append_47={cflags}",
            f"am__append_48=libvlc_srtp.la {libs}",
            f"am__append_265=-DHAVE_SRTP -Iaccess/rtp {cflags}",
            f"am__append_266=libvlc_srtp.la {libs}",
            "librtp_plugin.la",
            "libstream_out_rtp_plugin.la",
        )
        for name in ("adaptive", "rtp", "stream_out_rtp"):
            symbols = subprocess.check_output(
                ["nm", source / f"modules/.libs/lib{name}_plugin.dylib"]
            )
            if b"gcry_cipher" not in symbols:
                raise RuntimeError(f"Missing crypto support: {name}")
        (source / "streams-built").touch()
    if recipe in {
        "speex",
        "speexdsp",
        "samplerate",
        "dvdread",
        "dvdnav",
        "twolame",
        "mpg123",
        "nfs",
        "mad",
        "taglib",
        "theora",
    }:
        options = {
            "speex": ["--disable-binaries"],
            "speexdsp": ["--disable-examples"],
            "samplerate": ["--disable-fftw", "--disable-sndfile"],
            "theora": [
                "--disable-examples",
                "--disable-oggtest",
                "--disable-vorbistest",
            ],
            "mpg123": ["--disable-programs", "--disable-libout123"],
            "mad": ["-DEXAMPLE=OFF"],
            "taglib": ["-DBUILD_EXAMPLES=OFF"],
        }
        build(recipe, *options.get(recipe, []))
        libs = {"dvdnav": ["dvdread"], "speex": ["ogg"], "theora": ["theora", "ogg"]}
        lib = {"taglib": "tag", "theora": "theoraenc"}.get(recipe, recipe)
        name = "speex_resampler" if recipe == "speexdsp" else recipe
        plugin(
            name,
            recipe.upper(),
            lib,
            *libs.get(recipe, []),
            flags=f"-I{prefix}/include/taglib",
        )
