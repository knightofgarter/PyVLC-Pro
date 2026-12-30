"""Create a drag-to-Applications DMG without replacing earlier releases."""

from pathlib import Path
import subprocess
import sys
import shutil
from bundle_info import info
from release_audit import audit
from check_native import check

root = Path(__file__).resolve().parents[1]
stage = Path(sys.argv[1]).resolve()
version = info["CFBundleShortVersionString"]
out = stage / "internal" / version
out.mkdir(parents=True, exist_ok=True)
app = out / "PyVLC Pro.app"
source = stage / "PyVLC Pro.app"
if not (source / "Contents/Resources/Legal/review.json").is_file():
    raise SystemExit("Missing legal review inventory; rebuild the app.")
audit(source)
check(source)
image = out.parent / f"PyVLC-Pro-{version}-arm64-INTERNAL.dmg"
if "--candidate" in sys.argv:
    import json
    from check_qt import check as check_qt

    review = json.loads((source / "Contents/Resources/Legal/review.json").read_text())
    origins = review["vlc_origin"]["plugins"]
    if len(origins) != 330 or set(origins.values()) != {"source"}:
        raise SystemExit("Mixed build")
    if any(row["status"] == "missing" for row in review["upstream"]):
        raise SystemExit("Missing upstream archives")
    check_qt(stage)
    image = out.parent / f"PyVLC-Pro-{version}-arm64.dmg"
if app.exists() or image.exists():
    raise SystemExit("Release exists; move the earlier build before rebuilding.")
subprocess.run(["ditto", source, app], check=True)
subprocess.run(["codesign", "--verify", "--strict", "--deep", app], check=True)
(out / "Applications").symlink_to("/Applications")
subprocess.run(
    [
        "hdiutil",
        "create",
        "-volname",
        f"PyVLC Pro {version}",
        "-format",
        "UDZO",
        "-fs",
        "HFS+",
        "-srcfolder",
        out,
        image,
    ],
    check=True,
)
subprocess.run(["hdiutil", "verify", image], check=True)
print(image)
