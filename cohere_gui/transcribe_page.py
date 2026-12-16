# coding:utf-8
"""Pick files and options, then run and follow the transcription."""

import os
from html import escape
from typing import List, Optional, Tuple

from av.error import FFmpegError
from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QListWidgetItem, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)
from qfluentwidgets import (BodyLabel, CaptionLabel, CheckBox, ComboBox, DoubleSpinBox, InfoBar, ListWidget, MessageBoxBase,
                            PlainTextEdit, PrimaryPushButton, ProgressBar, PushButton, SwitchButton)

from cohere_asr.audio import AudioTrack, audio_tracks
from cohere_asr.chinese_script import ChineseScript
from cohere_asr.languages import LANGUAGE_NAMES
from cohere_asr.progress import Stage
from cohere_asr.voice_detection import VoiceDetection
from cohere_asr.request import TRANSCRIPT_MODES, EchoCancellation, TranscriptionRequest
from cohere_asr.word_grouping import LineStyle

from .audio_player import AudioPlayer
from .i18n import tr, track_label
from .settings import LanguageProfile
from .time_text import format_duration
from .widgets import Page, option_row, select_by_data

MEDIA_EXTENSIONS = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma",
                    ".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".ts")

STAGE_LABELS = {
    Stage.READING_AUDIO: "transcribe.stage.reading_audio",
    Stage.FINDING_SPEECH: "transcribe.stage.finding_speech",
    Stage.TRANSCRIBING: "transcribe.stage.transcribing",
}
CHINESE_SCRIPT_LABELS = {
    ChineseScript.AS_IS: "transcribe.chinese.as_is",
    ChineseScript.TRADITIONAL: "transcribe.chinese.traditional",
    ChineseScript.SIMPLIFIED: "transcribe.chinese.simplified",
}
LINE_STYLE_LABELS = {
    LineStyle.SPEECH: "transcribe.line_style.speech",
    LineStyle.SONG: "transcribe.line_style.song",
}


class MediaItem(QListWidgetItem):
    """The selection belongs to this list entry and expires when it is removed."""

    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self.setToolTip(f"<span>{escape(path)}</span>")
        self.set_tracks((1,))

    def set_tracks(self, numbers: Tuple[int, ...], echo: Optional[EchoCancellation] = None) -> None:
        self.tracks = numbers
        self.echo = echo
        label = " + ".join(track_label(n, echo.reference if echo and n == echo.microphone else None)
                           for n in numbers)
        self.setText(f"{label}   ·   {self.path}")


