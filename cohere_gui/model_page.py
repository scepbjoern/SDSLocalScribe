# coding:utf-8
"""Choose the Cohere model, device and precision, and load or unload it."""

import os

import torch
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout
from qfluentwidgets import BodyLabel, ComboBox, PrimaryPushButton, PushButton

from cohere_asr.model_ids import COHERE_MODEL_NAMES, is_cohere_folder
from cohere_asr.transcriber import TORCH_DTYPES, LoadOptions

from .i18n import tr
from .settings import LanguageProfile
from .widgets import FolderPicker, Page, option_row, select_by_data

LOCAL_FOLDER_CHOICE = "local"
MODEL_CHOICE_LABELS = {
    COHERE_MODEL_NAMES[0]: "model.choice.full",
    COHERE_MODEL_NAMES[1]: "model.choice.nano",
    LOCAL_FOLDER_CHOICE: "model.choice.local",
}


class ModelPage(Page):
    load_requested = Signal()
    unload_requested = Signal()

    def __init__(self, parent=None):
        super().__init__("modelPage", tr("model.title"), parent)
        self._build_model_card()
        self._build_runtime_card()
        self._build_actions()
        self.show_status(tr("model.status.none"))

    # --- building ---------------------------------------------------------------------------------

    def _build_model_card(self) -> None:
        rows = self.add_card()
        self.model_choice = ComboBox()
        for choice, label_key in MODEL_CHOICE_LABELS.items():
            self.model_choice.addItem(tr(label_key), userData=choice)
        self.model_choice.setMinimumWidth(340)
        self.model_choice.currentIndexChanged.connect(self._show_local_folder_row)
        rows.addWidget(option_row(tr("model.choice"), self.model_choice, tr("model.local_hint")))

        self.local_folder = FolderPicker(tr("model.local_path.placeholder"))
        self.local_folder_row = option_row(tr("model.local_path"), self.local_folder)
        rows.addWidget(self.local_folder_row)
        self._show_local_folder_row()

    def _build_runtime_card(self) -> None:
        rows = self.add_card()
        self.device = ComboBox()
        self.device.addItem(tr("model.device.cuda"), userData="cuda")
        self.device.addItem(tr("model.device.cpu"), userData="cpu")
        self.cuda_available = torch.cuda.is_available()
        gpu_hint = None if self.cuda_available else tr("model.device.no_gpu")
        rows.addWidget(option_row(tr("model.device"), self.device, gpu_hint))

        self.precision = ComboBox()
        for name in TORCH_DTYPES:
            self.precision.addItem(name, userData=name)
        rows.addWidget(option_row(tr("model.precision"), self.precision, tr("model.precision.hint")))

    def _build_actions(self) -> None:
        actions = QHBoxLayout()
        self.load_button = PrimaryPushButton(tr("model.load"))
        self.unload_button = PushButton(tr("model.unload"))
        self.load_button.clicked.connect(self.load_requested)
        self.unload_button.clicked.connect(self.unload_requested)
        self.status = BodyLabel()
        actions.addWidget(self.load_button)
        actions.addWidget(self.unload_button)
        actions.addSpacing(12)
        actions.addWidget(self.status, stretch=1)
        self.column.addLayout(actions)

    # --- behaviour --------------------------------------------------------------------------------

    def load_options(self, cache_dir: str) -> LoadOptions:
        return LoadOptions(
            model=self.selected_model(),
            device=self.device.currentData(),
            precision=self.precision.currentData(),
            cache_dir=cache_dir or None,
        )

    def selected_model(self) -> str:
        choice = self.model_choice.currentData()
        if choice != LOCAL_FOLDER_CHOICE:
            return choice
        folder = self.local_folder.folder()
        # Settings and load options share one string for paths and cache IDs.
        return os.path.abspath(folder) if folder in COHERE_MODEL_NAMES else folder

    def selection_problem(self) -> str:
        """Why the current choice cannot be loaded, or "" when it can."""
        if self.model_choice.currentData() == LOCAL_FOLDER_CHOICE and not is_cohere_folder(self.local_folder.folder()):
            return tr("model.unavailable")
        return ""

    def show_status(self, text: str) -> None:
        self.status.setText(text)

    def lock_controls(self) -> None:
        """While a model loads or is in use, its choice cannot change."""
        for control in self._model_controls():
            control.setEnabled(False)

    def unlock_controls(self) -> None:
        for control in self._model_controls():
            control.setEnabled(True)

    def _model_controls(self):
        return (self.load_button, self.unload_button, self.model_choice, self.local_folder, self.device, self.precision)

    def _show_local_folder_row(self) -> None:
        self.local_folder_row.setVisible(self.model_choice.currentData() == LOCAL_FOLDER_CHOICE)

    # --- settings ---------------------------------------------------------------------------------

    def apply_settings(self, settings: LanguageProfile) -> None:
        if settings.model in COHERE_MODEL_NAMES:
            select_by_data(self.model_choice, settings.model)
        else:
            select_by_data(self.model_choice, LOCAL_FOLDER_CHOICE)
            self.local_folder.set_folder(settings.model)
        select_by_data(self.device, settings.device)
        select_by_data(self.precision, settings.precision)

    def store_settings(self, settings: LanguageProfile) -> None:
        settings.model = self.selected_model()
        settings.device = self.device.currentData()
        settings.precision = self.precision.currentData()
