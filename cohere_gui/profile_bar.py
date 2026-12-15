# coding:utf-8
"""Named snapshots of the Model and Transcribe controls."""

import os
from html import escape

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, CaptionLabel, ComboBox, LineEdit, MessageBoxBase, PlainTextEdit, PushButton

from .i18n import tr
from .settings import AppSettings, LanguageProfile, profile_key


class ProfileChoice(ComboBox):
    """Keep the full name in the menu and fit the button to the available space."""

    fallback = "profile.manual"

    def setText(self, text):
        label = self.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, max(0, self.width() - 44))
        QPushButton.setText(self, label.replace("&", "&&"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        index = self.currentIndex()
        self.setText(self.itemText(index) if index >= 0 else tr(self.fallback))


class ProfileNameDialog(MessageBoxBase):
    def __init__(self, parent, names, previous="", *, label="profile.name"):
        super().__init__(parent)
        self.reserved = {profile_key(name) for name in names if name != previous}
        self.viewLayout.addWidget(BodyLabel(tr(label)))
        self.name = LineEdit()
        self.name.setMinimumWidth(360)
        self.name.setText(previous)
        self.viewLayout.addWidget(self.name)
        self.warning = CaptionLabel()
        self.viewLayout.addWidget(self.warning)
        self.name.textChanged.connect(self._validate)
        self._validate()
        self.name.selectAll()
        self.name.setFocus()

    def _validate(self):
        key = profile_key(self.name.text())
        self.warning.setText(tr("profile.duplicate") if key in self.reserved else "")
        self.yesButton.setEnabled(bool(key) and key not in self.reserved)


class ProfileConfirmationDialog(MessageBoxBase):
    """Keep both actions in view even for a very long, unbroken name."""

    def __init__(self, parent, question: str, name: str):
        super().__init__(parent)
        prompt = BodyLabel(question)
        prompt.setWordWrap(True)
        prompt.setFixedWidth(420)
        self.viewLayout.addWidget(prompt)
        self.name = PlainTextEdit()
        self.name.setReadOnly(True)
        self.name.setFixedSize(420, 100)
        self.name.setPlainText(name)
        self.viewLayout.addWidget(self.name)
        self.cancelButton.setFocus()


class ProfileBar(QWidget):
    def __init__(self, model, transcribe, settings: AppSettings):
        super().__init__()
        self.model = model
        self.transcribe = transcribe
        self.settings = settings
        self.profiles = settings.profiles

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        layout.addLayout(row)
        row.addWidget(BodyLabel(tr("profile.label")))
        self.choice = ProfileChoice()
        self.choice.setPlaceholderText(tr("profile.manual"))
        self.choice.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.choice.setMinimumWidth(145)
        row.addWidget(self.choice, 1)
        self.save_button = PushButton(tr("profile.save_as"))
        self.update_button = PushButton(tr("profile.update"))
        self.revert_button = PushButton(tr("profile.reset"))
        self.rename_button = PushButton(tr("profile.rename"))
        self.delete_button = PushButton(tr("profile.delete"))
        for button, action in ((self.save_button, self._save_as), (self.update_button, self._update_profile),
                               (self.revert_button, self._load), (self.rename_button, self._rename),
                               (self.delete_button, self._delete)):
            button.clicked.connect(action)
            row.addWidget(button)
        self.status = CaptionLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)

        self.choice.currentIndexChanged.connect(self._load)
        for combo in (model.model_choice, model.device, model.precision, transcribe.language,
                      transcribe.mode, transcribe.line_style, transcribe.chinese_script):
            combo.currentIndexChanged.connect(self._refresh)
        model.local_folder.path.textChanged.connect(self._refresh)
        transcribe.use_voice_detection.checkedChanged.connect(self._refresh)
        transcribe.voice_threshold.valueChanged.connect(self._refresh)
        self._select(settings.active_profile)

    def _snapshot(self) -> LanguageProfile:
        profile = LanguageProfile()
        self.model.store_settings(profile)
        self.transcribe.store_settings(profile)
        return profile

    def _select(self, name: str) -> None:
        # Restore the association only. On startup and rename, edits must survive.
        self.settings.active_profile = name
        with QSignalBlocker(self.choice):
            self.choice.clear()
            for item in self.profiles:
                self.choice.addItem(item, userData=item)
            self.choice.setCurrentIndex(self.choice.findData(name))
        self._refresh()

    def _refresh(self) -> None:
        current = self._snapshot()
        name = self.settings.active_profile
        modified = bool(name) and current != self.profiles[name]
        self.choice.setEnabled(bool(self.profiles))
        self.choice.setToolTip(f"<span>{escape(name)}</span>" if name else "")
        self.rename_button.setEnabled(bool(name))
        self.delete_button.setEnabled(bool(name))
        self.update_button.setEnabled(modified)
        self.revert_button.setEnabled(modified)
        model = os.path.basename(os.path.normpath(current.model)) if current.model else tr("profile.choose_model")
        model = self.status.fontMetrics().elidedText(model, Qt.TextElideMode.ElideMiddle, 320)
        use_cuda = current.device == "cuda" and self.model.cuda_available
        parts = [model, "CUDA" if use_cuda else "CPU", current.precision if use_cuda else "float32"]
        if modified:
            parts.insert(0, tr("profile.modified"))
        self.status.setText("  ·  ".join(parts))
        self.status.setToolTip(f"<span>{escape(current.model)}</span>" if current.model else "")

    def _load(self) -> None:
        if not self.isEnabled():
            self._select(self.settings.active_profile)
            return
        name = self.choice.currentData()
        profile = self.profiles[name]
        self.settings.active_profile = name
        self.model.apply_settings(profile)
        self.transcribe.apply_settings(profile)
        self._refresh()

    def _ask_name(self, previous="") -> str:
        dialog = ProfileNameDialog(self.window(), self.profiles, previous)
        name = dialog.name.text().strip() if dialog.exec() and dialog.yesButton.isEnabled() else ""
        dialog.deleteLater()
        return name

    def _save_as(self) -> None:
        name = self._ask_name()
        if name:
            self.profiles[name] = self._snapshot()
            self._select(name)

    def _rename(self) -> None:
        previous = self.settings.active_profile
        name = self._ask_name(previous)
        if name:
            self.profiles[name] = self.profiles.pop(previous)
            self._select(name)

    def _confirm(self, question: str) -> bool:
        dialog = ProfileConfirmationDialog(self.window(), question, self.settings.active_profile)
        confirmed = bool(dialog.exec())
        dialog.deleteLater()
        return confirmed

    def _update_profile(self) -> None:
        if self._confirm(tr("profile.confirm_update")):
            self.profiles[self.settings.active_profile] = self._snapshot()
            self._refresh()

    def _delete(self) -> None:
        if self._confirm(tr("profile.confirm_delete")):
            del self.profiles[self.settings.active_profile]
            self._select("")
