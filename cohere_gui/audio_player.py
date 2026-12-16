"""Compact playback controls for the selected transcript."""

from PySide6.QtCore import QBuffer, QIODevice, QSignalBlocker, Qt, Signal, Slot
from PySide6.QtWidgets import QHBoxLayout, QSlider, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, CaptionLabel, ComboBox, PushButton

from cohere_asr.audio import SAMPLING_RATE

from .i18n import tr, track_label
from .review_audio import HEADER_SIZE, AudioPreparation, EchoPreview
from .time_text import format_time


def _media_player(parent):
    # A missing multimedia backend must not prevent editing or export.
    from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer

    device = QMediaDevices.defaultAudioOutput()
    if device.isNull():
        raise RuntimeError
    player = QMediaPlayer(parent)
    if not player.isAvailable():
        player.deleteLater()
        raise RuntimeError
    output = QAudioOutput(device, player)
    player.setAudioOutput(output)
    devices = QMediaDevices(player)
    devices.audioOutputsChanged.connect(parent._check_output)
    return player


class AudioPlayer(QWidget):
    position_changed = Signal(int)  # milliseconds on the subtitle timeline, -1 to clear

    def __init__(self, parent=None, *, stacked=False):
        super().__init__(parent)
        self.transcript = None
        self.preview = None
        self._job = None
        self._player = None
        self._loaded = False
        self._playing = False
        self._position = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.track = CaptionLabel()
        controls = QHBoxLayout()
        info = QHBoxLayout() if stacked else controls
        info.addWidget(self.track)
        if stacked:
            info.addStretch()
            layout.addLayout(info)
        layout.addLayout(controls)
        self.toggle = PushButton(tr("player.play"))
        self.back = PushButton(tr("player.back"))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName(tr("player.position"))
        self.slider.setTracking(False)
        self.slider.setSingleStep(1000)
        self.slider.setPageStep(5000)
        self.clock = BodyLabel()
        self.speed = ComboBox()
        self.speed.setAccessibleName(tr("player.speed"))
        for rate in (0.75, 1.0, 1.25, 1.5, 2.0):
            self.speed.addItem(f"{rate:g}×", userData=rate)
        self.speed.setCurrentIndex(1)
        for widget in (self.toggle, self.back, self.slider):
            controls.addWidget(widget, int(widget is self.slider))
        info.addWidget(self.clock)
        info.addWidget(self.speed)
        self.message = CaptionLabel()
        self.message.setWordWrap(True)
        self.message.hide()
        layout.addWidget(self.message)

        self.toggle.clicked.connect(self._toggle)
        self.back.clicked.connect(lambda: self.seek(max(0, self._position - 5000)))
        self.slider.sliderMoved.connect(self._show_time)
        self.slider.valueChanged.connect(self.seek)
        self.speed.currentIndexChanged.connect(self._change_speed)

    def select(self, transcript):
        self.preview = None
        self.stop()
        self.slider.setEnabled(True)
        self.transcript = transcript
        self.setVisible(transcript is not None)
        if transcript is not None:
            self.track.setText(track_label(transcript.audio_track, transcript.echo_reference))
            with QSignalBlocker(self.slider):
                self.slider.setRange(0, round(transcript.duration * 1000))
            self._show_time(0)

    def select_preview(self, source, pair):
        self.select(None)
        if pair:
            self.preview = EchoPreview(source, pair)
            self.track.setText(track_label(pair.microphone, pair.reference))
            self.slider.setRange(0, 0)
            self.slider.setEnabled(False)
            self._show_time(0)
            self._set_playing(False)
            self.show()

    def stop(self):
        if self._job is not None:
            self._job.cancelled.set()
            self._job = None
        player, self._player = self._player, None
        self._loaded = False
        if player is not None:
            player.stop()
            player.deleteLater()
        self._set_playing(False)
        self.message.hide()
        self._position = 0
        with QSignalBlocker(self.slider):
            self.slider.setValue(0)
        self._show_time(0)
        self.position_changed.emit(-1)

    def _fail(self, key="player.unavailable"):
        self.stop()
        self.message.setText(tr(key))
        self.message.show()

    def _check_output(self):
        from PySide6.QtMultimedia import QMediaDevices

        if self._player is not None and self.sender() is not None and self.sender().parent() is self._player:
            output = self._player.audioOutput()
            if output is None or output.device() not in QMediaDevices.audioOutputs():
                self._fail("player.output")

    def is_playing(self):
        return self._playing and self._loaded

    def has_preview(self):
        return self._job is not None or self._player is not None

    def _set_playing(self, playing):
        self._playing = playing
        play_key = "aec.preview" if self.preview else "player.play"
        self.toggle.setText(tr("player.pause" if playing else play_key))

    def _toggle(self):
        if not self._playing:
            self.play_at(0 if self._position >= self.slider.maximum() else self._position)
        elif self._loaded:
            self._player.pause()
            self._set_playing(False)
        else:
            position = self._position
            self.stop()
            self._set_position(position)

    def play_at(self, ms: int):
        if self.transcript is None and self.preview is None:
            return
        if not self.preview and not 0 <= ms < self.slider.maximum():
            self._fail("player.outside")
            return
        self.seek(ms)
        self._set_playing(True)
        if self._loaded:
            self._player.play()
        elif self._job is None and self._player is None:
            self.message.setText(tr("player.preparing"))
            self.message.show()
            self._job = AudioPreparation(self.preview or self.transcript)
            self._job.ready.connect(self._prepared, Qt.ConnectionType.QueuedConnection)
            self._job.start()

    @Slot("QByteArray", bool)
    def _prepared(self, data, changed):
        if self._job is None or self.sender() is not self._job:
            return
        job, self._job = self._job, None
        if data.isEmpty():
            self._fail("player.changed" if changed else job.error_key)
            return
        if self.preview:
            self.slider.setMaximum(round((data.size() - HEADER_SIZE) * 1000 / (2 * SAMPLING_RATE)))
            self.slider.setEnabled(True)
            self._show_time(0)
        try:
            player = self._player = _media_player(self)
            buffer = QBuffer(player)
            buffer.setData(data)
            buffer.open(QIODevice.OpenModeFlag.ReadOnly)
            player.mediaStatusChanged.connect(self._status)
            player.errorOccurred.connect(self._error)
            player.positionChanged.connect(self._tick)
            player.setSourceDevice(buffer)
        except (ImportError, OSError, RuntimeError):
            self._fail("player.output")

    def _status(self, status):
        player = self._player
        if player is None or self.sender() is not player:
            return
        if status == player.MediaStatus.InvalidMedia:
            self._fail()
        elif status == player.MediaStatus.EndOfMedia:
            self._set_playing(False)
            self._set_position(self.slider.maximum())
        elif status == player.MediaStatus.LoadedMedia and not self._loaded:
            if not player.hasAudio() or not player.isSeekable():
                self._fail()
                return
            self._loaded = True
            self.message.hide()
            self._change_speed()
            player.setPosition(self._position)
            if self._playing:
                player.play()

    def _error(self, *_):
        if self._player is not None and self.sender() is self._player:
            self._fail()

    def _change_speed(self):
        if self._loaded:
            self._player.setPlaybackRate(self.speed.currentData())

    def seek(self, ms: int):
        if ms >= self.slider.maximum() and self._playing:
            self._toggle()
        self._set_position(ms)
        if self._loaded:
            self._player.setPosition(ms)

    def _tick(self, ms):
        if self._loaded and self.sender() is self._player:
            self._set_position(ms)
            if ms >= self.slider.maximum() and self._playing:
                self._set_playing(False)
                self._player.pause()

    def _set_position(self, ms):
        self._position = ms
        if not self.slider.isSliderDown():
            with QSignalBlocker(self.slider):
                self.slider.setValue(ms)
            self._show_time(ms)
        self.position_changed.emit(ms)

    def _show_time(self, ms):
        offset = 2 if self.slider.maximum() < 3600000 else 0
        now = format_time(ms / 1000)[offset:-4]
        end = format_time(self.slider.maximum() / 1000)[offset:-4]
        self.clock.setText(f"{now} / {end}")
