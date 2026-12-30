"""Match arm64 Mach-O UUIDs after thinning, install-name changes and signing."""

from pathlib import Path
import hashlib
import json
import struct
import sys
import uuid
import zipfile


def identifier(data):
    if data[:4] == bytes.fromhex("cafebabe"):
        count = struct.unpack_from(">I", data, 4)[0]
        for i in range(count):
            arch, _, start, size, _ = struct.unpack_from(">5I", data, 8 + 20 * i)
            if arch == 0x100000C:
                return identifier(data[start : start + size])
    if data[:8] != bytes.fromhex("cffaedfe0c000001"):
        raise ValueError("Expected arm64 Mach-O")
    offset = 32
    for _ in range(struct.unpack_from("<I", data, 16)[0]):
        cmd, size = struct.unpack_from("<II", data, offset)
        if cmd == 27:
            return str(uuid.UUID(bytes=data[offset + 8 : offset + 24]))
        offset += size
    raise ValueError("No build UUID")


def check(stage):
    libs = stage / "PyVLC Pro.app/Contents/Frameworks"
    paths = [x / "Versions/A" / x.stem for x in libs.glob("Qt*.framework")]
    for pattern in (
        "PySide6/Qt/plugins/**/*.dylib",
        "PySide6/*.so",
        "shiboken6/*.so",
        "libpyside*.dylib",
        "libshiboken*.dylib",
        "libav*.dylib",
        "libsw*.dylib",
    ):
        paths.extend(libs.glob(pattern))
    if len(paths) < 42:
        raise ValueError("Incomplete Qt payload")
    names = {p.name for p in paths}
    originals = {}
    wheels = {}
    for path in Path("build/target14").glob("*-6.9.3-*.whl"):
        wheels[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        with zipfile.ZipFile(path) as wheel:
            for name in wheel.namelist():
                if Path(name).name in names:
                    originals[identifier(wheel.read(name))] = [path.name, name]
    report = {}
    for path in paths:
        uid = identifier(path.read_bytes())
        if uid not in originals:
            raise ValueError(path)
        report[str(path.relative_to(libs))] = {"uuid": uid, "origin": originals[uid]}
    (stage / "qt-origin.json").write_text(
        json.dumps({"wheels": wheels, "files": report}, indent=2)
    )
    print("Qt payload UUIDs matched:", len(report))


if __name__ == "__main__":
    check(Path(sys.argv[1]))
