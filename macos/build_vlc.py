"""Build the VLC core and dependency-free plugins, never install system-wide."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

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
    PKG_CONFIG_LIBDIR="/nonexistent",
    lt_cv_sys_max_cmd_len="131072",
)
options = "--prefix=/opt/pyvlc --with-macosx-version-min=14.0 --disable-macosx --disable-osx-notifications --disable-qt --disable-skins2 --disable-xcb --disable-nls --disable-lua --disable-update-check --disable-avcodec --disable-avformat --disable-swscale --disable-postproc --disable-libgcrypt --disable-dbus --disable-dvdread --disable-dvdnav --disable-a52 --disable-mad --disable-dca --disable-live555 --disable-chromecast --disable-srt --disable-libplacebo --disable-archive --disable-sparkle --disable-maintainer-mode -C"
subprocess.run(["./configure", *options.split()], cwd=source, env=env, check=True)
for component in ("compat", "src", "lib", "modules"):
    subprocess.run(["make", "-j6", "-C", component], cwd=source, env=env, check=True)
print(source)
