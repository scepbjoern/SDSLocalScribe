# coding:utf-8
"""GUI logic that needs no window: translations, settings and time editing."""

import json
import os
import re
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest import mock

from cohere_asr.progress import Stage
from cohere_gui.i18n import STRINGS, UI_LANGUAGES, set_language
from cohere_gui.progress_estimate import (STAGE_SHARES_WITH_VOICE_DETECTION, STAGE_SHARES_WITHOUT_VOICE_DETECTION,
                                          BatchProgress)
from cohere_gui.settings import AppSettings, LanguageProfile, load_settings, save_settings, settings_path
from cohere_gui.time_text import format_duration, format_time, parse_time

GUI_SOURCE = Path(__file__).resolve().parent.parent / "cohere_gui"
LITERAL_KEY = re.compile(r"""tr\(\s*["']([a-z_.0-9]+)["']""")


class TranslationTest(unittest.TestCase):
    def test_every_string_has_every_language(self):
        for key, texts in STRINGS.items():
            self.assertEqual(set(texts), set(UI_LANGUAGES), key)
            self.assertTrue(all(text.strip() for text in texts.values()), key)

    def test_every_key_the_code_asks_for_exists(self):
        used = {key for path in GUI_SOURCE.glob("*.py") for key in LITERAL_KEY.findall(path.read_text("utf-8"))}
        self.assertTrue(used)
        self.assertEqual(used - set(STRINGS), set())

    def test_every_stage_has_a_label(self):
        from cohere_gui.transcribe_page import STAGE_LABELS
        self.assertEqual(set(STAGE_LABELS), set(Stage))

    def test_placeholders_match_between_languages(self):
        for key, texts in STRINGS.items():
            fields = {language: sorted(re.findall(r"{(\w+)", text)) for language, text in texts.items()}
            self.assertEqual(fields["en"], fields["zh_TW"], key)
            self.assertEqual(fields["en"], fields["zh_CN"], key)

    def test_simplified_chinese_is_not_a_copy_of_traditional(self):
        self.assertNotEqual(STRINGS["nav.settings"]["zh_CN"], STRINGS["nav.settings"]["zh_TW"])
        self.assertEqual(STRINGS["settings.ui_language"]["zh_CN"], "界面语言")

    def test_system_locale_picks_the_matching_chinese(self):
        from cohere_gui.i18n import _language_for_locale
        self.assertEqual(_language_for_locale("zh_CN"), "zh_CN")
        self.assertEqual(_language_for_locale("zh_SG"), "zh_CN")
        self.assertEqual(_language_for_locale("zh_TW"), "zh_TW")
        self.assertEqual(_language_for_locale("zh_HK"), "zh_TW")
        self.assertEqual(_language_for_locale("ja_JP"), "en")

    def test_every_interface_language_can_be_chosen_in_settings(self):
        from cohere_gui.settings_page import UI_LANGUAGE_CHOICES
        self.assertEqual({value for value, _ in UI_LANGUAGE_CHOICES} - {"auto"}, set(UI_LANGUAGES))


class SettingsTest(unittest.TestCase):
    @mock.patch.dict(os.environ, SDSLOCALSCRIBE_CONFIG_DIR="")
    def test_default_settings_are_independent_of_upstream(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("cohere_gui.settings.QStandardPaths") as paths:
            paths.writableLocation.return_value = folder
            original = Path(folder, "CohereTranscribeGUI", "settings.json")
            save_settings(AppSettings(theme="dark"), str(original))
            self.assertEqual(Path(settings_path()), Path(folder, "SDSLocalScribe", "settings.json"))
            self.assertEqual(load_settings(settings_path()), AppSettings())
            saved = AppSettings(profiles={"Test": LanguageProfile()})
            save_settings(saved, settings_path())
            self.assertEqual(load_settings(str(original)), AppSettings(theme="dark"))
            original.write_text("{}", encoding="utf-8")
            self.assertEqual(load_settings(settings_path()), saved)

    def test_custom_settings_folder_must_be_absolute(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ):
            target = Path(folder, "Local settings")
            os.environ["SDSLOCALSCRIBE_CONFIG_DIR"] = str(target)
            self.assertEqual(Path(settings_path()), target / "settings.json")
            os.environ["SDSLOCALSCRIBE_CONFIG_DIR"] = "relative"
            with self.assertRaises(ValueError):
                settings_path()

    def test_legacy_settings_and_invalid_profile_containers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "settings.json")
            for extra in ({}, {"profiles": [], "active_profile": ["missing"]},
                          {"profiles": None, "active_profile": "missing"}):
                path.write_text(json.dumps(dict(language="de", theme="dark", **extra)), encoding="utf-8")
                self.assertEqual(load_settings(str(path)), AppSettings(language="de", theme="dark"))

    def test_damaged_or_duplicate_profiles_do_not_change_valid_entries_or_current_values(self):
        profile = LanguageProfile(model="missing", language="de")
        values = asdict(profile)
        entries = {"  ": values, "\u200b": values, "Zürich": dict(values, theme="dark"),
                   "ZU\u0308RICH": dict(values, language="fr"), "Zürich\u200b": dict(values, language="en"),
                   "partial": {"language": "en"}, "invalid": 1, "nested": [values]}
        for key, bad in (("model", 123), ("language", {}), ("device", "n/a"), ("precision", []),
                         ("transcript_mode", None), ("use_voice_detection", "yes"), ("voice_threshold", 10),
                         ("chinese_script", 3), ("line_style", "invalid")):
            entries[key] = dict(values, **{key: bad})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "settings.json")
            path.write_text(json.dumps(dict(language="fr", profiles=entries, active_profile="partial")),
                            encoding="utf-8")
            self.assertEqual(load_settings(str(path)), AppSettings(language="fr", profiles={"Zürich": profile}))

    def test_joiners_in_visible_names_survive_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.json")
            name = "👩\u200d💻 · می\u200cروم"
            settings = AppSettings(profiles={name: LanguageProfile()}, active_profile=name)
            save_settings(settings, path)
            self.assertEqual(load_settings(path), settings)

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "nested", "settings.json")
            saved = AppSettings(ui_language="zh_TW", export_formats=["srt", "ass"], voice_threshold=0.35)
            save_settings(saved, path)
            self.assertEqual(load_settings(path), saved)

    def test_missing_or_broken_file_gives_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.json")
            self.assertEqual(load_settings(path), AppSettings())
            Path(path).write_text("{ not json", encoding="utf-8")
            self.assertEqual(load_settings(path), AppSettings())

    def test_unknown_keys_are_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.json")
            Path(path).write_text(json.dumps({"theme": "dark", "removed_option": 1}), encoding="utf-8")
            self.assertEqual(load_settings(path), AppSettings(theme="dark"))

    def test_defaults_carry_no_personal_paths(self):
        defaults = AppSettings()
        self.assertEqual((defaults.cache_dir, defaults.output_dir), ("", ""))
        self.assertEqual(defaults.model, "")

    def test_invalid_model_settings_require_a_new_selection(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "settings.json")
            for saved in ([], {"model": None}, {"model": 1}, {"cache_dir": []}):
                path.write_text(json.dumps(saved), encoding="utf-8")
                self.assertEqual(load_settings(str(path)), AppSettings())


