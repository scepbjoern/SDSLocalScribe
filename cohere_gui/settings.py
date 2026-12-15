# coding:utf-8
"""SDSLocalScribe settings, separate from the upstream application's files."""

import json
import os
import unicodedata
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QIODevice, QSaveFile, QStandardPaths

from cohere_asr.chinese_script import ChineseScript
from cohere_asr.languages import LANGUAGE_NAMES
from cohere_asr.request import TRANSCRIPT_MODES, TranscriptionRequest
from cohere_asr.transcriber import DEFAULT_PRECISION, TORCH_DTYPES
from cohere_asr.voice_detection import VoiceDetection
from cohere_asr.word_grouping import LineStyle

APP_FOLDER_NAME = "SDSLocalScribe"
SETTINGS_FILE_NAME = "settings.json"


@dataclass
class LanguageProfile:
    model: str = ""  # a local folder or a built-in model ID for cache lookup
    device: str = "cuda"
    precision: str = DEFAULT_PRECISION

    language: str = ""  # empty: detect automatically
    transcript_mode: str = TranscriptionRequest().transcript_mode
    use_voice_detection: bool = TranscriptionRequest().voice_detection is not None
    voice_threshold: float = VoiceDetection().threshold
    chinese_script: str = TranscriptionRequest().chinese_script.value
    line_style: str = TranscriptionRequest().line_style.value


@dataclass
class AppSettings(LanguageProfile):
    ui_language: str = "auto"  # "auto" or one of i18n.UI_LANGUAGES
    theme: str = "auto"  # "auto", "light" or "dark"
    cache_dir: str = ""  # empty: the default Hugging Face cache

    export_formats: List[str] = field(default_factory=lambda: ["srt"])
    output_dir: str = ""  # empty: next to each source file
    encoding: str = "utf-8"
    word_timing: bool = False
    profiles: Dict[str, LanguageProfile] = field(default_factory=dict)
    active_profile: str = ""


def settings_path() -> str:
    folder = os.environ.get("SDSLOCALSCRIBE_CONFIG_DIR")
    if not folder:
        root = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericConfigLocation)
        folder = os.path.join(root, APP_FOLDER_NAME)
    if not Path(folder).is_absolute():
        raise ValueError("The settings folder must be an absolute path")
    return os.path.join(folder, SETTINGS_FILE_NAME)


def profile_key(name: str) -> str:
    """Compare names without changing their spelling in the UI or on disk."""
    name = name.strip()
    if any(unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") for c in name):
        return ""
    # Ignore invisible formatting for comparison only. Keep the original joiners
    # in displayed and stored text, including emoji sequences and complex scripts.
    visible = "".join(c for c in name if unicodedata.category(c) != "Cf"
                      and c not in "\u034f\u115f\u1160\u2800\u3164\uffa0"
                      and not "\ufe00" <= c <= "\ufe0f" and not "\U000e0100" <= c <= "\U000e01ef")
    if not any(unicodedata.category(c)[0] in "LNPS" for c in visible):
        return ""
    return unicodedata.normalize("NFC", visible.strip().casefold())


def _valid_profile_value(key: str, value) -> bool:
    if key == "use_voice_detection":
        return isinstance(value, bool)
    if key == "voice_threshold":
        return isinstance(value, (float, int)) and 0.1 <= value <= 0.9 and round(value, 2) == value
    if not isinstance(value, str):
        return False
    if key == "model":
        return value == value.strip() and not any(unicodedata.category(c) in ("Cc", "Cs") for c in value)
    return value in {
        "device": ("cuda", "cpu"),
        "precision": TORCH_DTYPES,
        "language": ("", *LANGUAGE_NAMES),
        "transcript_mode": TRANSCRIPT_MODES,
        "chinese_script": [script.value for script in ChineseScript],
        "line_style": [style.value for style in LineStyle],
    }[key]


def _load_profiles(saved) -> Dict[str, LanguageProfile]:
    """Skip damaged entries individually. Never mix a partial profile with current options."""
    profiles = {}
    if not isinstance(saved, dict):
        return profiles
    seen = set()
    for name, data in saved.items():
        name = name.strip()
        key = profile_key(name)
        if not key or key in seen or not isinstance(data, dict):
            continue
        values = {item.name: data.get(item.name) for item in fields(LanguageProfile)}
        if all(_valid_profile_value(k, v) for k, v in values.items()):
            profiles[name] = LanguageProfile(**values)
            seen.add(key)
    return profiles


def load_settings(path: str) -> AppSettings:
    """Saved settings over the defaults; unknown or missing keys are ignored."""
    try:
        with open(path, encoding="utf-8") as settings_file:
            saved = json.load(settings_file)
    except (OSError, ValueError):
        return AppSettings()
    if not isinstance(saved, dict):
        return AppSettings()
    saved["profiles"] = _load_profiles(saved.get("profiles"))
    active = saved.get("active_profile")
    if not isinstance(active, str) or active not in saved["profiles"]:
        saved.pop("active_profile", None)
    if not isinstance(saved.get("cache_dir"), str):
        saved.pop("cache_dir", None)
    for item in fields(LanguageProfile):
        if item.name in saved and not _valid_profile_value(item.name, saved[item.name]):
            del saved[item.name]
    known = {item.name for item in fields(AppSettings)}
    return AppSettings(**{key: value for key, value in saved.items() if key in known})


def save_settings(settings: AppSettings, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as settings_file:
        json.dump(asdict(settings), settings_file, ensure_ascii=False, indent=2)


def load_name_template(settings_file: str) -> Optional[str]:
    """Older versions rewrite settings.json, discarding unknown fields."""
    try:
        data = json.loads(Path(settings_file).with_name("export-names.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(data, dict) and isinstance(data.get("template"), str):
        return data["template"]
    return None


def save_name_template(settings_file: str, template: Optional[str]) -> None:
    _save_json(Path(settings_file).with_name("export-names.json"), {"template": template})


def load_prompts(settings_file: str) -> Dict[str, str]:
    """Keep damaged stores intact instead of silently replacing them on the next save."""
    try:
        data = json.loads(Path(settings_file).with_name("prompt-templates.json").read_text("utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("Invalid prompt templates")
    keys = set()
    for name, prompt in data.items():
        key = profile_key(name)
        if not key or key in keys or name != name.strip() or not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Invalid prompt template")
        prompt.encode("utf-8")
        keys.add(key)
    return data


def save_prompts(settings_file: str, prompts: Dict[str, str]) -> None:
    _save_json(Path(settings_file).with_name("prompt-templates.json"), prompts)


def _save_json(path: Path, values: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(values, ensure_ascii=False).encode("utf-8")
    target = QSaveFile(str(path))
    if not target.open(QIODevice.OpenModeFlag.WriteOnly) or target.write(data) != len(data) or not target.commit():
        raise OSError(target.errorString())
