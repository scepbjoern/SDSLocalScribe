"""Prepare one local text file for manual use in Gemini."""

import os

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QSizePolicy
from qfluentwidgets import (BodyLabel, CaptionLabel, CheckBox, MessageBoxBase, PlainTextEdit,
                            PrimaryPushButton, PushButton)

from cohere_asr.export_names import InvalidExportName
from cohere_asr.subtitle_writers import plan_text_file, write_text_file
from cohere_asr.transcript import Transcript

from .i18n import tr, track_label
from .profile_bar import ProfileChoice, ProfileConfirmationDialog, ProfileNameDialog
from .prompt_resources import STANDARD_PROMPTS
from .settings import load_prompts, save_prompts
from .time_text import format_time


class GeminiDialog(MessageBoxBase):
    def __init__(self, parent, result: Transcript, suggested_path: str, settings_file: str, may_replace):
        super().__init__(parent)
        self.settings_file = settings_file
        self.suggested_path = suggested_path
        self.may_replace = may_replace
        # Snapshot the visible corrections only. Neither the source nor word metadata belongs in the text.
        lines = [line for line in result.lines if line.text.strip()]
        self.plain = "\n".join(line.text for line in lines)
        self.timed = "\n".join(f"[{format_time(line.start)} – {format_time(line.end)}] {line.text}"
                               for line in lines)
        self.widget.setFixedWidth(660)
        title = BodyLabel()
        title.setTextFormat(Qt.TextFormat.PlainText)
        label = " · ".join(("Gemini", track_label(result.audio_track, result.echo_reference),
                            tr("results.version", number=result.version), os.path.basename(result.source_path)))
        title.setText(title.fontMetrics().elidedText(label, Qt.TextElideMode.ElideMiddle, 600))
        self.viewLayout.addWidget(title)
        self.viewLayout.addWidget(CaptionLabel(tr("gemini.manual")))
        self._build_templates()

        prompt_row = QHBoxLayout()
        prompt_row.addWidget(BodyLabel(tr("gemini.prompt")))
        prompt_row.addStretch()
        self.revert = PushButton(tr("profile.reset"))
        self.revert.clicked.connect(self._load)
        prompt_row.addWidget(self.revert)
        self.viewLayout.addLayout(prompt_row)
        self.prompt = PlainTextEdit()
        self.prompt.setAccessibleName(tr("gemini.prompt"))
        self.prompt.setFixedHeight(100)
        self.prompt.setPlainText(tr("gemini.example"))
        self.viewLayout.addWidget(self.prompt)

        row = QHBoxLayout()
        row.addWidget(BodyLabel(tr("gemini.preview")))
        row.addStretch()
        self.timestamps = CheckBox(tr("gemini.times"))
        row.addWidget(self.timestamps)
        self.viewLayout.addLayout(row)
        self.preview = PlainTextEdit()
        self.preview.setAccessibleName(tr("gemini.preview"))
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(200)
        self.viewLayout.addWidget(self.preview)
        self.status = CaptionLabel()
        self.status.setWordWrap(True)
        self.viewLayout.addWidget(self.status)

        self.yesButton.hide()
        self.save = PrimaryPushButton(tr("gemini.save"))
        self.copy = PushButton(tr("gemini.copy"))
        self.buttonLayout.insertWidget(0, self.save, 1)
        self.buttonLayout.insertWidget(1, self.copy, 1)
        self.cancelButton.setText(tr("gemini.close"))
        self.save.clicked.connect(self._save_file)
        self.copy.clicked.connect(self._copy)
        for button in self.widget.findChildren(PushButton):
            button.setAutoDefault(False)
        self.prompt.textChanged.connect(self._refresh)
        self.timestamps.toggled.connect(self._refresh)
        self._refresh()
        self.prompt.setFocus()

    def _build_templates(self):
        try:
            self.prompts = load_prompts(self.settings_file)
        except (OSError, ValueError, RecursionError):
            self.prompts = None
            self.viewLayout.addWidget(CaptionLabel(tr("gemini.read_error")))
        row = QHBoxLayout()
        self.choice = ProfileChoice()
        self.choice.fallback = "gemini.templates"
        self.choice.setPlaceholderText(tr("gemini.templates"))
        self.choice.setAccessibleName(tr("gemini.templates"))
        self.choice.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        row.addWidget(self.choice, 1)
        self.save_as = PushButton(tr("gemini.save_as"))
        self.update_prompt = PushButton(tr("profile.update"))
        self.rename = PushButton(tr("profile.rename"))
        self.delete = PushButton(tr("profile.delete"))
        for button, action in ((self.save_as, self._save_as), (self.update_prompt, self._update),
                               (self.rename, self._rename), (self.delete, self._delete)):
            button.clicked.connect(action)
            row.addWidget(button)
        self.viewLayout.addLayout(row)
        self._select("")
        self.choice.currentIndexChanged.connect(self._load)

    def _select(self, name):
        with QSignalBlocker(self.choice):
            self.choice.clear()
            for key in STANDARD_PROMPTS:
                label = tr(f"gemini.standard.{key}")
                self.choice.addItem(tr("gemini.standard", name=label), userData=("standard", key))
            for key in self.prompts or ():
                self.choice.addItem(tr("gemini.personal", name=key), userData=key)
            self.choice.setCurrentIndex(self.choice.findData(name))

    def _saved_prompt(self):
        selection = self.choice.currentData()
        if isinstance(selection, tuple):
            return STANDARD_PROMPTS[selection[1]]
        return (self.prompts or {}).get(selection)

    def _load(self):
        saved = self._saved_prompt()
        if saved is not None:
            self.prompt.setPlainText(saved)
        self._refresh()

    def _refresh(self):
        prompt = self.prompt.toPlainText()
        body = self.timed if self.timestamps.isChecked() else self.plain
        # Qt normalises non-breaking spaces and Unicode separators when reading the preview back.
        self.package = f"## {tr('gemini.prompt')}\n{prompt}\n\n## {tr('gemini.transcript')}\n{body}\n"
        self.preview.setPlainText(self.package)
        valid = bool(prompt.strip())
        self.save.setEnabled(valid)
        self.copy.setEnabled(valid)
        self.status.setText("" if valid else tr("gemini.required"))
        saved = self._saved_prompt()
        modified = saved is not None and saved != prompt
        personal = isinstance(self.choice.currentData(), str)
        self.save_as.setEnabled(valid and self.prompts is not None)
        self.revert.setEnabled(modified)
        self.update_prompt.setEnabled(personal and valid and modified)
        self.rename.setEnabled(personal)
        self.delete.setEnabled(personal)

    def _persist(self, prompts, selected):
        try:
            save_prompts(self.settings_file, prompts)
        except (OSError, ValueError):
            self.status.setText(tr("gemini.write_error"))
            return
        self.prompts = prompts
        self._select(selected)
        self._refresh()
        self.status.setText(tr("gemini.saved"))

    def _ask_name(self, previous=""):
        dialog = ProfileNameDialog(self, self.prompts, previous, label="gemini.name")
        try:
            return dialog.name.text().strip() if dialog.exec() and dialog.yesButton.isEnabled() else ""
        finally:
            dialog.deleteLater()

    def _confirm(self, key, name):
        dialog = ProfileConfirmationDialog(self, tr(key), name)
        try:
            return bool(dialog.exec())
        finally:
            dialog.deleteLater()

    def _save_as(self):
        name = self._ask_name()
        if name:
            self._persist({**self.prompts, name: self.prompt.toPlainText()}, name)

    def _update(self):
        name = self.choice.currentData()
        if self._confirm("gemini.update", name):
            self._persist({**self.prompts, name: self.prompt.toPlainText()}, name)

    def _rename(self):
        old = self.choice.currentData()
        name = self._ask_name(old)
        if name:
            prompts = self.prompts.copy()
            prompts[name] = prompts.pop(old)
            self._persist(prompts, name)

    def _delete(self):
        name = self.choice.currentData()
        if self._confirm("gemini.delete", name):
            self._persist({key: value for key, value in self.prompts.items() if key != name}, "")

    def _copy(self):
        QApplication.clipboard().setText(self.package)
        self.status.setText(tr("gemini.copied"))

    def _save_file(self):
        self.status.clear()
        path, _ = QFileDialog.getSaveFileName(self, tr("gemini.save"), self.suggested_path,
                                               tr("gemini.filter"), options=QFileDialog.Option.DontConfirmOverwrite)
        if not path:
            return
        try:
            target = plan_text_file(path)
            if target.expected.identity is not None and not self.may_replace([target.path]):
                return
            write_text_file(target, self.package)
        except InvalidExportName as error:
            self.status.setText(tr(f"names.{error}"))
            return
        except (OSError, ValueError):
            self.status.setText(tr("gemini.failed"))
            return
        self.accept()
