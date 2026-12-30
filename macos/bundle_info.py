docs = []
for label, extensions in [
    ("Видео", "mkv mp4 m4v avi mov webm mpg mpeg ts mts flv wmv"),
    ("Аудио", "mp3 m4a wav ogg flac aac opus aiff"),
    ("Субтитры", "ass srt vtt"),
    ("Плейлист", "m3u m3u8"),
]:
    docs.append(
        dict(
            CFBundleTypeName=label,
            CFBundleTypeRole="Viewer",
            LSHandlerRank="Alternate",
            CFBundleTypeExtensions=extensions.split(),
        )
    )
info = dict(
    CFBundleName="PyVLC Pro",
    CFBundleExecutable="PyVLC Pro",
    CFBundleIdentifier="local.pyvlc-pro.player",
    CFBundlePackageType="APPL",
    CFBundleShortVersionString="1.0.0",
    CFBundleVersion="100",
    NSLocalNetworkUsageDescription="Поиск медиасерверов и воспроизведение из локальной сети.",
    NSHighResolutionCapable=True,
    CFBundleDocumentTypes=docs,
)
