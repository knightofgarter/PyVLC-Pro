"""Collect evidence for review; never infer permission from a license filename."""

import hashlib
import json
import plistlib
import shutil
import subprocess
import sys
import sysconfig
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def collect(contents, vlc, ffmpeg):
    dest = contents / "Resources/Legal"
    dest.mkdir(parents=True)
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        shutil.copyfile(ROOT / name, dest / name)
    shutil.copyfile(
        Path(sysconfig.get_path("stdlib")) / "LICENSE.txt", dest / "CPython.txt"
    )
    versions = {
        "CPython": sys.version.split()[0],
        "VLC": plistlib.loads((vlc.parent / "Info.plist").read_bytes())[
            "CFBundleShortVersionString"
        ],
        "FFmpeg": subprocess.check_output([ffmpeg, "-version"], text=True).splitlines()[
            :3
        ],
    }
    missing = []
    packaging = {
        d.name.lower(): d
        for d in metadata.distributions(path=[str(ROOT / "build/packaging")])
    }
    for name in (
        "PySide6",
        "PySide6_Essentials",
        "PySide6_Addons",
        "shiboken6",
        "keyring",
        "python-vlc",
        "pysubs2",
        "defusedxml",
        "jaraco.classes",
        "jaraco.context",
        "jaraco.functools",
        "more-itertools",
        "pyinstaller",
        "imageio-ffmpeg",
    ):
        dist = packaging.get(name) or metadata.distribution(name)
        versions[name] = dist.version
        found = False
        for f in dist.files or ():
            if not f.parts[0].endswith(".dist-info") or ".." in f.parts:
                continue
            if not (
                f.name.lower().startswith(("license", "copying", "notice", "copyright"))
                or "licenses" in f.parts
            ):
                continue
            target = dest / name / f
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(f), target)
            found = True
        if not found:
            missing.append(name)
    report = {
        "status": "Internal build only; redistribution not cleared",
        "selected_components": versions,
        "no_license_file_in_metadata": missing,
        "review_required": [
            "VLC plugins and resources",
            "Qt and bundled dependencies",
            "FFmpeg and static codecs",
            "matching sources and build scripts",
            "transitive dependencies and trademarks",
        ],
    }
    (dest / "review.json").write_text(json.dumps(report, indent=2) + "\n")


def audit(app):
    hashes = {}
    leaks = []
    for path in sorted(app.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        name = path.relative_to(app).as_posix()
        data = path.read_bytes()
        hashes[name] = hashlib.sha256(data).hexdigest()
        if str(Path.home()).encode() in data:
            leaks.append(name)
    (app.parent / "bundle-sha256.json").write_text(json.dumps(hashes, indent=2) + "\n")
    if leaks:
        raise SystemExit("Local home path detected in: " + ", ".join(leaks))
