"""Build a local development bundle using this project's Python installation."""

import json
import plistlib
import subprocess
import sys
import sysconfig
import shutil
from pathlib import Path

root = Path(__file__).resolve().parents[1]
smoke = "--smoke" in sys.argv
app = root / ("build/PyVLC Test.app" if smoke else "dist/PyVLC Pro.app")
binary = app / "Contents/MacOS/PyVLC Pro"
binary.parent.mkdir(parents=True, exist_ok=True)
from bundle_info import info
if smoke:
    info["CFBundleIdentifier"] += ".test"
    info["CFBundleName"] = "PyVLC Test"
    info.pop("CFBundleDocumentTypes")
(app / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
script = f"import sys; sys.path.insert(0,{str(root/'src')!r}); from pyvlc_pro.app.main.main import main; sys.exit(main())"
if smoke:
    script = f"import sys,runpy; sys.path.insert(0,{str(root/'src')!r}); runpy.run_path({str(root/'macos/smoke.py')!r})"
else:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        script = (
            f"import os;os.environ['PATH']={str(Path(ffmpeg).parent)!r}+':'+os.defpath;"
            + script
        )
header = app.parent / "launch.h"
header.write_text(
    f"#define PYTHON_BIN {json.dumps(sys.executable)}\n#define PLAYER_SCRIPT {json.dumps(script)}\n"
)
subprocess.run(
    [
        "xcrun",
        "clang",
        "-fobjc-arc",
        "-framework",
        "Foundation",
        "-framework",
        "MediaPlayer",
        "-I",
        str(header.parent),
        "-I",
        sysconfig.get_path("include"),
        str(Path(__file__).with_name("player.m")),
        str(
            Path(sysconfig.get_config_var("LIBDIR"))
            / sysconfig.get_config_var("LDLIBRARY")
        ),
        "-o",
        str(binary),
    ],
    check=True,
)
subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=True)
print(app)
