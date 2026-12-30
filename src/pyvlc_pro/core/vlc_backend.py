"""Optional libVLC 3 adapter. All UI notifications run on the Qt thread."""

import sys
from time import monotonic
from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QMediaMetaData, QMediaPlayer
from .sound import Sound
from .video import Video

Status = QMediaPlayer.MediaStatus
State = QMediaPlayer.PlaybackState


class VlcBackend(QObject):
    positionChanged = Signal("qint64")
    durationChanged = Signal("qint64")
    seekableChanged = Signal(bool)
    playbackStateChanged = Signal(object)
    mediaStatusChanged = Signal(object)
    errorOccurred = Signal(object, str)
    sourceChanged = Signal(QUrl)
    metaDataChanged = Signal()
    tracksChanged = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        import vlc

        if not vlc.libvlc_get_version().startswith(b"3."):
            raise RuntimeError("Requires VLC 3")
        # The application selects sidecars itself; VLC would add the same ASS twice.
        options = ["--no-video-title-show", "--no-sub-autodetect-file"]
        if sys.platform == "darwin":
            # Software frame threads can outlive VLC's picture pool on stop.
            # Use FFmpeg's own buffers; VideoToolbox keeps its hardware path.
            options.append("--no-avcodec-dr")
            from .dlna import multicast_interface

            interface = multicast_interface()
            if interface:
                options.append(f"--miface={interface}")
        if parent.settings.integer("sound/normalize", 0) == 1:
            options.append("--audio-filter=normvol")
        self.instance = vlc.Instance(*options)
        if not self.instance:
            raise RuntimeError("Cannot initialize VLC")
        self.p = self.instance.media_player_new()
        if not self.p:
            self.instance.release()
            raise RuntimeError("Cannot initialize player")
        self.vlc = vlc
        self.sound = Sound(parent.settings, vlc, self.p)
        self.video = Video(vlc, self.p)
        self.url = QUrl()
        self.rate = 1.0
        self._frame_position = None
        self.state = State.StoppedState
        self.status = Status.NoMedia
        self.length = 0
        self.seekable = False
        self.tracks = ([], [])
        self.timer = QTimer(self)
        self._next_tracks = 0
        self._position_sent = None
        self.timer.timeout.connect(self.poll)
        player, instance = self.p, self.instance
        self.destroyed.connect(lambda: (player.release(), instance.release()))

    def setVideoOutput(self, widget):
        handle = int(widget.winId())
        if sys.platform == "darwin":
            self.p.set_nsobject(handle)
        elif sys.platform == "win32":
            self.p.set_hwnd(handle)
        else:
            self.p.set_xwindow(handle)
        self.p.video_set_mouse_input(False)
        self.p.video_set_key_input(False)

    def setAudioOutput(self, audio):
        self.audio = audio
        audio.volumeChanged.connect(self.sync_audio)
        audio.mutedChanged.connect(self.sync_audio)

    def sync_audio(self):
        self.p.audio_set_volume(round(self.audio.volume() * 100))
        self.p.audio_set_mute(self.audio.isMuted())

    def transition(self, state, status):
        old_state, old_status = self.state, self.status
        self.state, self.status = state, status
        if state != old_state:
            self.playbackStateChanged.emit(state)
        if status != old_status:
            self.mediaStatusChanged.emit(status)

    def setSource(self, url):
        self.sound.delay = 0
        self.stop()
        self.url = url
        media = (
            self.instance.media_new_location(bytes(url.toEncoded()).decode())
            if not url.isEmpty()
            else None
        )
        self.p.set_media(media)
        if media:
            media.release()
        self.length = 0
        self.seekable = False
        self.tracks = ([], [])
        self.transition(
            State.StoppedState, Status.NoMedia if url.isEmpty() else Status.LoadedMedia
        )
        self.sourceChanged.emit(url)
        self.durationChanged.emit(0)
        self.tracksChanged.emit()

    def play(self):
        self._frame_position = None
        if self.status == Status.EndOfMedia:
            self.stop()
        self.transition(State.PlayingState, Status.LoadingMedia)
        if self.p.play() < 0:
            self.fail()
            return
        self.timer.start(150)

    def pause(self):
        self.p.set_pause(1)

    def stop(self):
        self._position_sent = None
        self._next_tracks = 0
        self.video.ready = False
        self._frame_position = None
        self.timer.stop()
        self.p.stop()
        self.transition(
            State.StoppedState,
            Status.NoMedia if self.url.isEmpty() else Status.LoadedMedia,
        )
        self.positionChanged.emit(0)

    def fail(self):
        self.timer.stop()
        self.transition(State.StoppedState, Status.InvalidMedia)
        self.errorOccurred.emit(
            QMediaPlayer.Error.ResourceError, "VLC не смог открыть источник"
        )

    def poll(self):
        state = self.p.get_state()
        states = self.vlc.State
        if state == states.Error:
            self.fail()
            return
        if state == states.Ended:
            self.timer.stop()
            self.transition(State.StoppedState, Status.EndOfMedia)
            return
        if state not in (states.Playing, states.Paused):
            return
        if self.status == Status.LoadingMedia:
            self.sync_audio()
            if self.sound.delay:
                self.sound.set_delay(self.sound.delay)
            self.p.set_rate(self.rate)
            self.metaDataChanged.emit()
        self.video.refresh()
        length = max(0, self.p.get_length())
        if self.length != length:
            self.length = length
            self.durationChanged.emit(length)
        seekable = bool(self.p.is_seekable())
        if self.seekable != seekable:
            self.seekable = seekable
            self.seekableChanged.emit(seekable)
        self.transition(
            State.PlayingState if state == states.Playing else State.PausedState,
            Status.BufferedMedia,
        )
        position = self.position()
        if position != self._position_sent:
            self._position_sent = position
            self.positionChanged.emit(position)
        now = monotonic()
        if now < self._next_tracks:
            return
        self._next_tracks = now + 1
        tracks = tuple(
            [(i, name) for i, name in (get() or []) if i >= 0]
            for get in (
                self.p.audio_get_track_description,
                self.p.video_get_spu_description,
            )
        )
        if tracks != self.tracks:
            self.tracks = tracks
            self.tracksChanged.emit()

    def source(self):
        return self.url

    def position(self):
        if self._frame_position is not None:
            return self._frame_position
        return max(0, self.p.get_time())

    def setPosition(self, ms):
        self._frame_position = None
        self.p.set_time(ms)

    def step_frame(self, direction):
        fps = self.p.get_fps()
        if fps <= 0 or not self.p.has_vout():
            return False
        # VLC 3 may report the old clock for several steps while paused.
        target = max(
            0, min(self.length - 1, self.position() + round(direction * 1000 / fps))
        )
        self.pause()
        if direction > 0:
            self.p.next_frame()
        else:
            self.p.set_time(target)
        self._frame_position = target
        self.positionChanged.emit(target)
        return True

    def chapters(self):
        return max(0, self.p.get_chapter_count()), self.p.get_chapter()

    def select_chapter(self, index):
        self._frame_position = None
        self.p.set_chapter(index)

    def duration(self):
        return self.length

    def isSeekable(self):
        return self.seekable

    def mediaStatus(self):
        return self.status

    def playbackState(self):
        return self.state

    def isPlaying(self):
        return self.state == State.PlayingState

    def playbackRate(self):
        return self.rate

    def setPlaybackRate(self, rate):
        self.rate = rate
        self.p.set_rate(rate)

    def metaData(self):
        result = QMediaMetaData()
        media = self.p.get_media()
        if media:
            try:
                title = media.get_meta(self.vlc.Meta.Title)
                if title:
                    result.insert(
                        QMediaMetaData.Key.Title,
                        (
                            title.decode(errors="replace")
                            if isinstance(title, bytes)
                            else title
                        ),
                    )
            finally:
                media.release()
        return result

    def descriptions(self, kind):
        items = []
        for _, name in self.tracks[kind]:
            meta = QMediaMetaData()
            meta.insert(
                QMediaMetaData.Key.Title,
                (
                    name.decode(errors="replace")
                    if isinstance(name, bytes)
                    else name or ""
                ),
            )
            items.append(meta)
        return items

    def active(self, kind, track):
        return next((j for j, (i, _) in enumerate(self.tracks[kind]) if i == track), -1)

    def audioTracks(self):
        return self.descriptions(0)

    def subtitleTracks(self):
        return self.descriptions(1)

    def activeAudioTrack(self):
        return self.active(0, self.p.audio_get_track())

    def activeSubtitleTrack(self):
        return self.active(1, self.p.video_get_spu())

    def attach_ass(self, path):
        self._next_tracks = 0
        return (
            self.p.add_slave(
                self.vlc.MediaSlaveType.subtitle, path.absolute().as_uri(), True
            )
            == 0
        )

    def subtitle_delay(self, ms):
        return self.p.video_set_spu_delay(ms * 1000) == 0

    def setActiveAudioTrack(self, index):
        if 0 <= index < len(self.tracks[0]):
            self.p.audio_set_track(self.tracks[0][index][0])

    def setActiveSubtitleTrack(self, index):
        if -1 <= index < len(self.tracks[1]):
            self.p.video_set_spu(-1 if index == -1 else self.tracks[1][index][0])
