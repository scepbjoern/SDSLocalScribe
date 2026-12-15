# coding:utf-8
"""User settings, saved per user in the system's app-config folder.

Nothing is saved inside the program folder, so the repo stays free of
personal paths and anyone can run it from anywhere.
"""

import json
import os
from dataclasses import asdict, dataclass, field, fields
from typing import List

from PySide6.QtCore import QStandardPaths

from cohere_asr.request import TranscriptionRequest
from cohere_asr.transcriber import DEFAULT_PRECISION
from cohere_asr.voice_detection import VoiceDetection

APP_FOLDER_NAME = "CohereTranscribeGUI"
SETTINGS_FILE_NAME = "settings.json"


@dataclass
class AppSettings:
    ui_language: str = "auto"  # "auto" or one of i18n.UI_LANGUAGES
    theme: str = "auto"  # "auto", "light" or "dark"
    cache_dir: str = ""  # empty: the default Hugging Face cache

    model: str = ""  # a local folder or a built-in model ID for cache lookup
    device: str = "cuda"
    precision: str = DEFAULT_PRECISION

    language: str = ""  # empty: detect automatically
    transcript_mode: str = TranscriptionRequest().transcript_mode
    use_voice_detection: bool = TranscriptionRequest().voice_detection is not None
    voice_threshold: float = VoiceDetection().threshold
    chinese_script: str = TranscriptionRequest().chinese_script.value
    line_style: str = TranscriptionRequest().line_style.value

    export_formats: List[str] = field(default_factory=lambda: ["srt"])
    output_dir: str = ""  # empty: next to each source file
    encoding: str = "utf-8"
    word_timing: bool = False


def settings_path() -> str:
    config_root = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericConfigLocation)
    return os.path.join(config_root, APP_FOLDER_NAME, SETTINGS_FILE_NAME)


def load_settings(path: str) -> AppSettings:
    """Saved settings over the defaults; unknown or missing keys are ignored."""
    try:
        with open(path, encoding="utf-8") as settings_file:
            saved = json.load(settings_file)
    except (OSError, ValueError):
        return AppSettings()
    if not isinstance(saved, dict):
        return AppSettings()
    for key in ("model", "cache_dir"):
        if not isinstance(saved.get(key, ""), str):
            del saved[key]
    known = {item.name for item in fields(AppSettings)}
    return AppSettings(**{key: value for key, value in saved.items() if key in known})


def save_settings(settings: AppSettings, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as settings_file:
        json.dump(asdict(settings), settings_file, ensure_ascii=False, indent=2)