class AudioTrackDialog(MessageBoxBase):
    def __init__(self, parent, item: MediaItem, tracks: List[AudioTrack]):
        super().__init__(parent)
        self.path = item.path
        width = min(800, parent.width() - 36)
        self.widget.setFixedWidth(width)
        # Scroll only the choices. The confirmation buttons always stay in view.
        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet("QScrollArea, QWidget#trackChoices { background: transparent; }")
        self.scroll.setWidgetResizable(True)
        self.viewLayout.addWidget(self.scroll)
        body = QWidget()
        body.setObjectName("trackChoices")
        rows = QVBoxLayout(body)
        rows.setContentsMargins(0, 0, 4, 0)
        rows.setSpacing(8)
        rows.addWidget(BodyLabel(tr("transcribe.track_hint")))
        source = CaptionLabel()
        source.setTextFormat(Qt.TextFormat.PlainText)
        source.setText(source.fontMetrics().elidedText(item.path, Qt.TextElideMode.ElideMiddle, width - 90))
        source.setToolTip(item.toolTip())
        rows.addWidget(source)
        choices = ListWidget()
        choices.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        choices.setFixedHeight(120 if parent.height() < 650 else 160)
        self.boxes = {}
        self.microphone = ComboBox()
        self.reference = ComboBox()
        combo_width = max(130, width - 370)
        for combo in (self.microphone, self.reference):
            combo.setFixedWidth(combo_width)
            combo.addItem(tr("aec.choose"))
        for track in tracks:
            parts = (tr("transcribe.track", number=track.number), track.title, track.language)
            label = " · ".join(part for part in parts if part)
            box = CheckBox()
            text = box.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, width - 150)
            box.setText(text.replace("&", "&&"))
            for combo in (self.microphone, self.reference):
                combo.addItem(combo.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, combo_width - 65),
                              userData=track.number)
            box.setToolTip(f"<span>{escape(label)}</span>")
            box.setChecked(track.number in item.tracks)
            self.boxes[track.number] = box
            entry = QListWidgetItem(choices)
            entry.setSizeHint(box.sizeHint())
            choices.setItemWidget(entry, box)
            box.toggled.connect(self._update_ok)
        rows.addWidget(choices)
        assigned = set(item.tracks)
        if item.echo:
            assigned.add(item.echo.reference)
            select_by_data(self.microphone, item.echo.microphone)
            select_by_data(self.reference, item.echo.reference)
        missing = [str(number) for number in sorted(assigned) if number not in self.boxes]
        if missing:
            missing_label = CaptionLabel(tr("transcribe.track_missing", number=", ".join(missing)))
            missing_label.setWordWrap(True)
            rows.addWidget(missing_label)
        self.aec = CheckBox(tr("aec.enable"))
        self.aec.setChecked(item.echo is not None)
        rows.addWidget(self.aec)
        self.aec.setVisible(len(tracks) > 1 or item.echo is not None)
        hint = CaptionLabel(tr("aec.hint"))
        hint.setWordWrap(True)
        self.echo_controls = [hint, option_row(tr("aec.microphone"), self.microphone),
                              option_row(tr("aec.reference"), self.reference)]
        for control in self.echo_controls:
            rows.addWidget(control)
        self.player = AudioPlayer(stacked=True)
        rows.addWidget(self.player)
        self.scroll.setWidget(body)
        body.installEventFilter(self)
        self.aec.toggled.connect(self._update_ok)
        self.microphone.currentIndexChanged.connect(self._update_ok)
        self.reference.currentIndexChanged.connect(self._update_ok)
        self._update_ok()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.LayoutRequest and hasattr(self, "scroll") and obj is self.scroll.widget():
            # Recompute after toggling AEC or showing a player message.
            height = obj.heightForWidth(self.widget.width() - 76)
            self.scroll.setFixedHeight(min(max(obj.minimumSizeHint().height(), height),
                                           max(80, self.height() - self.buttonGroup.height() - 84)))
        return super().eventFilter(obj, event)

    def selected_tracks(self) -> Tuple[int, ...]:
        return tuple(number for number, box in self.boxes.items() if box.isChecked())

    def selected_echo(self) -> Optional[EchoCancellation]:
        mic, ref = self.microphone.currentData(), self.reference.currentData()
        if self.aec.isChecked() and mic in self.selected_tracks() and ref and mic != ref:
            return EchoCancellation(mic, ref)
        return None

    def _update_ok(self) -> None:
        for control in self.echo_controls:
            control.setVisible(self.aec.isChecked())
        pair = self.selected_echo()
        self.player.select_preview(self.path, pair)
        self.yesButton.setEnabled(bool(self.selected_tracks()) and (not self.aec.isChecked() or pair is not None))

    def done(self, code):
        # Stop immediately, before the dialog's fade-out animation.
        self.player.stop()
        super().done(code)

    def hideEvent(self, event):
        self.player.stop()
        super().hideEvent(event)


