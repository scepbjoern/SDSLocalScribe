# coding:utf-8
"""Review and edit transcripts line by line, then export subtitle files."""

import os
from collections import Counter
from html import escape
from typing import Dict, List

from PySide6.QtCore import Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QPainter
from PySide6.QtWidgets import (QAbstractItemDelegate, QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView,
                               QTableWidgetItem, QWidget)
from qfluentwidgets import (BodyLabel, CaptionLabel, CheckBox, ComboBox, PrimaryPushButton, PushButton, SwitchButton,
                            TableWidget, themeColor)

from cohere_asr.export_names import export_base_paths, export_directory
from cohere_asr.subtitle_writers import RENDERERS, SUBTITLE_FORMATS, WORD_TIMED_RENDERERS, ExportOptions
from cohere_asr.transcript import ResultKey, SubtitleLine, Transcript

from .audio_player import AudioPlayer
from .i18n import tr, track_label
from .settings import AppSettings
from .time_text import format_time, parse_time
from .widgets import FolderPicker, Page, option_row, select_by_data

ENCODING_LABELS = {"utf-8": "results.encoding.utf8", "utf-8-sig": "results.encoding.utf8_bom"}
START_COLUMN, END_COLUMN, TEXT_COLUMN, PLAY_COLUMN = range(4)


class ResultChoice(ComboBox):
    """Keep each popup action bound to its result even if the list changes."""
    about_to_change = Signal()

    def _showComboMenu(self):
        super()._showComboMenu()
        if self.dropMenu is not None:
            for index, action in enumerate(self.dropMenu.actions()):
                key = self.itemData(index)
                action.triggered.connect(lambda checked=False, key=key: select_by_data(self, key))

    def _onItemClicked(self, index):
        # Ignore Fluent's second callback. It derives an index from the old
        # display text, which can now refer to another item or no item at all.
        pass

    def setCurrentIndex(self, index):
        if 0 <= index < self.count() and index != self.currentIndex():
            self.about_to_change.emit()
            super().setCurrentIndex(index)

    def menu_is_open(self):
        return self.dropMenu is not None and self.dropMenu.isVisible()


class ReviewTable(TableWidget):
    """Paint playback separately so model changes never reset a live cell editor."""
    play_row = Signal(int)
    active_row = -1

    def mousePressEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and index.column() == PLAY_COLUMN:
            row = index.row()
            if self.is_editing():
                self.commit_current_edit()
            self.play_row.emit(row)
            return
        super().mousePressEvent(event)

    def highlight(self, row, *, follow=True):
        if row == self.active_row:
            return
        self.active_row = row
        self.viewport().update()
        if follow:
            self.follow_active_row()

    def is_editing(self):
        return self.state() == QAbstractItemView.State.EditingState

    def follow_active_row(self):
        if self.active_row >= 0 and not self.is_editing():
            self.scrollToItem(self.item(self.active_row, TEXT_COLUMN))

    def commit_current_edit(self):
        if not self.is_editing():
            return
        editor = self.indexWidget(self.currentIndex())
        if editor is not None:
            self.commitData(editor)
            self.closeEditor(editor, QAbstractItemDelegate.EndEditHint.NoHint)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.active_row >= 0:
            color = themeColor()
            color.setAlpha(52)
            painter = QPainter(self.viewport())
            painter.fillRect(0, self.rowViewportPosition(self.active_row), self.viewport().width(),
                             self.rowHeight(self.active_row), color)
            painter.end()


