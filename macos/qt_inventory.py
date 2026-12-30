"""Map shipped Qt 6.9.3 frameworks and plugins to candidate source packages."""

import json


def inventory(contents, legal):
    frameworks = contents / "Frameworks"
    modules = {
        "qtbase": "Concurrent Core DBus Gui Network OpenGL Widgets",
        "qtdeclarative": "Qml QmlMeta QmlModels QmlWorkerScript Quick",
        "qtmultimedia": "Multimedia MultimediaWidgets",
        "qtsvg": "Svg SvgWidgets",
        "qtvirtualkeyboard": "VirtualKeyboard VirtualKeyboardQml",
    }
    mapping = {
        "Qt" + name + ".framework": group
        for group, names in modules.items()
        for name in names.split()
    }
    plugins = {
        "qtbase": "qoffscreen qminimal qcocoa qmacstyle qsecuretransportbackend qopensslbackend qcertonlybackend qgif qico qjpeg qtuiotouchplugin qscnetworkreachability",
        "qtsvg": "qsvg qsvgicon",
        "qtimageformats": "qwbmp qwebp qmacheif qtiff qicns qtga qmacjp2",
        "qtmultimedia": "ffmpegmediaplugin darwinmediaplugin",
        "qtvirtualkeyboard": "qtvirtualkeyboardplugin",
    }
    mapping.update(
        {
            "lib" + name + ".dylib": group
            for group, names in plugins.items()
            for name in names.split()
        }
    )
    files = list(frameworks.glob("Qt*.framework"))
    files.extend((frameworks / "PySide6/Qt/plugins").rglob("*.dylib"))
    groups = {}
    for path in sorted(files):
        group = mapping.get(path.name, "UNKNOWN")
        groups.setdefault(group, []).append(str(path.relative_to(frameworks)))
    report = {}
    for group, paths in groups.items():
        base = legal / "Upstream" / (group + "-everywhere-src-6.9.3")
        report[group] = {
            "files": paths,
            "license_texts": sorted(p.name for p in (base / "LICENSES").glob("*.txt")),
            "attributions": sorted(
                str(p.relative_to(base)) for p in base.rglob("qt_attribution.json")
            ),
        }
    data = {
        "candidate_sources_only": report,
        "separate_review": sorted(
            p.name
            for p in frameworks.glob("lib*.dylib")
            if p.name.startswith(("libav", "libsw", "libpyside", "libshiboken"))
        ),
        "verification": "Match arm64 build identifiers with macos/check_qt.py; see qt-origin.json in source kit.",
    }
    (legal / "qt-inventory.json").write_text(json.dumps(data, indent=2) + "\n")
