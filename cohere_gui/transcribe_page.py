# coding:utf-8
"""Pick files and options, then run and follow the transcription."""

import os
from html import escape
from typing import List

from av.error import FFmpegError
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QFileDialog, QHBoxLayout, QListWidgetItem, QSizePolicy
from qfluentwidgets import (BodyLabel, CaptionLabel, ComboBox, DoubleSpinBox, InfoBar, ListWidget, MessageBoxBase,
                            PlainTextEdit, PrimaryPushButton, ProgressBar, PushButton, SwitchButton)

from cohere_asr.audio import AudioTrack, audio_tracks
from cohere_asr.chinese_script import ChineseScript
from cohere_asr.languages import LANGUAGE_NAMES
from cohere_asr.progress import Stage
from cohere_asr.voice_detection import VoiceDetection
from cohere_asr.request import TRANSCRIPT_MODES, TranscriptionRequest
from cohere_asr.word_grouping import LineStyle

from .i18n import tr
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
        self.set_track(1)

    def set_track(self, number: int) -> None:
        self.track = number
        self.setText(f"{tr('transcribe.track', number=number)}   ·   {self.path}")


class AudioTrackDialog(MessageBoxBase):
    def __init__(self, parent, item: MediaItem, tracks: List[AudioTrack]):
        super().__init__(parent)
        self.viewLayout.addWidget(BodyLabel(tr("transcribe.choose_track")))
        source = CaptionLabel()
        source.setTextFormat(Qt.TextFormat.PlainText)
        source.setText(source.fontMetrics().elidedText(item.path, Qt.TextElideMode.ElideMiddle, 460))
        source.setToolTip(item.toolTip())
        self.viewLayout.addWidget(source)
        self.tracks = ListWidget()
        self.tracks.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tracks.setFixedSize(460, 210)
        for track in tracks:
            parts = (tr("transcribe.track", number=track.number), track.title, track.language)
            label = " · ".join(part for part in parts if part)
            entry = QListWidgetItem(label, self.tracks)
            entry.setToolTip(f"<span>{escape(label)}</span>")
        self.viewLayout.addWidget(self.tracks)
        if item.track > len(tracks):
            self.viewLayout.addWidget(CaptionLabel(tr("transcribe.track_missing", number=item.track)))
        else:
            self.tracks.setCurrentRow(item.track - 1)
        self.yesButton.setEnabled(bool(self.tracks.selectedItems()))
        self.tracks.itemSelectionChanged.connect(lambda: self.yesButton.setEnabled(bool(self.tracks.selectedItems())))
        self.tracks.itemDoubleClicked.connect(self.accept)


class TranscribePage(Page):
    start_requested = Signal()
    cancel_requested = Signal()

    def __init__(self, parent=None):
        super().__init__("transcribePage", tr("transcribe.title"), parent)
        self.running = False
        self._build_file_card()
        self._build_options_card()
        self._build_run_area()

    # --- building ---------------------------------------------------------------------------------

    def _build_file_card(self) -> None:
        rows = self.add_card()
        rows.addWidget(BodyLabel(tr("transcribe.files")))
        self.file_list = ListWidget()
        self.file_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.file_list.setMinimumHeight(150)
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
        self.log.setMinimumHeight(140)
        self.column.addWidget(self.log)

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
        if dialog.exec() and dialog.tracks.selectedItems():
            item.set_track(dialog.tracks.currentRow() + 1)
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
            audio_tracks={item.path: item.track for item in self._items() if item.track != 1},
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