class ResultsPage(Page):
    export_requested = Signal(list)  # the Transcripts to export
    gemini_requested = Signal(object)
    open_folder_failed = Signal(str)
    invalid_time = Signal(str)  # the text that was not a time

    def __init__(self, parent=None):
        super().__init__("resultsPage", tr("results.title"), parent)
        self.transcripts: Dict[ResultKey, Transcript] = {}
        self.name_template = None
        self._edited = set()
        self._preparing_text = False
        self._build_editor_card()
        self._build_export_card()
        self._show_selected()

    # --- building ---------------------------------------------------------------------------------

    def _build_editor_card(self) -> None:
        rows = self.add_card()
        self.file_choice = ResultChoice()
        self.file_choice.setMinimumWidth(360)
        self.file_choice.setMaximumWidth(540)
        self.file_choice.currentIndexChanged.connect(self._show_selected)
        rows.addWidget(option_row(tr("results.file"), self.file_choice))

        self.empty_label = BodyLabel(tr("results.empty"))
        rows.addWidget(self.empty_label)
        self.player = AudioPlayer()
        self.player.position_changed.connect(self._highlight_position)
        rows.addWidget(self.player)
        self.table = ReviewTable()
        self.file_choice.about_to_change.connect(self.table.commit_current_edit)
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels([tr("results.col.start"), tr("results.col.end"),
                                              tr("results.col.text"), tr("player.play")])
        self.table.horizontalHeader().setSectionResizeMode(PLAY_COLUMN, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(TEXT_COLUMN, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked)
        self.table.setMinimumHeight(250)
        self.table.play_row.connect(self._play_row)
        self.table.itemChanged.connect(self._on_cell_edited)
        # Losing focus closes the editor before mousePressEvent identifies the clicked row.
        # Let that press choose its target before following the current playback position.
        self.table.itemDelegate().closeEditor.connect(self._resume_follow, Qt.ConnectionType.QueuedConnection)
        rows.addWidget(self.table)
        hint = CaptionLabel(tr("results.edit_hint"))
        hint.setWordWrap(True)
        rows.addWidget(hint)

    def _build_export_card(self) -> None:
        rows = self.add_card()
        rows.setSpacing(6)
        formats = QWidget()
        format_line = QHBoxLayout(formats)
        format_line.setContentsMargins(0, 0, 0, 0)
        self.format_boxes = {name: CheckBox(name.upper()) for name in SUBTITLE_FORMATS}
        for box in self.format_boxes.values():
            format_line.addWidget(box)
        rows.addWidget(option_row(tr("results.formats"), formats))

        self.word_timing = SwitchButton()
        self.word_timing.setOnText(tr("common.on"))
        self.word_timing.setOffText(tr("common.off"))
        rows.addWidget(option_row(tr("results.word_timing"), self.word_timing, tr("results.word_timing.hint")))

        self.output_dir = FolderPicker(tr("results.output_dir.placeholder"))
        self.output_dir.path.setMinimumWidth(145)
        self.output_dir.path.setAccessibleName(tr("results.output_dir"))
        self.open_folder = PushButton(tr("results.open_folder"))
        self.output_dir.layout().addWidget(self.open_folder)
        self.open_folder.clicked.connect(self._open_output_folder)
        self.output_dir.path.textChanged.connect(self._refresh_open_folder)
        rows.addWidget(option_row(tr("results.output_dir"), self.output_dir))

        self.encoding = ComboBox()
        for encoding, label_key in ENCODING_LABELS.items():
            self.encoding.addItem(tr(label_key), userData=encoding)
        rows.addWidget(option_row(tr("results.encoding"), self.encoding))

        actions = QGridLayout()
        actions.setVerticalSpacing(6)
        self.export_current = PrimaryPushButton(tr("results.export_current"))
        self.export_all = PushButton(tr("results.export_all"))
        self.export_current.clicked.connect(lambda: self._request_export(all_results=False))
        self.export_all.clicked.connect(lambda: self._request_export(all_results=True))
        actions.addWidget(self.export_current, 0, 0)
        actions.addWidget(self.export_all, 0, 1)
        self.gemini = PushButton(tr("gemini.action"))
        self.gemini.clicked.connect(self._request_gemini)
        actions.addWidget(self.gemini, 1, 0)
        self.file_names = PushButton(tr("names.title"))
        actions.addWidget(self.file_names, 1, 1)
        rows.addLayout(actions)

    # --- transcripts ------------------------------------------------------------------------------

    def add_transcript(self, transcript: Transcript) -> None:
        reviewing = (self._preparing_text or self.table.is_editing() or self.player.has_preview()
                     or self.file_choice.menu_is_open())
        current = self.file_choice.currentData()
        # A repeat may refresh an untouched result. Never replace corrections or
        # move a live editor or player to a different set of lines.
        previous = next((key for key in reversed(self.transcripts)
                         if key[:2] == (transcript.source_path, transcript.audio_track)), None)
        if previous:
            transcript.version = previous[2]
        if (previous in self._edited or (reviewing and previous == current)
                or (previous and self.transcripts[previous].echo_reference != transcript.echo_reference)):
            transcript.version += 1
        key = transcript.key
        new = key not in self.transcripts
        self.transcripts[key] = transcript
        if new:
            self.file_choice.addItem("", userData=key)
        self._label_file_choices()
        if reviewing:
            return
        if key == current:
            self._show_selected()
        else:
            select_by_data(self.file_choice, key)

    def all_transcripts(self) -> List[Transcript]:
        return list(self.transcripts.values())

    def _label_file_choices(self) -> None:
        metrics = self.file_choice.fontMetrics()
        sources = {result.source_path for result in self.transcripts.values()}
        uses = Counter(os.path.basename(path) for path in sources)
        for index, (path, track, version) in enumerate(self.transcripts):
            name = os.path.basename(path)
            result = self.transcripts[path, track, version]
            label = track_label(track, result.echo_reference)
            if version > 1:
                label += f" ({tr('results.version', number=version)})"
            # Keep the complete track/version prefix separate from arbitrary filenames.
            source = path if uses[name] > 1 else name
            label += " · "
            if metrics.horizontalAdvance(label + source) > 460:
                label = f"#{index + 1} · " + label
                source = metrics.elidedText(source, Qt.TextElideMode.ElideMiddle,
                                            max(0, 460 - metrics.horizontalAdvance(label)))
            label += source
            if self.file_choice.itemText(index) != label:
                self.file_choice.setItemText(index, label)

    def selected_formats(self) -> List[str]:
        return [name for name, box in self.format_boxes.items() if box.isChecked()]

    def export_options(self) -> ExportOptions:
        renderers = WORD_TIMED_RENDERERS if self.word_timing.isChecked() else RENDERERS
        return ExportOptions(self.selected_formats(), self.output_dir.folder() or None, self.encoding.currentData(),
                             renderers, self.name_template)

    def suggested_basename(self, result: Transcript) -> str:
        """The concrete result's export name, without its folder or format extension."""
        paths = export_base_paths(self.all_transcripts(), self.output_dir.folder(), self.name_template)
        return os.path.basename(paths[result.key])

    def _selected(self):
        return self.transcripts.get(self.file_choice.currentData())

    def output_folder(self, result=None) -> str:
        configured = self.output_dir.folder()
        return export_directory(result.source_path, configured) if result is not None else configured

    def _refresh_open_folder(self) -> None:
        self.open_folder.setEnabled(bool(self.output_dir.folder() or self._selected()))

    def _open_output_folder(self) -> None:
        path = self.output_folder(self._selected())
        if not path:
            return
        if not os.path.isdir(path):
            self.open_folder_failed.emit(tr("results.folder_missing"))
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(path))):
            self.open_folder_failed.emit(tr("results.folder_open_failed"))

    def _request_export(self, *, all_results: bool) -> None:
        self.table.commit_current_edit()
        current = self._selected()
        if current is not None:
            self.export_requested.emit(self.all_transcripts() if all_results else [current])

    def _request_gemini(self) -> None:
        self.table.commit_current_edit()
        current = self._selected()
        if current is not None:
            # Background results can arrive inside the modal dialog's event loop.
            self._preparing_text = True
            try:
                self.gemini_requested.emit(current)
            finally:
                self._preparing_text = False

    def _shown_lines(self) -> List[SubtitleLine]:
        return self._selected().lines

    def _show_selected(self) -> None:
        transcript = self._selected()
        self.file_choice.setToolTip(f"<span>{escape(transcript.source_path)}</span>" if transcript else "")
        has_result = transcript is not None
        self.player.select(transcript)
        self.table.setVisible(has_result)
        self.empty_label.setVisible(not has_result)
        self.export_current.setEnabled(has_result)
        self.export_all.setEnabled(has_result)
        self.gemini.setEnabled(has_result)
        self._refresh_open_folder()
        if has_result:
            self._fill_table(self._shown_lines())

    def _fill_table(self, lines: List[SubtitleLine]) -> None:
        self.table.blockSignals(True)  # filling is not editing
        self.table.setRowCount(len(lines))
        for row, line in enumerate(lines):
            self.table.setItem(row, START_COLUMN, QTableWidgetItem(format_time(line.start)))
            self.table.setItem(row, END_COLUMN, QTableWidgetItem(format_time(line.end)))
            self.table.setItem(row, TEXT_COLUMN, QTableWidgetItem(line.text))
            play = QTableWidgetItem("▶")
            play.setFlags(Qt.ItemFlag.ItemIsEnabled)
            play.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            play.setToolTip(tr("player.line"))
            self.table.setItem(row, PLAY_COLUMN, play)
        self.table.blockSignals(False)
        self.table.resizeColumnToContents(START_COLUMN)
        self.table.resizeColumnToContents(END_COLUMN)

    def _play_row(self, row):
        self.player.play_at(round(self._shown_lines()[row].start * 1000))

    @Slot()
    def _resume_follow(self):
        if self.player.is_playing():
            self.table.follow_active_row()

    def _highlight_position(self, ms, *, follow=True):
        transcript = self.player.transcript
        if ms < 0 or transcript is None:
            self.table.highlight(-1)
        else:
            row = next((i for i, line in enumerate(transcript.lines)
                        if round(line.start * 1000) <= ms < round(line.end * 1000)), -1)
            self.table.highlight(row, follow=follow)

    def hideEvent(self, event):
        self.player.stop()
        super().hideEvent(event)

    def _on_cell_edited(self, item: QTableWidgetItem) -> None:
        """Write each edit straight into the transcript, so switching files or exporting keeps it."""
        line = self._shown_lines()[item.row()]
        if item.column() == TEXT_COLUMN:
            text = item.text().strip()
            if text != line.text:
                self._edited.add(self.file_choice.currentData())
                line.text = text
            return
        attribute = "start" if item.column() == START_COLUMN else "end"
        try:
            value = _checked_time(line, attribute, item.text())
            if value != getattr(line, attribute):
                self._edited.add(self.file_choice.currentData())
                setattr(line, attribute, value)
        except ValueError:
            self.invalid_time.emit(item.text())
        self.table.blockSignals(True)
        item.setText(format_time(getattr(line, attribute)))  # normalised, or the old value back
        self.table.blockSignals(False)
        self._highlight_position(self.player.slider.value(), follow=False)

    # --- settings ---------------------------------------------------------------------------------

    def apply_settings(self, settings: AppSettings) -> None:
        for name, box in self.format_boxes.items():
            box.setChecked(name in settings.export_formats)
        self.output_dir.set_folder(settings.output_dir)
        select_by_data(self.encoding, settings.encoding)
        self.word_timing.setChecked(settings.word_timing)

    def store_settings(self, settings: AppSettings) -> None:
        settings.export_formats = self.selected_formats()
        settings.output_dir = self.output_dir.folder()
        settings.encoding = self.encoding.currentData()
        settings.word_timing = self.word_timing.isChecked()


def _checked_time(line: SubtitleLine, attribute: str, text: str) -> float:
    """The edited start or end time; raises ValueError unless it parses and keeps start before end."""
    value = parse_time(text)
    start, end = (value, line.end) if attribute == "start" else (line.start, value)
    if start >= end:
        raise ValueError(text)
    return value
