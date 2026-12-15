# coding:utf-8
"""Layout pieces shared by the pages."""

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, CaptionLabel, CardWidget, LineEdit, PushButton, ScrollArea, TitleLabel

from .i18n import tr


class Page(ScrollArea):
    """A scrollable page with a title and a column of cards."""

    def __init__(self, object_name: str, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        body = QWidget()
        body.setStyleSheet("background: transparent;")
        self.column = QVBoxLayout(body)
        self.column.setContentsMargins(36, 24, 36, 24)
        self.column.setSpacing(14)
        self.column.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.column.addWidget(TitleLabel(title))
        self.setWidget(body)

    def add_card(self) -> QVBoxLayout:
        card = CardWidget()
        rows = QVBoxLayout(card)
        rows.setContentsMargins(20, 14, 20, 14)
        rows.setSpacing(10)
        self.column.addWidget(card)
        return rows


def option_row(label: str, control: QWidget, hint: Optional[str] = None) -> QWidget:
    """A label (with an optional hint under it) on the left, its control on the right."""
    row = QWidget()
    line = QHBoxLayout(row)
    line.setContentsMargins(0, 0, 0, 0)

    texts = QVBoxLayout()
    texts.setSpacing(2)
    texts.addWidget(BodyLabel(label))
    if hint:
        caption = CaptionLabel(hint)
        caption.setWordWrap(True)
        caption.setTextColor("#666666", "#a0a0a0")
        texts.addWidget(caption)

    line.addLayout(texts, stretch=1)
    line.addWidget(control, stretch=0, alignment=Qt.AlignmentFlag.AlignVCenter)
    return row


class FolderPicker(QWidget):
    """A folder path field with a Browse button."""

    def __init__(self, placeholder: str, parent=None):
        super().__init__(parent)
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        self.path = LineEdit()
        self.path.setPlaceholderText(placeholder)
        self.path.setMinimumWidth(340)
        self.path.setClearButtonEnabled(True)
        self.browse = PushButton(tr("common.browse"))
        self.browse.clicked.connect(self._browse)
        line.addWidget(self.path)
        line.addWidget(self.browse)

    def folder(self) -> str:
        return self.path.text().strip()

    def set_folder(self, folder: str) -> None:
        self.path.setText(folder)

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, tr("common.choose_folder"), self.folder())
        if chosen:
            self.set_folder(chosen)


def select_by_data(combo, value) -> None:
    """Select the combo-box item whose user data equals `value`, if there is one."""
    for index in range(combo.count()):
        if combo.itemData(index) == value:
            combo.setCurrentIndex(index)
            return
