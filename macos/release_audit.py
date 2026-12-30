"""Collect evidence for review; never infer permission from a license filename."""

import hashlib
import json
import plistlib
import shutil
import subprocess
import sys
import sysconfig
import socket
import tarfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def upstream_notices(dest):
    inventory = json.loads((ROOT / "macos/upstream.json").read_text())
    for item in inventory:
        name = item.get("filename") or item["url"].split("/")[-1]
        archive = ROOT / "build/license-sources/verified" / name
        if not archive.exists():
            item["status"] = "missing"
            continue
        algorithm = "sha512" if "sha512" in item else "sha256"
        if (
            item.get("recipe") == "mysofa"
            and hashlib.sha256(archive.read_bytes()).hexdigest()
            == "3d2cea020472426e88bbdd9f40796d4a0a9b428912c64960ba932771cac3c5c0"
        ):
            item["sha256"] = (
                "3d2cea020472426e88bbdd9f40796d4a0a9b428912c64960ba932771cac3c5c0"
            )
            item.pop("sha512")
            algorithm = "sha256"
        if hashlib.new(algorithm, archive.read_bytes()).hexdigest() != item[algorithm]:
            raise ValueError(f"Unexpected source digest: {name}")
        count = 0
        with tarfile.open(archive, "r|*") as src:
            for entry in src:
                path = Path(entry.name)
                if not entry.isfile() or path.is_absolute() or ".." in path.parts:
                    continue
                inline_notice = item.get("recipe") == "mysofa" and (
                    path.name
                    in {
                        "kdtree.c",
                        "kdtree.h",
                        "arch.h",
                        "stack_alloc.h",
                        "speex_resampler.c",
                        "speex_resampler.h",
                    }
                )
                if not (
                    inline_notice
                    or "LICENCE" in path.name.upper()
                    or "LICENSE" in path.name.upper()
                    or path.name in {"PATENTS", "PATENTS.md", "COPYRIGHT.txt"}
                    or path.name.upper().startswith(
                        ("COPYING", "LICENSE", "NOTICE", "COPYRIGHT")
                    )
                    or "LICENSES" in path.parts
                    or (item.get("recipe") == "jpeg" and path.name == "README")
                    or path.name in ("qt_attribution.json", "AUTHORS", "THANKS")
                ):
                    continue
                if (
                    not inline_notice
                    and not path.name.startswith("COPYING.")
                    and path.suffix.lower()
                    not in (
                        "",
                        ".md",
                        ".txt",
                        ".lib",
                        ".lgpl",
                        ".json",
                        ".chromium",
                    )
                ):
                    continue
                target = (
                    dest
                    / "Upstream"
                    / name.removesuffix(".tar.xz")
                    .removesuffix(".tar.gz")
                    .removesuffix(".tar.bz2")
                    / Path(*path.parts[1:])
                )
                target.parent.mkdir(parents=True, exist_ok=True)
                data = src.extractfile(entry).read()
                if inline_notice:
                    target = target.with_suffix(target.suffix + ".txt")
                target.write_bytes(data)
                count += 1
        if not count:
            raise ValueError(f"No notices found in {name}")
        item.update(
            status="source archive only; binary match not certified", notices=count
        )
    return [item for item in inventory if "status" in item]


def collect(contents, vlc, ffmpeg, origins):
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
        "setuptools",
        "packaging",
        "typing_extensions",
        "wheel",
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
    vendor = ROOT / "build/packaging/setuptools/_vendor"
    for file in vendor.glob("*.dist-info/**/LICENSE*"):
        if file.is_file():
            target = dest / "setuptools-vendor" / file.relative_to(vendor)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
    shutil.copyfile(
        ROOT / "build/target14/runtime/Resources/License.rtf",
        dest / "Python-distribution.rtf",
    )
    shutil.copytree(ROOT / "build/target14/licenses", dest / "Runtime")
    sources = ROOT / "build/target14/vlc-3.0.24/contrib/src"
    candidates = {}
    for sums in sorted(sources.glob("*/SHA512SUMS")):
        candidates[sums.parent.name] = sums.read_text().splitlines()
    if not candidates:
        raise SystemExit("Extract VLC sources first")
    (dest / "vlc-contrib-candidates.json").write_text(
        json.dumps(
            {
                "scope": "Upstream build recipes only; not evidence of static linkage",
                "checksums": candidates,
                "git_recipes": sorted(
                    f.parent.name
                    for f in sources.glob("*/rules.mak")
                    if not (f.parent / "SHA512SUMS").exists()
                ),
            },
            indent=2,
        )
    )
    report = {
        "vlc_origin": {
            "core": "source",
            "resources": "VLC source archive and rebuilt Lua",
            "plugins": origins,
        },
        "python_distribution": "Python Software Foundation macOS universal2 3.12.8",
        "upstream": upstream_notices(dest),
        "vlc_plugins": sorted(
            f.name for f in (contents / "Frameworks/VLC/plugins").glob("*.dylib")
        ),
        "status": "Inventory of build inputs; see the release source kit and notices",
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
    private = [str(Path.home()).encode()]
    private.extend(
        x.encode() for x in (Path.home().name, socket.gethostname()) if len(x) >= 7
    )
    hashes = {}
    leaks = []
    for path in sorted(app.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        name = path.relative_to(app).as_posix()
        data = path.read_bytes()
        hashes[name] = hashlib.sha256(data).hexdigest()
        if any(value in data for value in private):
            leaks.append(name)
    (app.parent / "bundle-sha256.json").write_text(json.dumps(hashes, indent=2) + "\n")
    if leaks:
        raise SystemExit("Local build identifiers detected in: " + ", ".join(leaks))
