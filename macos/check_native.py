"""Check every arm64 Mach-O deployment target and VLC load path."""

import json
import re
import subprocess
import sys
from pathlib import Path


def check(app):
    app = Path(app).resolve()
    files = []
    for file in app.rglob("*"):
        if file.is_symlink() or not file.is_file():
            continue
        with file.open("rb") as f:
            if f.read(4).hex() in {"cffaedfe", "cafebabe", "cafebabf", "bebafeca"}:
                files.append(file)
    report = {}
    failed = []
    lib = app / "Contents/Frameworks"
    for start in range(0, len(files), 60):
        batch = files[start : start + 60]
        output = subprocess.check_output(
            ["otool", "-arch", "arm64", "-l", *batch], text=True
        )
        for path in batch:
            name = str(path.relative_to(app))
            section = output.partition(str(path) + ":\n")[2].split(
                "\n" + str(app) + "/", 1
            )[0]
            version = re.search(
                r"cmd LC_(?:BUILD_VERSION|VERSION_MIN_MACOSX)\s+cmdsize \d+\s+(?:platform (?:1|MACOS)\s+)?(?:minos|version) (\d+\.\d+)",
                section,
            )
            minimum = version[1] if version else None
            deps = re.findall(
                r"cmd LC_(?:LOAD|REEXPORT|LOAD_UPWARD)_DYLIB\s+cmdsize \d+\s+name (.*?) \(offset",
                section,
            )
            missing = []
            for dep in deps:
                if dep.startswith(("/System/Library/", "/usr/lib/")):
                    continue
                if dep.startswith("@rpath/"):
                    tail = dep[7:]
                    paths = [lib / tail, lib / "VLC/lib" / tail, path.parent / tail]
                else:
                    paths = [
                        Path(
                            dep.replace("@loader_path", str(path.parent)).replace(
                                "@executable_path", str(app / "Contents/MacOS")
                            )
                        )
                    ]
                if not any(
                    p.is_file() and p.resolve().is_relative_to(app) for p in paths
                ):
                    missing.append(dep)
            report[name] = dict(minimum=minimum, dependencies=deps, missing=missing)
            if not minimum or tuple(map(int, minimum.split("."))) > (14, 0) or missing:
                failed.append(name)
    (app.parent / "native.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    if not files or failed:
        raise SystemExit(
            f"Native compatibility check: {len(failed)} issues; see native.json"
        )
    print(f"Checked {len(files)} arm64 binaries")


if __name__ == "__main__":
    check(sys.argv[1])