class TimeTextTest(unittest.TestCase):
    def test_format(self):
        self.assertEqual(format_time(3661.5), "1:01:01.500")
        self.assertEqual(format_time(0.0016), "0:00:00.002")
        self.assertEqual(format_time(-1), "0:00:00.000")

    def test_parse_accepts_editor_and_subtitle_forms(self):
        self.assertEqual(parse_time("1:01:01.500"), 3661.5)
        self.assertEqual(parse_time("02:03,25"), 123.25)
        self.assertEqual(parse_time("0:00:07"), 7.0)

    def test_parse_rejects_nonsense(self):
        for text in ("", "abc", "1:75:00", "12.5"):
            with self.assertRaises(ValueError, msg=text):
                parse_time(text)


class BatchProgressTest(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.progress = BatchProgress(2, STAGE_SHARES_WITH_VOICE_DETECTION, clock=lambda: self.now)

    def test_stages_fill_each_file_in_order(self):
        shares = STAGE_SHARES_WITH_VOICE_DETECTION
        before_transcribing = shares[Stage.READING_AUDIO] + shares[Stage.FINDING_SPEECH]
        self.assertAlmostEqual(self.progress.update(0, Stage.FINDING_SPEECH, 1.0), before_transcribing / 2)
        self.assertAlmostEqual(self.progress.update(0, Stage.TRANSCRIBING, 1.0), 0.5)
        self.assertAlmostEqual(self.progress.update(1, Stage.READING_AUDIO, 0.0), 0.5)

    def test_never_moves_backwards(self):
        self.progress.update(0, Stage.TRANSCRIBING, 0.5)
        self.assertGreater(self.progress.update(0, Stage.READING_AUDIO, 0.0), 0.0)

    def test_files_worked_on_side_by_side_add_up(self):
        self.progress.update(1, Stage.TRANSCRIBING, 0.0)  # the second file is ready first
        shares = STAGE_SHARES_WITH_VOICE_DETECTION
        before_transcribing = shares[Stage.READING_AUDIO] + shares[Stage.FINDING_SPEECH]
        self.assertAlmostEqual(self.progress.update(0, Stage.TRANSCRIBING, 0.0), before_transcribing)
        self.assertAlmostEqual(self.progress.finish_file(1), (1 + before_transcribing) / 2)
        self.assertAlmostEqual(self.progress.finish_file(0), 1.0)

    def test_time_left_at_the_pace_so_far(self):
        self.progress.update(0, Stage.READING_AUDIO, 1.0)
        self.assertIsNone(self.progress.seconds_left())  # too early to tell
        self.now += 30
        self.progress.update(0, Stage.TRANSCRIBING, 1.0)  # half the batch in 30 s
        self.assertAlmostEqual(self.progress.seconds_left(), 30.0)

    def test_shares_cover_a_whole_file(self):
        for shares in (STAGE_SHARES_WITH_VOICE_DETECTION, STAGE_SHARES_WITHOUT_VOICE_DETECTION):
            self.assertAlmostEqual(sum(shares.values()), 1.0)
            self.assertEqual(set(shares), set(Stage))


class DurationTextTest(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def test_rough_lengths(self):
        set_language("en")
        self.assertEqual(format_duration(42.4), "42 s")
        self.assertEqual(format_duration(200), "3 min 20 s")
        self.assertEqual(format_duration(3 * 3600 + 125), "3 h 2 min")
        set_language("zh_TW")
        self.assertEqual(format_duration(200), "3 分 20 秒")


if __name__ == "__main__":
    unittest.main()