class TranscribePage(Page):
    start_requested = Signal()
    cancel_requested = Signal()

    def __init__(self, parent=None):
        super().__init__("transcribePage", tr("transcribe.title"), parent)
        self.column.setContentsMargins(36, 12, 36, 12)
        self.column.setSpacing(8)
        self.running = False
        self._build_file_card()
        self._build_options_card()
        self._build_run_area()

    # --- building ---------------------------------------------------------------------------------

    def _build_file_card(self) -> None:
        rows = self.add_card()
        rows.setContentsMargins(20, 8, 20, 8)
        rows.setSpacing(6)
        rows.addWidget(BodyLabel(tr("transcribe.files")))
        self.file_list = ListWidget()
        self.file_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.file_list.setMinimumHeight(116)
        # Use the minimum on short screens so Start still fits below the profile bar.
        self.file_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.file_list.itemDoubleClicked.connect(self._choose_track)
        rows.addWidget(self.file_list)

        buttons = QHBoxLayout()
        self.track_button = PushButton(tr("transcribe.choose_track"))
        self.track_button.clicked.connect(self._choose_selected_track)
        for label, action in (("transcribe.add_files", self._add_files),
                              ("transcribe.add_folder", self._add_folder),
                              ("transcribe.remove", self._remove_selected),
                              ("transcribe.clear", self.file_list.clear)):
            button = PushButton(tr(label))
            button.clicked.connect(action)
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self.track_button)
        rows.addLayout(buttons)

    def _build_options_card(self) -> None:
        rows = self.add_card()
        rows.setContentsMargins(20, 8, 20, 8)
        rows.setSpacing(6)
        self.language = ComboBox()
        self.language.addItem(tr("transcribe.language.auto"), userData="")
        for code, native_name in LANGUAGE_NAMES.items():  # native names need no translation
            self.language.addItem(f"{native_name} ({code})", userData=code)
        rows.addWidget(option_row(tr("transcribe.language"), self.language, tr("transcribe.language.hint")))

        self.mode = ComboBox()
        for mode in TRANSCRIPT_MODES:
            self.mode.addItem(tr(f"transcribe.mode.{mode}"), userData=mode)
        rows.addWidget(option_row(tr("transcribe.mode"), self.mode))

        self.line_style = ComboBox()
        for style, label_key in LINE_STYLE_LABELS.items():
            self.line_style.addItem(tr(label_key), userData=style.value)
        rows.addWidget(option_row(tr("transcribe.line_style"), self.line_style, tr("transcribe.line_style.hint")))

        self.use_voice_detection = SwitchButton()
        self.use_voice_detection.setOnText(tr("common.on"))
        self.use_voice_detection.setOffText(tr("common.off"))
        rows.addWidget(option_row(tr("transcribe.vad"), self.use_voice_detection))
        self.voice_threshold = DoubleSpinBox()
        self.voice_threshold.setRange(0.1, 0.9)
        self.voice_threshold.setSingleStep(0.05)
        self.voice_threshold.setDecimals(2)
        # The Fluent spin box puts its two arrow buttons inside the field; without room the value is cut off.
        self.voice_threshold.setMinimumWidth(150)
        rows.addWidget(option_row(tr("transcribe.vad.threshold"), self.voice_threshold, tr("transcribe.vad.hint")))
        self.use_voice_detection.checkedChanged.connect(self.voice_threshold.setEnabled)

        self.chinese_script = ComboBox()
        for script, label_key in CHINESE_SCRIPT_LABELS.items():
            self.chinese_script.addItem(tr(label_key), userData=script.value)
        rows.addWidget(option_row(tr("transcribe.chinese"), self.chinese_script))

    def _build_run_area(self) -> None:
        actions = QHBoxLayout()
        self.start_button = PrimaryPushButton(tr("transcribe.start"))
        self.start_button.clicked.connect(self._on_start_clicked)
        self.current_file = BodyLabel()
        self.current_file.setTextFormat(Qt.TextFormat.PlainText)
        self.current_file.setMinimumWidth(0)
        self.current_file.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.stage = CaptionLabel()
        actions.addWidget(self.start_button)
        actions.addSpacing(12)
        actions.addWidget(self.current_file, stretch=1)
        actions.addWidget(self.stage)
        self.column.addLayout(actions)

        self.progress = ProgressBar()
        self.progress.setRange(0, 1000)
        self.column.addWidget(self.progress)
        self.log = PlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(80)
        self.log.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.column.addWidget(self.log, stretch=1)

    # --- files ------------------------------------------------------------------------------------

    def _items(self) -> List[MediaItem]:
        return [self.file_list.item(row) for row in range(self.file_list.count())]

    def paths(self) -> List[str]:
        return [item.path for item in self._items()]

    def add_paths(self, paths: List[str]) -> None:
        """Add media files; a folder adds the media files directly inside it."""
        existing = set(self.paths())
        for path in _with_folders_opened(paths):
            path = os.path.normpath(path)
            if path not in existing and path.lower().endswith(MEDIA_EXTENSIONS):
                self.file_list.addItem(MediaItem(path))
                existing.add(path)

    def _choose_selected_track(self) -> None:
        items = self._items() if self.file_list.count() == 1 else self.file_list.selectedItems()
        if len(items) != 1:
            InfoBar.info(tr("transcribe.choose_track"), tr("transcribe.select_one"), parent=self.window())
            return
        self._choose_track(items[0])

    def _choose_track(self, item: MediaItem) -> None:
        try:
            tracks = audio_tracks(item.path)
        except (FFmpegError, OSError, ValueError):
            InfoBar.error(tr("transcribe.choose_track"), tr("transcribe.probe_failed"), parent=self.window())
            return
        if not tracks:
            InfoBar.error(tr("transcribe.choose_track"), tr("transcribe.no_audio"), parent=self.window())
            return
        dialog = AudioTrackDialog(self.window(), item, tracks)
        if dialog.exec() and dialog.yesButton.isEnabled():
            item.set_tracks(dialog.selected_tracks(), dialog.selected_echo())
        dialog.deleteLater()

    def _add_files(self) -> None:
        pattern = " ".join(f"*{extension}" for extension in MEDIA_EXTENSIONS)
        paths, _ = QFileDialog.getOpenFileNames(self, tr("transcribe.add_files"), "",
                                                f"{tr('transcribe.file_filter')} ({pattern})")
        self.add_paths(paths)

    def _add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("common.choose_folder"))
        if folder:
            self.add_paths([folder])

    def _remove_selected(self) -> None:
        for item in self.file_list.selectedItems():
            self.file_list.takeItem(self.file_list.row(item))

    # --- running ----------------------------------------------------------------------------------

    def request(self) -> TranscriptionRequest:
        voice_detection = (VoiceDetection(threshold=round(self.voice_threshold.value(), 2))
                           if self.use_voice_detection.isChecked() else None)
        return TranscriptionRequest(
            audio_tracks={item.path: item.tracks for item in self._items() if item.tracks != (1,)},
            echo_cancellation={item.path: item.echo for item in self._items() if item.echo},
            language=self.language.currentData() or None,
            transcript_mode=self.mode.currentData(),
            voice_detection=voice_detection,
            chinese_script=ChineseScript(self.chinese_script.currentData()),
            line_style=LineStyle(self.line_style.currentData()),
        )

    def start_running(self) -> None:
        self.running = True
        self.start_button.setText(tr("transcribe.cancel"))
        self.progress.setValue(0)
        self.log.clear()

    def stop_running(self) -> None:
        self.running = False
        self.start_button.setText(tr("transcribe.start"))
        self.stage.setText("")

    def show_progress(self, fraction: float, stage: str, seconds_left: float) -> None:
        self.progress.setValue(round(fraction * 1000))
        time_left = tr("transcribe.estimating") if seconds_left < 0 else tr("transcribe.time_left",
                                                                            time=format_duration(seconds_left))
        self.stage.setText(f"{tr(STAGE_LABELS[Stage(stage)])} · {time_left}")

    def show_finished(self) -> None:
        self.progress.setValue(self.progress.maximum())
        self.stage.setText("")

    def show_current_file(self, text: str) -> None:
        self.current_file.setText(text)
        self.current_file.setToolTip(f"<span>{escape(text)}</span>" if text else "")

    def add_log_line(self, text: str) -> None:
        self.log.appendPlainText(text)

    def _on_start_clicked(self) -> None:
        (self.cancel_requested if self.running else self.start_requested).emit()

    # --- settings ---------------------------------------------------------------------------------

    def apply_settings(self, settings: LanguageProfile) -> None:
        select_by_data(self.language, settings.language)
        select_by_data(self.mode, settings.transcript_mode)
        self.use_voice_detection.setChecked(settings.use_voice_detection)
        self.voice_threshold.setValue(settings.voice_threshold)
        self.voice_threshold.setEnabled(settings.use_voice_detection)
        select_by_data(self.chinese_script, settings.chinese_script)
        select_by_data(self.line_style, settings.line_style)

    def store_settings(self, settings: LanguageProfile) -> None:
        settings.language = self.language.currentData()
        settings.transcript_mode = self.mode.currentData()
        settings.use_voice_detection = self.use_voice_detection.isChecked()
        settings.voice_threshold = round(self.voice_threshold.value(), 2)
        settings.chinese_script = self.chinese_script.currentData()
        settings.line_style = self.line_style.currentData()


def _with_folders_opened(paths: List[str]) -> List[str]:
    opened = []
    for path in paths:
        if os.path.isdir(path):
            opened.extend(sorted(os.path.join(path, name) for name in os.listdir(path)))
        else:
            opened.append(path)
    return opened
