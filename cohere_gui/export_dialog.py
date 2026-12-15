"""Global export naming, previewed against the current results."""

import os
from dataclasses import replace
from datetime import date

from PySide6.QtWidgets import QGridLayout, QHBoxLayout
from qfluentwidgets import BodyLabel, CaptionLabel, LineEdit, MessageBoxBase, PlainTextEdit, PushButton

from cohere_asr.export_names import FIELDS, InvalidExportName
from cohere_asr.subtitle_writers import plan_subtitles
from cohere_asr.transcript import Transcript

from .i18n import tr


class ExportNameDialog(MessageBoxBase):
    def __init__(self, parent, results, selected_key, options):
        super().__init__(parent)
        self.options = replace(options, formats=options.formats or ["srt"])
        self.results = results or [Transcript("example.wav", "en", 0, [], start_date=date.today().isoformat())]
        self.selected = next((item for item in results if item.key == selected_key), self.results[0])
        self.viewLayout.addWidget(BodyLabel(tr("names.label")))
        row = QHBoxLayout()
        self.pattern = LineEdit()
        self.pattern.setAccessibleName(tr("names.label"))
        self.pattern.setPlaceholderText(tr("names.default"))
        self.pattern.setMinimumWidth(400)
        row.addWidget(self.pattern)
        self.reset = PushButton(tr("names.reset"))
        self.reset.clicked.connect(self._reset)
        row.addWidget(self.reset)
        self.viewLayout.addLayout(row)

        grid = QGridLayout()
        for index, field in enumerate(FIELDS):
            token = "{" + field + "}"
            description = tr(f"names.{field}")
            button = PushButton(token)
            button.setAccessibleName(token + " " + description)
            button.clicked.connect(lambda checked=False, text=token: self._insert(text))
            grid.addWidget(button, index, 0)
            grid.addWidget(BodyLabel(description), index, 1)
        grid.setColumnStretch(1, 1)
        self.viewLayout.addLayout(grid)
        self.viewLayout.addWidget(CaptionLabel(tr("names.hint")))
        title = tr("names.preview") if results else tr("names.example")
        self.viewLayout.addWidget(BodyLabel(title))
        self.preview = PlainTextEdit()
        self.preview.setAccessibleName(title)
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(110)
        self.viewLayout.addWidget(self.preview)

        self.pattern.textChanged.connect(self._update_preview)
        self._reset()
        if options.name_template is not None:
            self.pattern.setText(options.name_template)
            self._update_preview(options.name_template)
        self.pattern.setFocus()

    def _reset(self):
        self.pattern.clear()
        self._update_preview(None)

    def _insert(self, token):
        self.pattern.insert(token)
        self.pattern.setFocus()

    def _update_preview(self, template):
        self.template = template
        try:
            options = replace(self.options, name_template=template)
            plan = plan_subtitles([self.selected], options, self.results, preview=True)
        except InvalidExportName as error:
            self.preview.setPlainText(tr(f"names.{error}"))
            self.yesButton.setEnabled(template is None)
            return
        except OSError:
            self.preview.setPlainText(tr("names.inaccessible"))
            self.yesButton.setEnabled(template is None)
            return
        self.preview.setPlainText("\n".join(os.path.basename(item.path) for item in plan))
        self.yesButton.setEnabled(True)
