# coding:utf-8
"""Interface language, theme and local model cache."""

from qfluentwidgets import CaptionLabel, ComboBox, Theme, setTheme

from .i18n import tr
from .settings import AppSettings
from .widgets import FolderPicker, Page, option_row, select_by_data

UI_LANGUAGE_CHOICES = (("auto", None), ("zh_TW", "繁體中文"), ("zh_CN", "简体中文"), ("en", "English"))
THEMES = {"auto": Theme.AUTO, "light": Theme.LIGHT, "dark": Theme.DARK}


class SettingsPage(Page):
    def __init__(self, settings_file: str, parent=None):
        super().__init__("settingsPage", tr("settings.title"), parent)
        self._build_appearance_card()
        self._build_cache_card()
        for note in (tr("settings.settings_file", path=settings_file), tr("app.unofficial")):
            caption = CaptionLabel(note)
            caption.setWordWrap(True)
            self.column.addWidget(caption)

    def _build_appearance_card(self) -> None:
        rows = self.add_card()
        self.ui_language = ComboBox()
        for value, native_name in UI_LANGUAGE_CHOICES:
            self.ui_language.addItem(native_name or tr("settings.ui_language.auto"), userData=value)
        rows.addWidget(option_row(tr("settings.ui_language"), self.ui_language, tr("settings.ui_language.restart")))

        self.theme = ComboBox()
        for value in THEMES:
            self.theme.addItem(tr(f"settings.theme.{value}"), userData=value)
        self.theme.currentIndexChanged.connect(lambda: setTheme(THEMES[self.theme.currentData()]))
        rows.addWidget(option_row(tr("settings.theme"), self.theme))

    def _build_cache_card(self) -> None:
        rows = self.add_card()
        self.cache_dir = FolderPicker(tr("settings.cache_dir.placeholder"))
        rows.addWidget(option_row(tr("settings.cache_dir"), self.cache_dir))

    def cache_folder(self) -> str:
        return self.cache_dir.folder()

    def apply_settings(self, settings: AppSettings) -> None:
        select_by_data(self.ui_language, settings.ui_language)
        select_by_data(self.theme, settings.theme)
        setTheme(THEMES.get(settings.theme, Theme.AUTO))
        self.cache_dir.set_folder(settings.cache_dir)

    def store_settings(self, settings: AppSettings) -> None:
        settings.ui_language = self.ui_language.currentData()
        settings.theme = self.theme.currentData()
        settings.cache_dir = self.cache_folder()
