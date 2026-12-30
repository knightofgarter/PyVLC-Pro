"""Install VLC's pinned build tools under the private build directory only."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tarfile

source = Path(sys.argv[1]).resolve()
work = source.parent / "gnu"
work.mkdir(exist_ok=True)
prefix = work / "tools"
env = dict(os.environ, PATH=f"{prefix}/bin:" + os.environ["PATH"])
for line in (source / "extras/tools/SHA512SUMS").read_text().splitlines():
    if not line.strip():
        continue
    digest, name = line.split()
    if name.split("-")[0] not in sys.argv[2:]:
        continue
    archive = Path("build/license-sources/verified") / name
    if hashlib.sha512(archive.read_bytes()).hexdigest() != digest:
        raise ValueError(name)
    src = work / name.removesuffix(".tar.gz")
    if not src.exists():
        with tarfile.open(archive) as tar:
            tar.extractall(work, filter="data")
    commands = [["./configure", f"--prefix={prefix}", "--disable-nls"]]
    if name.startswith("gettext-"):
        commands.append(
            [
                "make",
                "-C",
                "gettext-tools/misc",
                "install-binSCRIPTS",
                "install-gettextsrcDATA",
            ]
        )
    else:
        commands.extend([["make", "-j6"], ["make", "install"]])
    for cmd in commands:
        subprocess.run(cmd, check=True, cwd=src, env=env)
