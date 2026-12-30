"""Package verified upstream sources separately from the clean GitHub tree."""

from pathlib import Path
import hashlib
import io
import json
import sys
import tarfile
import zipfile

stage = Path(sys.argv[1])
legal = stage / "PyVLC Pro.app/Contents/Resources/Legal"
src = Path("build/license-sources/verified")
report = json.loads((legal / "review.json").read_text())
origins = report["vlc_origin"]["plugins"]
if len(origins) != 330 or set(origins.values()) != {"source"}:
    raise ValueError("Mixed build")
files = {}
for row in report["upstream"]:
    name = row.get("filename") or row["url"].split("/")[-1]
    key = "sha512" if "sha512" in row else "sha256"
    files[name] = (key, row[key])
for line in (
    Path("build/target14/vlc-3.0.24/extras/tools/SHA512SUMS").read_text().splitlines()
):
    if line and line.split()[-1].startswith(("automake-", "libtool-", "gettext-")):
        digest, name = line.split()
        files[name] = ("sha512", digest)
files["qt-n7.1.1.tar.gz"] = ("sha1", "479291e8555fe036ca760f95cea829a21e9b8365")
for name, digest in json.loads(Path("macos/python_sources.json").read_text()).items():
    files[name] = ("sha256", digest)


def code_only(archive):
    # Keep libmysofa source and attribution; exclude test data and unused HRTFs.
    buf = io.BytesIO()
    with tarfile.open(archive) as inp, tarfile.open(fileobj=buf, mode="w") as out:
        for member in inp:
            if not member.isfile():
                continue
            parts = Path(member.name).parts[1:]
            if parts[0] not in {
                "src",
                "cmake",
                "CMakeLists.txt",
                "libmysofa.pc.cmake",
                "LICENSE",
                "README.md",
            }:
                continue
            data = inp.extractfile(member).read()
            if parts == ("CMakeLists.txt",):
                lines = data.splitlines(keepends=True)
                assert b"install(FILES share/default.sofa" in lines[41]
                assert b"install(FILES share/MIT_KEMAR" in lines[42]
                data = b"".join(lines[:41] + lines[44:])
            member.size = len(data)
            out.addfile(member, io.BytesIO(data))
    import gzip

    return gzip.compress(buf.getvalue(), mtime=0)


output = stage / "PyVLC-Pro-1.0.0-upstream.zip"
with zipfile.ZipFile(output, "x", allowZip64=True) as z:
    checks = {}
    for name, (key, digest) in sorted(files.items()):
        path = src / name
        if hashlib.new(key, path.read_bytes()).hexdigest() != digest:
            raise ValueError(name)
        data = code_only(path) if name.startswith("libmysofa-") else path.read_bytes()
        checks[name] = hashlib.sha256(data).hexdigest()
        z.writestr("verified/" + name, data)
    z.writestr("SHA256.json", json.dumps(checks, indent=2))
    for name in ("qt-origin.json", "bundle-sha256.json"):
        z.write(stage / name, name)
    for name in ("review.json", "qt-inventory.json"):
        z.write(legal / name, name)
    for file in Path("build/target14/licenses").glob("*.txt"):
        z.write(file, "licenses/" + file.name)
    for file in Path("dist/release-1.0/review/qt").rglob("*.sh"):
        z.write(file, "qt/" + str(file.relative_to("dist/release-1.0/review/qt")))
    z.writestr(
        "README.txt",
        "Use docs/BUILD.md in the matching PyVLC-Pro tag. Place verified/ in build/license-sources/. libmysofa 1.2.1: test data, example HRTFs and their install rules omitted by PyVLC Pro; library code unchanged. See macos/source_kit.py. Use original upstream archive for unmodified manifest verification or the code-only digest in macos/build_media.py. Qt FFmpeg n7.1.1 is separate from VLC FFmpeg. See bundled license notices and source files for each component.",
    )
with zipfile.ZipFile(output) as z:
    if z.testzip() is not None:
        raise ValueError("Corrupt archive")
print(len(files), checks["libmysofa-1.2.1.tar.gz"])
