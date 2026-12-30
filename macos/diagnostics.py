"""Offline, isolated verification of the installed app. No user media or preferences."""

from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import resource
import os
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtGui import QImage
from pyvlc_pro.app.main.main import (
    PlayerApplication,
    MainWindow,
    Remote,
    configure_application,
)


def current_mib():
    # ru_maxrss never falls after a fullscreen transition.
    rss = subprocess.check_output(
        ["/bin/ps", "-o", "rss=", "-p", str(os.getpid())], timeout=3
    )
    return round(int(rss) / 1024)


def check(base):
    with TemporaryDirectory() as work:
        root = Path(work)
        app = PlayerApplication(["PyVLC Pro"])
        configure_application(app)
        QSettings.setDefaultFormat(QSettings.IniFormat)
        QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, work)
        QSettings().setValue("playback/backend", "vlc")
        first = root / "Test 1.mkv"
        subprocess.run(
            [
                base / "tools/ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=640x360:rate=25",
                "-t",
                "30",
                "-c:v",
                "mpeg4",
                first,
            ],
            check=True,
            timeout=30,
        )
        frame = subprocess.check_output(
            [
                base / "tools/ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-ss",
                "3",
                "-i",
                first,
                "-frames:v",
                "1",
                "-vf",
                "scale=224:126:force_original_aspect_ratio=decrease",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "pipe:1",
            ],
            timeout=15,
        )
        image = QImage.fromData(frame)
        assert (image.width(), image.height()) == (224, 126)
        w = MainWindow()
        app.window = w
        remote = Remote(w)
        w.show()
        p = w._player
        p.set_volume(0)
        p.queue.clear()
        for i in range(21):
            path = root / f"clip{i}.mkv"
            path.hardlink_to(first)
            w.add_source(str(path), autoplay=False)

        def steps():
            assert remote.native is not None
            assert Path(p.backend.vlc.dll._name).is_relative_to(base)
            assert Path(w._compact.preview.ffmpeg).is_relative_to(base)
            for i in range(21):
                p.play_index(i)
                for _ in range(50):
                    yield 100
                    if p.position() > 0 and p.backend.p.has_vout():
                        break
                assert p.isPlaying() and p.position() > 0 and p.backend.p.has_vout(), i
                if i == 0:
                    assert remote.active
                    assert p.backend.video.capture(root / "frame.png")
                    yield 500
                    assert QImage(str(root / "frame.png")).width() == 640
                if i % 2 == 1:
                    w.toggle_fullscreen()
                    yield 900
                    assert w.isFullScreen()
                    w.exit_fullscreen()
                    yield 900
                    assert not w.isFullScreen() and w._compact.isVisible()
                print(
                    "PASS",
                    i,
                    "screen",
                    w.screen().size().toTuple(),
                    "DPR",
                    w.devicePixelRatioF(),
                    "current MiB",
                    current_mib(),
                    "peak MiB",
                    round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1048576),
                    flush=True,
                )

        it = steps()

        def advance():
            try:
                wait = next(it)
            except StopIteration:
                w.close()
                app.exit(0)
            except Exception:
                import traceback

                traceback.print_exc()
                w.close()
                app.exit(1)
            else:
                QTimer.singleShot(wait, advance)

        QTimer.singleShot(100, advance)
        return app.exec()
