"""Standalone launcher: resolve all native libraries relative to this bundle."""

import os
import sys
from pathlib import Path

base = Path(sys._MEIPASS)
vlc = base / "VLC"
os.environ["PYTHON_VLC_LIB_PATH"] = str(vlc / "lib/libvlc.dylib")
os.environ["PYTHON_VLC_MODULE_PATH"] = str(vlc / "plugins")
os.environ["VLC_PLUGIN_PATH"] = str(vlc / "plugins")
os.environ["VLC_DATA_PATH"] = str(base.parent / "Resources/VLCShare")
os.environ["PATH"] = str(base / "tools") + os.pathsep + os.defpath

from pyvlc_pro.app.main.main import main

if sys.argv[1:] == ["--self-test"]:
    from diagnostics import check

    raise SystemExit(check(base))
raise SystemExit(main())
