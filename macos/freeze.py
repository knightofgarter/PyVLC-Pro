"""Build the standalone macOS app in a fresh staging directory."""

import os
import subprocess
import sys
from pathlib import Path
import tempfile

root = Path(__file__).resolve().parents[1]
os.chdir(root)
stage = Path(tempfile.mkdtemp(prefix="freeze-", dir=root / "build"))
print(stage, flush=True)
env = dict(
    os.environ,
    PYTHONPATH=os.pathsep.join(
        map(str, [root / "build/target14/qt", root / "build/packaging"])
    ),
    PYINSTALLER_CONFIG_DIR=str(root / "build/cache"),
)
subprocess.run(
    [
        sys.executable,
        "-m",
        "PyInstaller",
        "--windowed",
        "--onedir",
        "--name",
        "PyVLC Pro",
        "--osx-bundle-identifier",
        "local.pyvlc-pro.player",
        "--paths",
        "src",
        "--distpath",
        str(stage),
        "--workpath",
        str(stage / "work"),
        "--specpath",
        str(stage),
        "--add-data",
        str(root / "src/pyvlc_pro/ui/tmdb.svg") + ":pyvlc_pro/ui",
        "--exclude-module",
        "matplotlib",
        "--exclude-module",
        "numpy",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "yt_dlp",
        "--exclude-module",
        "readline",
        "--log-level",
        "WARN",
        "macos/entry.py",
    ],
    env=env,
    check=True,
)
