# coding:utf-8
"""The window's start / cancel / load lifecycle, driven offscreen with a fake model."""

import os
import tempfile
import time
import unittest
from contextlib import chdir
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402
from PySide6.QtCore import QPoint, QRect, Qt, QThread, QTimer, Signal  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QPushButton  # noqa: E402

import CohereTranscribeGUI as gui  # noqa: E402
import cohere_gui.model_session as model_session  # noqa: E402
from cohere_asr.model_ids import COHERE_MODEL_NAMES  # noqa: E402
from cohere_asr.progress import Stage  # noqa: E402
from cohere_asr.shared_batches import Cancelled  # noqa: E402
from cohere_asr.subtitle_writers import SUBTITLE_FORMATS, WORD_TIMED_RENDERERS  # noqa: E402
from cohere_asr.audio import SAMPLING_RATE  # noqa: E402
from cohere_asr.transcriber import CohereTranscriber  # noqa: E402
from cohere_asr.transcript import PieceTranscript, SubtitleLine, Transcript  # noqa: E402
from cohere_gui.export_dialog import ExportNameDialog  # noqa: E402
from cohere_gui.i18n import UI_LANGUAGES, set_language, tr  # noqa: E402
from cohere_gui.main_window import MainWindow  # noqa: E402
from cohere_gui.model_page import LOCAL_FOLDER_CHOICE  # noqa: E402
from cohere_gui.profile_bar import ProfileConfirmationDialog, ProfileNameDialog  # noqa: E402
from cohere_gui.settings import AppSettings, LanguageProfile, load_settings, save_settings  # noqa: E402
from cohere_gui.transcribe_page import AudioTrackDialog  # noqa: E402
from cohere_gui.widgets import select_by_data  # noqa: E402
from cohere_gui.workers import TranscribeWorker  # noqa: E402
from tests.synthetic_media import make_video  # noqa: E402

APP = QApplication.instance() or QApplication([])
LOAD_SECONDS = 0.3


class FakeTranscriber:
    device = SimpleNamespace(type="cpu")
    dtype = "torch.float32"

    def transcribe_files(self, paths, request, events):
        for index, path in enumerate(paths):
            events.file_started(index, path)
            time.sleep(0.05)
            if events.cancel_requested():
                raise Cancelled()
            events.stage_progress(index, Stage.TRANSCRIBING, 1.0)
            events.file_done(index, Transcript(path, "en", 1.0, [SubtitleLine(0.0, 1.0, "hello")]))


class FakeLoadWorker(QThread):
    loaded = Signal(object)
    failed = Signal(str)
    started_loads = 0

    def __init__(self, options, parent=None):
        super().__init__(parent)
        FakeLoadWorker.started_loads += 1

    def run(self):
        time.sleep(LOAD_SECONDS)
        self.loaded.emit(FakeTranscriber())


def wait_until(condition, seconds=5.0):
    deadline = time.time() + seconds
    while not condition() and time.time() < deadline:
        APP.processEvents()
        time.sleep(0.01)
    return condition()


def make_model_folder(root):
    (root / "config.json").write_text('{"model_type": "cohere_asr_v2"}', encoding="utf-8")
    (root / "alignment_tokenizer").mkdir()
    for name in ("model.safetensors", "processor_config.json", "tokenizer.json", "tokenizer_config.json",
                 "alignment_tokenizer/tokenizer.json", "alignment_tokenizer/tokenizer_config.json"):
        (root / name).touch()


@mock.patch("cohere_gui.results_page.QDesktopServices.openUrl", return_value=True)
class OpenOutputFolderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.settings = self.root / "settings.json"
        self.addCleanup(set_language, "en")
        set_language("en")

    def make_window(self):
        window = MainWindow(AppSettings(), str(self.settings))
        self.addCleanup(window.close)
        return window

    def test_folder_uses_live_field_or_selected_source(self, open_url):
        page = self.make_window().results_page
        self.assertFalse(page.open_folder.isEnabled())
        page.open_folder.click()
        open_url.assert_not_called()
        first = self.root / "Test folder"
        second = self.root / "Übung #2"
        first.mkdir()
        second.mkdir()

        def click_and_expect(folder):
            open_url.reset_mock()
            page.open_folder.click()
            open_url.assert_called_once()
            url = open_url.call_args.args[0]
            self.assertTrue(url.isLocalFile())
            self.assertEqual(Path(url.toLocalFile()), folder)

        page.output_dir.path.setText(str(first))
        click_and_expect(first)
        page.output_dir.path.setText(str(second))
        click_and_expect(second)
        first_result = Transcript(str(first / "one.wav"), "en", 1, [])
        page.add_transcript(first_result)
        page.add_transcript(Transcript(str(second / "two.wav"), "en", 1, []))
        click_and_expect(second)
        page.output_dir.path.clear()
        click_and_expect(second)
        select_by_data(page.file_choice, first_result.key)
        page.name_template = "{invalid}"
        click_and_expect(first)
        self.assertFalse(list(first.iterdir()))
        self.assertFalse(list(second.iterdir()))
        self.assertFalse(self.settings.exists())

    def test_invalid_folder_and_launch_failure_in_each_language(self, open_url):
        regular_file = self.root / "file.txt"
        regular_file.touch()
        missing = self.root / "missing"
        open_url.return_value = False
        for language in UI_LANGUAGES:
            set_language(language)
            window = self.make_window()
            page = window.results_page
            self.assertEqual(page.open_folder.text(), tr("results.open_folder"))
            with mock.patch("cohere_gui.main_window.InfoBar.error") as error:
                open_url.reset_mock()
                for invalid in (missing, regular_file):
                    page.output_dir.set_folder(str(invalid))
                    page.open_folder.click()
                    self.assertEqual(error.call_args.args[1], tr("results.folder_missing"))
                open_url.assert_not_called()
                page.output_dir.set_folder(str(self.root))
                page.open_folder.click()
                open_url.assert_called_once()
                self.assertEqual(error.call_args.args[1], tr("results.folder_open_failed"))
        self.assertEqual(list(self.root.iterdir()), [regular_file])

    def test_folder_controls_and_export_actions_fit_with_either_navigation_width(self, open_url):
        chosen = self.root / "Ordner Ü"
        chosen.mkdir()
        for language in UI_LANGUAGES:
            set_language(language)
            window = self.make_window()
            page = window.results_page
            page.add_transcript(Transcript(str(self.root / "sample.wav"), "en", 1, [SubtitleLine(0, 1, "Test")]))
            window.switchTo(page)
            window.show()
            window.navigationInterface.expand(useAni=False)
            self.assertEqual((window.width(), window.height()), (1100, 820))

            for expanded in (True, False):
                with self.subTest(language=language, expanded=expanded):
                    if not expanded:
                        window.navigationInterface.toggle()
                    QTest.qWait(400)
                    self.assertEqual(window.navigationInterface.width() > 70, expanded)
                    self.assertEqual(page.horizontalScrollBar().maximum(), 0)
                    self.assertEqual(page.verticalScrollBar().maximum(), 0)
                    viewport = page.viewport()
                    for control in (page.output_dir.path, page.output_dir.browse, page.open_folder,
                                    page.export_current, page.export_all, page.gemini, page.file_names):
                        self.assertTrue(control.isVisible())
                        rect = QRect(control.mapTo(viewport, QPoint()), control.size())
                        self.assertTrue(viewport.rect().contains(rect), (control, rect, viewport.rect()))

                    page.output_dir.path.clear()
                    open_url.reset_mock()
                    with mock.patch("cohere_gui.widgets.QFileDialog.getExistingDirectory",
                                    return_value=str(chosen)) as browse:
                        QTest.mouseClick(page.output_dir.browse, Qt.MouseButton.LeftButton)
                    browse.assert_called_once()
                    QTest.mouseClick(page.open_folder, Qt.MouseButton.LeftButton)
                    open_url.assert_called_once()
                    self.assertEqual(Path(open_url.call_args.args[0].toLocalFile()), chosen)
            window.close()


class SettingsLockTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, "en")

    @mock.patch.object(gui.QMessageBox, "warning")
    def test_second_start_cannot_edit_same_file_but_other_files_and_restart_work(self, warning):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "profiles", "settings.json")
            other = os.path.join(folder, "profiles", "other.json")
            saved = AppSettings(profiles={"Zürich": LanguageProfile(language="de")})

            def first_window(app, settings_file):
                with mock.patch.object(gui, "_run_window", return_value=0) as another:
                    self.assertEqual(gui._run_with_settings(app, settings_file), 1)
                    another.assert_not_called()
                    warning.assert_called_once_with(None, tr("app.title"), tr("app.settings_busy"))
                    self.assertEqual(gui._run_with_settings(app, other), 0)
                    another.assert_called_once_with(app, other)
                save_settings(saved, settings_file)
                return 0

            with mock.patch.object(gui, "_run_window", side_effect=first_window):
                self.assertEqual(gui._run_with_settings(APP, path), 0)
            with mock.patch.object(gui, "_run_window", return_value=0) as restart:
                self.assertEqual(gui._run_with_settings(APP, path), 0)
                restart.assert_called_once_with(APP, path)
            self.assertEqual(load_settings(path), saved)

    @mock.patch.object(gui.QMessageBox, "warning")
    def test_failure_to_create_lock_directory_prevents_an_unprotected_start(self, warning):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(gui, "_run_window") as run:
            blocked = Path(folder, "file")
            blocked.touch()
            self.assertEqual(gui._run_with_settings(APP, str(blocked / "settings.json")), 1)
            run.assert_not_called()
            warning.assert_called_once_with(None, tr("app.title"), tr("app.settings_lock_failed"))


class WindowTestCase(unittest.TestCase):
    ui_language = "en"

    def setUp(self):
        set_language(self.ui_language)
        self.real_worker = model_session.ModelLoadWorker
        model_session.ModelLoadWorker = FakeLoadWorker
        FakeLoadWorker.started_loads = 0
        self.folder = tempfile.TemporaryDirectory()
        settings = AppSettings(model=COHERE_MODEL_NAMES[0])
        self.window = MainWindow(settings, os.path.join(self.folder.name, "settings.json"))
        self.window.transcribe_page.add_paths([os.path.join(self.folder.name, "talk.wav")])

    def tearDown(self):
        # Closing with work still running ends the process, so let the fakes finish first.
        wait_until(lambda: not self.window.model.is_loading() and self.window.transcribe_worker is None)
        self.window.close()
        model_session.ModelLoadWorker = self.real_worker
        set_language("en")
        self.folder.cleanup()

    def press_start(self):
        self.window.transcribe_page.start_button.click()


class LifecycleTest(WindowTestCase):
    def test_unconfigured_or_missing_folder_blocks_both_actions(self):
        page = self.window.model_page
        for folder in ("", os.path.join(self.folder.name, "missing"), "CohereLabs/cohere-transcribe-other"):
            page.apply_settings(AppSettings(model=folder))
            with self.subTest(folder=folder), mock.patch.object(self.window, "_notify_error") as notify:
                page.load_button.click()
                self.press_start()
                self.assertEqual(notify.call_args_list, [mock.call(tr("model.unavailable"))] * 2)
                self.assertFalse(self.window.transcribe_page.running)
                self.assertEqual(FakeLoadWorker.started_loads, 0)
                page.store_settings(self.window.settings)
                self.assertEqual(self.window.settings.model, folder)

    @mock.patch.dict(os.environ)
    @mock.patch("cohere_asr.transcriber.AutoProcessor")
    @mock.patch("cohere_asr.transcriber.AutoModelForSpeechSeq2Seq")
    @mock.patch("cohere_asr.model_files.snapshot_download", side_effect=FileNotFoundError())
    def test_saved_ids_with_no_cache_release_controls_and_show_local_choice(self, lookup, loader, processor):
        os.environ.pop("HF_HUB_OFFLINE", None)
        os.environ.pop("TRANSFORMERS_OFFLINE", None)
        model_session.ModelLoadWorker = self.real_worker
        page = self.window.model_page
        for model in COHERE_MODEL_NAMES:
            page.apply_settings(AppSettings(model=model))
            for action in (self.press_start, page.load_button.click):
                with self.subTest(model=model, action=action), mock.patch.object(self.window, "_notify_error") as notify:
                    action()
                    self.assertTrue(wait_until(lambda: notify.called))
                    notify.assert_called_once_with(tr("model.unavailable"), title=tr("model.load_failed"))
                    self.assertEqual(lookup.call_count, 1)
                    self.assertIs(lookup.call_args.kwargs["local_files_only"], True)
                    lookup.reset_mock()
                    self.assertTrue(page.load_button.isEnabled())
                    self.assertFalse(self.window.transcribe_page.running)
                    self.assertIsNone(self.window.pending_batch)
                    self.assertIsNone(self.window.transcribe_worker)
        loader.from_pretrained.assert_not_called()
        processor.from_pretrained.assert_not_called()

    def test_title_bar_shows_the_app_icon(self):
        self.assertFalse(self.window.titleBar.iconLabel.pixmap().isNull())

    def test_start_loads_the_model_then_transcribes(self):
        self.press_start()
        self.assertTrue(wait_until(lambda: self.window.results_page.transcripts))
        self.assertTrue(wait_until(lambda: not self.window.transcribe_page.running))
        self.assertEqual(FakeLoadWorker.started_loads, 1)

    def test_the_log_gives_each_file_its_audio_length_and_the_batch_its_total_time(self):
        self.press_start()
        self.assertTrue(wait_until(lambda: not self.window.transcribe_page.running and self.window.results_page.transcripts))
        log_lines = self.window.transcribe_page.log.toPlainText().splitlines()
        self.assertEqual(log_lines[0], "Done: Track 1 · talk.wav (1 s of audio, 1 lines)")
        self.assertRegex(log_lines[-1], r"^Tracks completed: 1\. Failed: 0\. Total time: \d+ s\.$")

    def test_cancel_while_loading_starts_no_batch(self):
        self.press_start()
        self.press_start()  # the button now reads Cancel
        self.assertFalse(self.window.transcribe_page.running)
        self.assertTrue(wait_until(lambda: self.window.model.transcriber is not None))
        APP.processEvents()
        self.assertIsNone(self.window.transcribe_worker)
        self.assertEqual(self.window.results_page.transcripts, {})

    def test_start_during_a_model_page_load_loads_once(self):
        self.window.model_page.load_button.click()
        self.press_start()
        self.assertTrue(wait_until(lambda: self.window.results_page.transcripts))
        self.assertEqual(FakeLoadWorker.started_loads, 1)

    def test_an_invalid_local_folder_leaves_start_usable(self):
        select_by_data(self.window.model_page.model_choice, LOCAL_FOLDER_CHOICE)
        self.window.model_page.local_folder.set_folder(self.folder.name)  # no config.json in it
        self.press_start()
        self.assertFalse(self.window.transcribe_page.running)
        self.assertIsNone(self.window.pending_batch)
        self.assertEqual(FakeLoadWorker.started_loads, 0)

    def test_start_rechecks_a_loaded_folder_that_has_disappeared(self):
        page = self.window.model_page
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "config.json"), "w", encoding="utf-8") as config:
                config.write('{"model_type": "cohere_asr_v2"}')
            page.apply_settings(AppSettings(model=folder))
            page.load_button.click()
            self.assertTrue(wait_until(lambda: self.window.model.transcriber is not None))
        with mock.patch.object(self.window, "_notify_error") as notify:
            self.press_start()
            notify.assert_called_once_with(tr("model.unavailable"))
        self.assertFalse(self.window.transcribe_page.running)
        self.assertIsNone(self.window.transcribe_worker)

    @mock.patch("cohere_asr.model_files.snapshot_download")
    def test_reuse_rechecks_folder_and_cache_and_recovers_without_reloading(self, lookup):
        root = Path(self.folder.name)
        make_model_folder(root)
        tokenizer = root / "alignment_tokenizer" / "tokenizer.json"
        lookup.return_value = str(root)
        page = self.window.model_page

        def expect_blocked():
            with mock.patch.object(self.window, "_notify_error") as notify:
                self.press_start()
                notify.assert_called_once_with(tr("model.unavailable"))
            self.assertIsNone(self.window.pending_batch)
            self.assertIsNone(self.window.transcribe_worker)
            self.assertFalse(self.window.transcribe_page.running)

        for model in (str(root), COHERE_MODEL_NAMES[0]):
            with self.subTest(model=model):
                page.apply_settings(AppSettings(model=model))
                page.load_button.click()
                self.assertTrue(wait_until(lambda: not self.window.model.is_loading()))
                loads = FakeLoadWorker.started_loads
                tokenizer.unlink()
                expect_blocked()
                tokenizer.touch()
                if model in COHERE_MODEL_NAMES:
                    lookup.side_effect = FileNotFoundError()
                    expect_blocked()
                    lookup.side_effect = None
                self.press_start()
                self.assertTrue(self.window.transcribe_page.running)
                self.assertTrue(wait_until(lambda: self.window.finished_count == 1
                                          and not self.window.transcribe_page.running))
                self.assertEqual(FakeLoadWorker.started_loads, loads)
        self.assertEqual(lookup.call_count, 3)
        self.assertTrue(all(call.kwargs["local_files_only"] for call in lookup.call_args_list))

    @mock.patch("cohere_asr.transcriber.AutoProcessor")
    @mock.patch("cohere_asr.transcriber.AutoModelForSpeechSeq2Seq")
    @mock.patch("cohere_asr.model_files.snapshot_download")
    def test_local_folder_named_like_a_cache_id_stays_a_path_after_reopening(self, lookup, loader, processor):
        model_session.ModelLoadWorker = self.real_worker
        page = self.window.model_page
        with chdir(self.folder.name):
            relative = COHERE_MODEL_NAMES[1]
            folder = Path(relative).absolute()
            folder.mkdir(parents=True)
            make_model_folder(folder)
            select_by_data(page.model_choice, LOCAL_FOLDER_CHOICE)
            page.local_folder.set_folder(relative)
            page.load_button.click()
            self.assertTrue(wait_until(lambda: self.window.model.transcriber is not None))
            self.assertEqual(self.window.model.loaded_options.model, str(folder))
            processor.from_pretrained.assert_called_once_with(str(folder), local_files_only=True)
            self.assertEqual(loader.from_pretrained.call_args.args, (str(folder),))
            page.store_settings(self.window.settings)
            save_settings(self.window.settings, self.window.settings_file)
        page.apply_settings(AppSettings(model=relative))
        self.assertEqual(page.model_choice.currentData(), relative)
        page.apply_settings(load_settings(self.window.settings_file))
        self.assertEqual(page.model_choice.currentData(), LOCAL_FOLDER_CHOICE)
        self.assertEqual(page.selected_model(), str(folder))
        lookup.assert_not_called()

    def test_finished_workers_let_go_of_the_model(self):
        self.press_start()
        self.assertTrue(wait_until(lambda: self.window.results_page.transcripts))
        self.assertTrue(wait_until(lambda: self.window.transcribe_worker is None))
        for worker in self.window.findChildren(TranscribeWorker):
            self.assertIsNone(worker.transcriber)

    def test_closing_during_a_load_ends_at_once_with_settings_saved(self):
        self.window.model_page.load_button.click()
        ended = []
        self.window.end_process_now = lambda: ended.append(True)
        self.window.close()
        self.assertEqual(ended, [True])
        self.assertTrue(os.path.isfile(os.path.join(self.folder.name, "settings.json")))

    def test_start_reloads_when_another_model_is_chosen(self):
        self.press_start()
        self.assertTrue(wait_until(lambda: self.window.results_page.transcripts))
        self.assertTrue(wait_until(lambda: not self.window.transcribe_page.running))
        select_by_data(self.window.model_page.model_choice, "CohereLabs/cohere-transcribe-2.0-nano")
        self.press_start()
        self.assertTrue(wait_until(lambda: FakeLoadWorker.started_loads == 2))


class ProfilesTest(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.bar = self.window.profile_bar
        self.full = LanguageProfile(model=COHERE_MODEL_NAMES[0], language="de")
        self.nano = LanguageProfile(model=COHERE_MODEL_NAMES[1], language="en", device="cpu", precision="float32",
                                    transcript_mode="clean", use_voice_detection=True, voice_threshold=0.25,
                                    chinese_script="traditional", line_style="song")
        self.save_as("Zürich", self.full)
        self.save_as("東京", self.nano)

    def save_as(self, name, profile):
        self.window.model_page.apply_settings(profile)
        self.window.transcribe_page.apply_settings(profile)
        with mock.patch.object(self.bar, "_ask_name", return_value=name):
            self.bar.save_button.click()

    def test_result_remembers_start_profile_and_date_after_switching(self):
        with mock.patch("cohere_gui.main_window.date") as clock:
            clock.today.return_value.isoformat.return_value = "2026-01-01"
            self.press_start()
        self.assertTrue(wait_until(lambda: not self.window.transcribe_page.running))
        self.bar.choice.setCurrentIndex(0)
        self.assertEqual(self.window.settings.active_profile, "Zürich")
        page = self.window.results_page
        page.name_template = "{profile}_{date}_{language}"
        [result] = page.all_transcripts()
        self.assertEqual(page.suggested_basename(result), "東京_2026-01-01_en")

    def test_name_dialog_rejects_blanks_and_equivalent_names(self):
        dialog = ProfileNameDialog(self.window, self.bar.profiles, "東京")
        for name in ("  ", " ZÜRICH ", "zu\u0308rich", "a\nb", "\u200b", "\u200d", "\u2060\ufe0f",
                     "Zürich\u200b", "\u200d Zürich", "Zü\u200brich", "\u2800", "\u3164"):
            dialog.name.setText(name)
            self.assertFalse(dialog.yesButton.isEnabled())
        for name in ("東京", "🌍 Français", "👩\u200d💻", "فارسی", "हिन्दी"):
            dialog.name.setText(name)
            self.assertTrue(dialog.yesButton.isEnabled())

    def test_cpu_status_keeps_the_requested_precision_in_the_profile(self):
        self.window.model_page.cuda_available = True
        self.bar.choice.setCurrentIndex(0)
        self.assertIn("CUDA  ·  bfloat16", self.bar.status.text())
        select_by_data(self.window.model_page.device, "cpu")
        self.assertIn("CPU  ·  float32", self.bar.status.text())
        self.assertEqual(self.bar._snapshot().precision, "bfloat16")
        self.window.model_page.cuda_available = False
        self.bar.revert_button.click()
        self.assertIn("CPU  ·  float32", self.bar.status.text())
        self.assertEqual(self.bar._snapshot(), self.full)

    def test_confirmation_buttons_fit_the_standard_window_for_long_names(self):
        self.window.show()
        name = "漢" * 6000
        for question in ("profile.confirm_update", "profile.confirm_delete"):
            dialog = ProfileConfirmationDialog(self.window, tr(question), name)
            dialog.show()
            APP.processEvents()
            self.assertEqual(dialog.name.toPlainText(), name)
            self.assertTrue(dialog.name.isReadOnly())
            for button in (dialog.yesButton, dialog.cancelButton):
                self.assertTrue(button.isVisible())
                self.assertTrue(self.window.rect().contains(button.mapTo(self.window, button.rect().topLeft())))
                self.assertTrue(self.window.rect().contains(button.mapTo(self.window, button.rect().bottomRight())))
            dialog.hide()

    def test_long_names_keep_their_identity_even_if_the_button_elides_them(self):
        name = "A & B " * 60 + "東京"
        self.save_as(name, self.nano)
        self.bar.choice.setCurrentIndex(0)
        self.bar.choice.setCurrentIndex(2)
        self.assertEqual(self.bar.choice.currentData(), name)
        self.assertEqual(self.bar.choice.itemText(2), name)
        self.assertEqual(self.bar._snapshot(), self.nano)

    def test_modified_values_survive_rename_and_restart_separately_from_saved_values(self):
        self.window.model_page.apply_settings(self.full)
        self.window.transcribe_page.voice_threshold.setValue(0.6)
        self.assertIn(tr("profile.modified"), self.bar.status.text())
        with mock.patch.object(self.bar, "_ask_name", return_value="日本語"):
            self.bar.rename_button.click()
        edited = self.bar._snapshot()
        path = self.window.settings_file
        self.window.close()
        self.window = MainWindow(load_settings(path), path)
        bar = self.window.profile_bar
        self.assertEqual(bar.profiles, {"Zürich": self.full, "日本語": self.nano})
        self.assertEqual(bar.choice.currentData(), "日本語")
        self.assertEqual(bar._snapshot(), edited)
        bar.revert_button.click()
        self.assertEqual(bar._snapshot(), self.nano)
        self.assertFalse(bar.update_button.isEnabled())

    def test_update_and_delete_require_confirmation_and_target_only_the_selected_profile(self):
        self.window.transcribe_page.use_voice_detection.setChecked(False)
        edited = self.bar._snapshot()
        with mock.patch.object(self.bar, "_confirm", side_effect=[False, True, False, True]):
            self.bar.update_button.click()
            self.assertEqual(self.bar.profiles["東京"], self.nano)
            self.bar.update_button.click()
            self.assertEqual(self.bar.profiles["東京"], edited)
            self.bar.delete_button.click()
            self.assertIn("東京", self.bar.profiles)
            self.bar.delete_button.click()
        self.assertEqual(self.bar.profiles, {"Zürich": self.full})
        self.assertFalse(self.bar.delete_button.isEnabled())
        self.assertEqual(self.bar._snapshot(), edited)
        self.bar.choice.setCurrentIndex(0)
        self.assertEqual(self.bar._snapshot(), self.full)

    def test_switch_preserves_queue_results_and_global_controls(self):
        window = self.window
        global_settings = AppSettings(ui_language="zh_CN", theme="light", cache_dir=self.folder.name,
                                      output_dir=self.folder.name, export_formats=["srt", "ass"], word_timing=True)
        window.settings_page.apply_settings(global_settings)
        window.results_page.apply_settings(global_settings)
        result = Transcript("done.wav", "en", 1.0, [SubtitleLine(0, 1, "test")])
        window.results_page.add_transcript(result)
        paths = window.transcribe_page.paths()
        self.bar.choice.setCurrentIndex(0)
        self.assertEqual(self.bar._snapshot(), self.full)
        self.assertEqual(FakeLoadWorker.started_loads, 0)
        self.assertFalse(window.transcribe_page.running)
        self.assertEqual(window.transcribe_page.paths(), paths)
        self.assertEqual(window.results_page.all_transcripts(), [result])
        actual = AppSettings()
        window.settings_page.store_settings(actual)
        window.results_page.store_settings(actual)
        self.assertEqual(actual, global_settings)

    def test_output_folder_survives_profile_changes_and_restart(self):
        target = os.path.join(self.folder.name, "New output")
        self.window.results_page.output_dir.set_folder(target)
        self.bar.choice.setCurrentIndex(0)
        path = self.window.settings_file
        self.window.close()
        self.window = MainWindow(load_settings(path), path)
        self.window.profile_bar.choice.setCurrentIndex(1)
        page = self.window.results_page
        self.assertEqual(page.export_options().output_dir, target)
        page.output_dir.set_folder("")
        self.assertIsNone(page.export_options().output_dir)

    def test_switch_is_locked_during_load_and_batch_then_start_uses_the_new_profile(self):
        self.window.transcribe_page.add_paths(["another.wav"])
        self.press_start()
        for phase in ("loading", "running"):
            if phase == "running":
                self.assertTrue(wait_until(lambda: self.window.transcribe_worker is not None))
            self.assertFalse(self.bar.isEnabled())
            self.bar.choice.setCurrentIndex(0)
            self.assertEqual(self.bar.choice.currentData(), "東京")
            self.assertEqual(self.bar._snapshot(), self.nano)
        self.assertTrue(wait_until(lambda: self.bar.isEnabled()))
        self.assertEqual(self.window.model.loaded_options.model, self.nano.model)
        self.bar.choice.setCurrentIndex(0)
        self.assertEqual(FakeLoadWorker.started_loads, 1)
        self.press_start()
        self.assertEqual(self.window.pending_batch.request.language, "de")
        self.assertTrue(wait_until(lambda: self.bar.isEnabled()))
        self.assertEqual(FakeLoadWorker.started_loads, 2)
        self.assertEqual(self.window.model.loaded_options, self.window._chosen_load_options())
        self.assertEqual(self.window.model.loaded_options.model, self.full.model)

    def test_cancel_while_loading_keeps_profiles_locked(self):
        self.window.model_page.load_button.click()
        self.assertFalse(self.bar.isEnabled())
        self.press_start()
        self.press_start()
        self.assertFalse(self.bar.isEnabled())
        self.assertTrue(wait_until(lambda: self.bar.isEnabled()))
        self.assertFalse(self.window.results_page.transcripts)

    def test_missing_folder_can_be_corrected_and_updated_without_a_fallback(self):
        missing = LanguageProfile(model=os.path.join(self.folder.name, "missing"))
        self.save_as("Local", missing)
        self.bar.choice.setCurrentIndex(0)
        self.bar.choice.setCurrentIndex(2)
        with mock.patch.object(self.window, "_notify_error") as notify:
            self.press_start()
            notify.assert_called_once_with(tr("model.unavailable"))
        self.assertEqual(FakeLoadWorker.started_loads, 0)
        make_model_folder(Path(self.folder.name))
        self.window.model_page.local_folder.set_folder(self.folder.name)
        self.assertEqual(self.bar.profiles["Local"], missing)
        with mock.patch.object(self.bar, "_confirm", return_value=True):
            self.bar.update_button.click()
        self.assertEqual(self.bar.profiles["Local"].model, self.folder.name)
        self.press_start()
        self.assertTrue(wait_until(lambda: self.window.results_page.transcripts))
        self.assertEqual(self.window.model.loaded_options.model, self.folder.name)


class StartFixesTheBatchTest(WindowTestCase):
    def test_files_changed_while_the_model_loads_do_not_join_the_batch(self):
        self.press_start()
        self.window.transcribe_page.file_list.clear()
        self.window.transcribe_page.add_paths([os.path.join(self.folder.name, "later.wav")])
        self.assertTrue(wait_until(lambda: self.window.results_page.transcripts))
        self.assertEqual([os.path.basename(t.source_path) for t in self.window.results_page.all_transcripts()],
                         ["talk.wav"])

    def test_a_dropped_folder_adds_its_media_files(self):
        media = os.path.join(self.folder.name, "media")
        os.makedirs(media)
        for name in ("b.mp3", "a.wav", "notes.txt"):
            open(os.path.join(media, name), "w").close()
        self.window.transcribe_page.file_list.clear()
        self.window.transcribe_page.add_paths([media])
        self.assertEqual([os.path.basename(path) for path in self.window.transcribe_page.paths()], ["a.wav", "b.mp3"])


class ToneTranscriber(CohereTranscriber):
    """Use the real worker, decoder and batcher. Recognize sine waves instead of speech."""
    def __init__(self):
        self.device = SimpleNamespace(type="cpu")
        self.dtype = "torch.float32"

    def _transcribe_batch(self, pieces, request):
        results = []
        for piece in pieces:
            start = piece.start_seconds + np.argmax(np.abs(piece.samples) > 0.01) / SAMPLING_RATE
            hz = np.argmax(np.abs(np.fft.rfft(piece.samples[-SAMPLING_RATE:])))
            results.append(PieceTranscript([SubtitleLine(start, start + 0.5, str(hz))]))
        return results


class AudioTrackTest(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.page = self.window.transcribe_page
        self.page.file_list.clear()
        self.first = self.video("talk.mkv")
        self.second = self.video("other/talk.mkv")
        with mock.patch("cohere_gui.transcribe_page.audio_tracks") as probe:
            self.page.add_paths([self.first, self.second, self.first])
            probe.assert_not_called()

    def video(self, name, count=3):
        path = Path(self.folder.name, name)
        path.parent.mkdir(exist_ok=True)
        make_video(path, count)
        return str(path)

    def choose(self, row, *numbers):
        self.page.file_list.setCurrentRow(row)

        def select(dialog):
            for number, box in dialog.boxes.items():
                if box.isChecked() != (number in numbers):
                    box.click()
            self.assertTrue(dialog.yesButton.isEnabled())
            return True

        with mock.patch.object(AudioTrackDialog, "exec", select):
            self.page.track_button.click()
        self.assertEqual(self.page.file_list.item(row).tracks, numbers)

    def test_selections_follow_entries_and_stay_out_of_profiles(self):
        self.choose(0, 2)
        self.choose(1, 3)
        bar = self.window.profile_bar
        with mock.patch.object(bar, "_ask_name", return_value="Test"):
            bar.save_button.click()
        self.page.language.setCurrentIndex(1)
        bar.revert_button.click()
        self.assertEqual(self.page.request().audio_tracks, {self.first: (2,), self.second: (3,)})
        self.page._remove_selected()
        self.page.add_paths([self.second])
        self.assertEqual(self.page.request().audio_tracks, {self.first: (2,)})
        self.choose(0, 1)
        self.assertFalse(self.page.request().audio_tracks)
        self.choose(1, 2)
        self.page.file_list.clear()
        self.page.add_paths([self.second])
        self.assertFalse(self.page.request().audio_tracks)
        self.choose(0, 2)
        self.window.close()
        self.assertNotIn("talk.mkv", Path(self.window.settings_file).read_text("utf-8"))

    def test_multiple_tracks_in_one_start_edit_and_export_independently(self):
        self.window.show()
        self.window.navigationInterface.expand(useAni=False)
        APP.processEvents()
        self.choose(0, 2, 3)
        self.choose(1, 2)
        self.assertIn("Track 2 + Track 3", self.page.file_list.item(0).text())
        self.assertEqual(self.page.horizontalScrollBar().maximum(), 0)
        self.assertEqual(self.page.verticalScrollBar().maximum(), 0)
        for widget in (self.page.track_button, self.page.start_button, self.page.log):
            self.assertTrue(self.window.rect().contains(widget.mapTo(self.window, widget.rect().bottomRight())))
        with mock.patch(__name__ + ".FakeTranscriber", ToneTranscriber):
            self.press_start()
            self.choose(0, 1)
            self.assertTrue(wait_until(lambda: not self.page.running))
        self.assertEqual(FakeLoadWorker.started_loads, 1)
        self.assertEqual((self.window.finished_count, self.window.failed_count), (3, 0))
        self.assertEqual(self.page.progress.value(), 1000)
        self.assertIn("Track 3 · " + self.first, self.page.log.toPlainText())
        page = self.window.results_page
        self.assertTrue(wait_until(lambda: page.isVisible() and page.y() == 0))
        self.assertEqual(page.horizontalScrollBar().maximum(), 0)
        self.assertEqual(page.verticalScrollBar().maximum(), 0)
        self.assertEqual(len(set(page.file_choice.itemText(i) for i in range(3))), 3)
        two, three = page.transcripts[self.first, 2, 1], page.transcripts[self.first, 3, 1]
        self.assertNotEqual(two.audio_digest, three.audio_digest)
        self.assertEqual((two.lines[0].text, three.lines[0].text), ("440", "660"))
        # The sine wave starts at zero. The first nonzero sample follows one sample later.
        self.assertAlmostEqual(three.lines[0].start, 2.0, delta=1 / SAMPLING_RATE)
        select_by_data(page.file_choice, three.key)
        self.assertIs(page.player.transcript, three)
        self.assertEqual(page.player.track.text(), "Track 3")
        page.table.item(0, 2).setText("Third")
        select_by_data(page.file_choice, two.key)
        self.assertIs(page.player.transcript, two)
        page.table.item(0, 2).setText("Second")
        self.assertEqual(three.lines[0].text, "Third")
        folder = Path(self.folder.name, "out")
        page.output_dir.set_folder(str(folder))
        for box in page.format_boxes.values():
            box.setChecked(True)
        page.export_all.click()
        files = {p: p.read_bytes() for p in folder.iterdir()}
        self.assertEqual(len(files), 3 * len(SUBTITLE_FORMATS))
        for fmt in SUBTITLE_FORMATS:
            self.assertIn(b"Third", files[folder / f"talk_track-3.{fmt}"])
            self.assertIn(b"Second", files[folder / f"talk_track-2.{fmt}"])
            self.assertIn(b"440", files[folder / f"talk_track-2 (2).{fmt}"])
        page.table.item(0, 2).setText("Changed")
        with mock.patch("cohere_gui.main_window.MessageBox") as confirm:
            confirm.return_value.exec.return_value = False
            page.export_current.click()
            self.assertEqual(files, {p: p.read_bytes() for p in folder.iterdir()})
            confirm.return_value.exec.return_value = True
            page.export_current.click()
            self.assertEqual(confirm.return_value.exec.call_count, 2)
        self.assertEqual({p for p in files if p.read_bytes() != files[p]},
                         {folder / f"talk_track-2.{fmt}" for fmt in SUBTITLE_FORMATS})
        self.choose(0, 2)
        with mock.patch("cohere_gui.main_window.local_model_dir"):
            self.press_start()
            self.assertTrue(wait_until(lambda: not self.page.running))
        self.assertEqual(FakeLoadWorker.started_loads, 1)
        self.assertEqual(len(page.transcripts), 4)
        self.assertIs(page.transcripts[two.key], two)
        self.assertEqual(two.lines[0].text, "Changed")
        self.assertIs(page.transcripts[three.key], three)
        latest = page.transcripts[self.first, 2, 2]
        select_by_data(page.file_choice, latest.key)
        self.assertIn("Version 2", page.file_choice.currentText())
        page.export_current.click()
        self.assertIn(b"440", (folder / "talk_track-2_v2.srt").read_bytes())
        self.assertIn(b"Changed", (folder / "talk_track-2.srt").read_bytes())

    def test_missing_and_empty_tracks_do_not_discard_siblings(self):
        self.choose(0, 1, 2, 3)
        self.choose(1, 2, 3)
        make_video(self.first, empty_track=2)
        make_video(self.second, 2)
        with mock.patch(__name__ + ".FakeTranscriber", ToneTranscriber):
            self.press_start()
            self.assertTrue(wait_until(lambda: not self.page.running))
        self.assertEqual((self.window.finished_count, self.window.failed_count), (3, 2))
        self.assertEqual(set(self.window.results_page.transcripts),
                         {(self.first, 1, 1), (self.first, 3, 1), (self.second, 2, 1)})
        log = self.page.log.toPlainText()
        self.assertIn("Track 2 · " + self.first + ": " + tr("transcribe.decode_failed", number=2), log)
        self.assertIn("Track 3 · " + self.second + ": " + tr("transcribe.track_missing", number=3), log)

    def test_time_correction_survives_a_rerun(self):
        page = self.window.results_page
        previous = Transcript(self.first, "en", 1, [SubtitleLine(0, 1, "Sample")], 2)
        page.add_transcript(previous)
        page.table.item(0, 0).setText("00:00.250")
        for _ in range(2):
            latest = Transcript(self.first, "en", 1, [SubtitleLine(0, 1, "Sample")], 2)
            page.add_transcript(latest)
        self.assertEqual(page.all_transcripts(), [previous, latest])
        self.assertEqual(previous.lines[0].start, 0.25)
        self.assertEqual(latest.lines[0].start, 0)
        self.assertEqual(latest.version, 2)

    def test_dialog_shows_real_streams_and_start_fits_the_default_window(self):
        self.window.show()
        APP.processEvents()
        for widget in (self.window.profile_bar.choice, self.page.track_button, self.page.start_button):
            self.assertTrue(widget.isVisible())
            self.assertTrue(self.window.rect().contains(widget.mapTo(self.window, widget.rect().bottomRight())))
        self.choose(0, 3)
        shown = []

        def cancel(dialog):
            shown.append((dialog.selected_tracks(), [box.text() for box in dialog.boxes.values()]))
            dialog.boxes[1].click()
            return False

        with mock.patch.object(AudioTrackDialog, "exec", cancel):
            self.page.file_list.itemDoubleClicked.emit(self.page.file_list.item(0))
        self.assertEqual(shown, [((3,), ["Track 1", "Track 2 · Commentary · eng", "Track 3 · Late"])])
        self.assertEqual(self.page.request().audio_tracks, {self.first: (3,)})

    def test_missing_track_requires_a_new_selection(self):
        self.choose(0, 3)
        make_video(self.first, 1)
        enabled = []

        def inspect(dialog):
            enabled.append(dialog.yesButton.isEnabled())
            dialog.boxes[1].click()
            enabled.append(dialog.yesButton.isEnabled())
            return False

        with mock.patch.object(AudioTrackDialog, "exec", inspect):
            self.page.track_button.click()
        self.assertEqual(enabled, [False, True])
        self.assertEqual(self.page.request().audio_tracks, {self.first: (3,)})
        self.choose(0, 1)
        self.assertFalse(self.page.request().audio_tracks)

    def test_empty_track_preserves_edits_and_the_next_file_runs(self):
        make_video(self.first, empty_track=2)
        self.choose(0, 2)
        results = self.window.results_page
        previous = Transcript(self.first, "en", 1.0, [SubtitleLine(0.0, 1.0, "Original")])
        results.add_transcript(previous)
        results.table.item(0, 2).setText("Edited")
        with mock.patch(__name__ + ".FakeTranscriber", ToneTranscriber):
            self.press_start()
            self.assertTrue(wait_until(lambda: not self.page.running))
        self.assertEqual((self.window.finished_count, self.window.failed_count), (1, 1))
        self.assertIn(tr("transcribe.decode_failed", number=2), self.page.log.toPlainText())
        self.assertIs(results.transcripts[previous.key], previous)
        self.assertEqual(previous.lines[0].text, "Edited")
        self.assertEqual(results.transcripts[self.second, 1, 1].lines[0].text, "220")

    def test_decoded_silence_is_valid_audio(self):
        make_video(self.first, silent_track=3)
        self.choose(0, 3)
        with mock.patch(__name__ + ".FakeTranscriber", ToneTranscriber):
            self.press_start()
            self.assertTrue(wait_until(lambda: not self.page.running))
        self.assertEqual((self.window.finished_count, self.window.failed_count), (2, 0))
        silent = self.window.results_page.transcripts[self.first, 3, 1]
        self.assertEqual(silent.duration, 3.0)  # two seconds of delay and one second of decoded silence
        self.assertEqual(silent.lines[0].text, "0")

    def test_start_freezes_tracks_and_skips_only_missing_audio(self):
        changed = self.video("changed.mkv")
        silent = self.video("silent.mkv", 0)
        single = self.video("single.mkv", 1)
        self.page.add_paths([changed, silent, single])
        self.choose(0, 3)
        self.choose(1, 2)
        self.choose(2, 3)
        make_video(changed, 1)
        with mock.patch(__name__ + ".FakeTranscriber", ToneTranscriber):
            self.press_start()
            self.choose(0, 1)
            self.page.file_list.clear()
            self.assertTrue(wait_until(lambda: not self.page.running))
        self.assertEqual((self.window.finished_count, self.window.failed_count), (3, 2))
        self.assertIn(tr("transcribe.track_missing", number=3), self.page.log.toPlainText())
        self.assertIn(tr("transcribe.no_audio"), self.page.log.toPlainText())
        results = self.window.results_page
        self.assertEqual({result.source_path: result.lines[0].text for result in results.all_transcripts()},
                         {self.first: "660", self.second: "440", single: "220"})
        self.assertAlmostEqual(results.transcripts[self.first, 3, 1].lines[0].start, 2.0, places=3)
        self.assertEqual({result.source_path: result.audio_track for result in results.all_transcripts()},
                         {self.first: 3, self.second: 2, single: 1})
        select_by_data(results.file_choice, (self.first, 3, 1))
        results.table.item(0, 2).setText("Edited")
        results.output_dir.set_folder(self.folder.name)
        results.export_all.click()
        exports = {p: p.read_text("utf-8") for p in Path(self.folder.name).glob("talk*.srt")}
        self.assertEqual(len(exports), 2)
        self.assertTrue(any("00:00:02,000" in text and "Edited" in text for text in exports.values()))
        self.assertTrue(any("440" in text for text in exports.values()))
        results.table.item(0, 2).setText("Changed again")
        with mock.patch("cohere_gui.main_window.MessageBox") as confirm:
            confirm.return_value.exec.return_value = False
            results.export_current.click()
            confirm.return_value.exec.assert_called_once()
        self.assertEqual({p: p.read_text("utf-8") for p in exports}, exports)


class ResultsChoiceTest(WindowTestCase):
    def show_results(self):
        page = self.window.results_page
        self.window.show()
        self.window.navigationInterface.expand(useAni=False)
        self.window.switchTo(page)
        self.assertTrue(wait_until(lambda: page.isVisible() and page.y() == 0))
        page.output_dir.set_folder(self.folder.name)
        return page

    def open_menu(self, page):
        QTest.mouseClick(page.file_choice, Qt.MouseButton.LeftButton)
        menu = page.file_choice.dropMenu
        self.assertIsNotNone(menu)
        self.assertTrue(wait_until(menu.isVisible))
        return menu.view

    def click_result(self, page, view, row, expected):
        self.assertTrue(view.isVisible())
        pos = view.visualItemRect(view.item(row)).center()
        self.assertTrue(view.viewport().rect().contains(pos))
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        APP.processEvents()
        self.assertEqual(page.file_choice.currentData(), expected.key)
        self.assertIs(page.player.transcript, expected)
        self.assertEqual(page.table.item(0, 2).text(), expected.lines[0].text)

    def begin_edit(self, page, text):
        table = page.table
        pos = table.visualItemRect(table.item(0, 2)).center()
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        QTest.mouseDClick(table.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        editor = table.indexWidget(table.currentIndex())
        self.assertIsInstance(editor, QLineEdit)
        editor.setText(text)

    def edit_and_export(self, page, result, text, filename):
        self.begin_edit(page, text)
        QTest.mouseClick(page.export_current, Qt.MouseButton.LeftButton)
        APP.processEvents()
        self.assertEqual(result.lines[0].text, text)
        self.assertEqual(page.table.item(0, 2).text(), text)
        self.assertIn(text, Path(self.folder.name, filename).read_text("utf-8"))

    def test_open_menu_keeps_original_key_when_another_file_changes_its_label(self):
        page = self.show_results()
        original = Transcript("one/talk.mkv", "en", 1, [SubtitleLine(0, 1, "Original")], 2)
        current = Transcript("intro.mkv", "en", 1, [SubtitleLine(0, 1, "Intro")])
        incoming = Transcript("two/talk.mkv", "en", 1, [SubtitleLine(0, 1, "Other")], 2)
        page.add_transcript(original)
        page.add_transcript(current)
        view = self.open_menu(page)
        label = view.item(0).text()
        page.add_transcript(incoming)
        self.assertEqual(page.file_choice.currentData(), current.key)
        self.assertNotEqual(page.file_choice.itemText(0), label)
        self.click_result(page, view, 0, original)
        self.edit_and_export(page, original, "First correction", "talk_track-2.srt")
        self.assertEqual(incoming.lines[0].text, "Other")
        self.assertEqual(current.lines[0].text, "Intro")
        self.assertEqual(len(list(Path(self.folder.name).glob("*.srt"))), 1)

    def test_version_like_filename_and_actual_version_are_independent_menu_actions(self):
        page = self.show_results()
        original = Transcript("talk.mkv", "en", 1, [SubtitleLine(0, 1, "Original")])
        named = Transcript("Version 2 · talk.mkv", "en", 1, [SubtitleLine(0, 1, "Named")])
        latest = Transcript("talk.mkv", "en", 1, [SubtitleLine(0, 1, "Latest")])
        page.add_transcript(original)
        page.table.item(0, 2).setText("Keep me")
        page.add_transcript(named)
        page.add_transcript(latest)
        self.assertEqual(latest.version, 2)
        view = self.open_menu(page)
        self.assertNotEqual(view.item(1).text(), view.item(2).text())
        self.click_result(page, view, 1, named)
        self.edit_and_export(page, named, "File edit", "Version 2 · talk.srt")
        self.click_result(page, self.open_menu(page), 2, latest)
        self.edit_and_export(page, latest, "Version edit", "talk_v2.srt")
        self.assertEqual(original.lines[0].text, "Keep me")
        self.assertEqual(named.lines[0].text, "File edit")
        self.assertFalse(Path(self.folder.name, "talk.srt").exists())

    def test_localized_elided_menu_uses_the_clicked_key(self):
        set_language("zh_TW")
        page = self.show_results()
        directory = "a" * 100
        first, second = [Transcript(f"{directory}/{part}/talk.mkv", "en", 1,
                                    [SubtitleLine(0, 1, part)], 3) for part in ("one", "two")]
        page.add_transcript(first)
        page.add_transcript(second)
        view = self.open_menu(page)
        self.assertNotEqual(view.item(0).text(), view.item(1).text())
        self.assertIn(tr("transcribe.track", number=3), view.item(1).text())
        self.click_result(page, view, 0, first)
        self.edit_and_export(page, first, "Correction", "talk_track-3.srt")
        self.assertEqual(second.lines[0].text, "two")

    def test_switch_commits_open_editor_before_changing_the_result(self):
        page = self.show_results()
        first, second = [Transcript("talk.mkv", "en", 1, [SubtitleLine(0, 1, str(n))], n) for n in (2, 3)]
        page.add_transcript(first)
        page.add_transcript(second)
        self.begin_edit(page, "Track three correction")
        view = self.open_menu(page)
        # A stale label can even resolve to another valid index. Only the action's key counts.
        with mock.patch.object(page.file_choice, "findText", return_value=1):
            self.click_result(page, view, 0, first)
        self.assertEqual(second.lines[0].text, "Track three correction")
        self.assertEqual(first.lines[0].text, "2")
        page.file_choice.setCurrentIndex(-1)
        self.assertEqual(page.file_choice.currentData(), first.key)
        self.begin_edit(page, "Track two correction")
        QTest.mouseClick(page.export_all, Qt.MouseButton.LeftButton)
        for n, value in ((2, "Track two correction"), (3, "Track three correction")):
            self.assertIn(value, Path(self.folder.name, f"talk_track-{n}.srt").read_text("utf-8"))

    def test_review_and_export_fit_with_navigation_open(self):
        page = self.window.results_page
        self.window.show()
        self.window.navigationInterface.expand(useAni=False)
        self.window.switchTo(page)
        page.add_transcript(Transcript("example.mkv", "en", 3000, [SubtitleLine(2950, 2952, "Test")], 3))
        # Wait for the page transition to finish before measuring window coordinates.
        self.assertTrue(wait_until(lambda: page.isVisible() and page.y() == 0))
        self.assertEqual((self.window.width(), self.window.height()), (1100, 820))
        self.assertEqual(page.horizontalScrollBar().maximum(), 0)
        self.assertEqual(page.verticalScrollBar().maximum(), 0)
        for widget in (page.player.slider, page.player.speed, page.table, page.export_all, page.file_names):
            self.assertTrue(widget.isVisible())
            self.assertTrue(self.window.rect().contains(widget.mapTo(self.window, widget.rect().bottomRight())))
        self.assertIsNone(page.player._job)
        self.assertIsNone(page.player._player)

    def test_recordings_with_the_same_name_get_distinct_entries(self):
        first, second = os.path.join("day1", "talk.wav"), os.path.join("day2", "talk.wav")
        for path in (first, os.path.join("day1", "intro.wav"), second):
            self.window.results_page.add_transcript(Transcript(path, "en", 1.0, [SubtitleLine(0.0, 1.0, path)]))
        choice = self.window.results_page.file_choice
        self.assertEqual([choice.itemText(i) for i in range(choice.count())],
                         ["Track 1 · " + name for name in (first, "intro.wav", second)])
        choice.setCurrentIndex(choice.findText("Track 1 · " + second))
        self.assertEqual(choice.currentData(), (second, 1, 1))


class ExportDialogTest(WindowTestCase):
    def test_dialog_fits_and_validates_in_all_languages(self):
        self.window.show()
        self.window.navigationInterface.expand(useAni=False)
        page = self.window.results_page
        self.window.switchTo(page)
        self.assertTrue(wait_until(lambda: page.isVisible() and page.y() == 0))
        for language in UI_LANGUAGES:
            set_language(language)
            dialog = ExportNameDialog(self.window, [], None, page.export_options())
            dialog.show()
            APP.processEvents()
            self.assertEqual(dialog.preview.toPlainText(), "example.srt")
            for control in (dialog.pattern, dialog.preview, dialog.reset, dialog.yesButton, dialog.cancelButton):
                self.assertTrue(control.isVisible())
                for point in (control.rect().topLeft(), control.rect().bottomRight()):
                    self.assertTrue(self.window.rect().contains(control.mapTo(self.window, point)))
            for name in ("{path}", "", "CON", "../file", "x" * 400):
                dialog.pattern.setText(name)
                self.assertFalse(dialog.yesButton.isEnabled())
                self.assertTrue(dialog.preview.toPlainText())
            dialog.reset.click()
            next(b for b in dialog.findChildren(QPushButton) if b.text() == "{source}").click()
            self.assertEqual(dialog.pattern.text(), "{source}")
            self.assertTrue(dialog.yesButton.isEnabled())
            dialog.close()
            dialog.deleteLater()

    def change_pattern(self, pattern, *, cancel=False):
        previews = []

        def edit(dialog):
            if pattern is None:
                dialog.reset.click()
            else:
                dialog.pattern.setText(pattern)
            previews.append(dialog.preview.toPlainText())
            if cancel or not dialog.yesButton.isEnabled():
                dialog.cancelButton.click()
            else:
                dialog.yesButton.click()

        original = ExportNameDialog.exec

        def interact(dialog):
            QTimer.singleShot(250, lambda: edit(dialog))
            return original(dialog)

        with mock.patch.object(ExportNameDialog, "exec", interact):
            self.window.results_page.file_names.click()
        return previews[0]

    def test_preview_persistence_old_settings_cancel_and_reset(self):
        self.window.show()
        page = self.window.results_page
        path = self.window.settings_file
        sidecar = Path(path).with_name("export-names.json")
        self.assertFalse(sidecar.exists())
        for track in (1, 2):
            page.add_transcript(Transcript("talk.wav", "en", 1, [], track))
        page.format_boxes["txt"].setChecked(True)
        self.assertEqual(self.change_pattern("{source}"), "talk (2).srt\ntalk (2).txt")
        self.assertEqual(page.suggested_basename(page.all_transcripts()[1]), "talk (2)")
        self.assertEqual(self.change_pattern("other", cancel=True), "other (2).srt\nother (2).txt")
        self.window.close()
        save_settings(AppSettings(), path)
        self.assertNotIn("{source}", Path(path).read_text("utf-8"))
        self.window = MainWindow(load_settings(path), path)
        self.window.show()
        page = self.window.results_page
        self.assertEqual(page.name_template, "{source}")
        page.add_transcript(Transcript("talk.wav", "en", 1, [], 2))
        self.assertEqual(self.change_pattern(None), "talk_track-2.srt")
        self.assertIsNone(page.name_template)
        self.assertNotIn("{source}", sidecar.read_text("utf-8"))

    def test_overwrite_prompt_lists_every_path_and_can_be_cancelled(self):
        self.window.show()
        paths = [str(Path(self.folder.name, str(index), "same.srt")) for index in range(12)]
        shown = []

        def cancel(dialog):
            shown.extend(dialog.findChild(QPlainTextEdit).toPlainText().splitlines())
            dialog.cancelButton.click()

        from qfluentwidgets import MessageBox
        original = MessageBox.exec

        def interact(dialog):
            QTimer.singleShot(250, lambda: cancel(dialog))
            return original(dialog)

        with mock.patch.object(MessageBox, "exec", interact):
            self.assertFalse(self.window._may_replace(paths))
        self.assertEqual(shown, paths)

    def test_same_size_edit_with_restored_mtime_aborts_until_confirmed_again(self):
        page = self.window.results_page
        page.output_dir.set_folder(self.folder.name)
        page.add_transcript(Transcript("talk.wav", "de", 1, [SubtitleLine(0, 1, "replacement")]))
        page.format_boxes["txt"].setChecked(True)
        first, second = Path(self.folder.name, "talk.srt"), Path(self.folder.name, "talk.txt")
        first.write_bytes(b"keep")
        prefix = b"x" * 131072  # Change only the last block.
        second.write_bytes(prefix + b"A")
        before = second.stat()

        def confirm(paths):
            second.write_bytes(prefix + b"B")
            os.utime(second, ns=(before.st_atime_ns, before.st_mtime_ns))
            return True

        with mock.patch.object(self.window, "_may_replace", side_effect=confirm) as prompt, \
                mock.patch.object(self.window, "_notify_error") as notify:
            page.export_all.click()
            prompt.assert_called_once_with([str(first), str(second)])
            notify.assert_called_once_with(tr("names.changed"), title=tr("names.title"))
        self.assertEqual(second.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(second.stat().st_size, before.st_size)
        self.assertEqual(first.read_bytes(), b"keep")
        self.assertEqual(second.read_bytes(), prefix + b"B")
        with mock.patch.object(self.window, "_may_replace", return_value=True) as prompt:
            page.export_all.click()
            prompt.assert_called_once_with([str(first), str(second)])
        self.assertIn(b"replacement", first.read_bytes())
        self.assertEqual(second.read_bytes(), b"replacement\n")

    def test_preview_never_reads_existing_file_contents(self):
        page = self.window.results_page
        page.output_dir.set_folder(self.folder.name)
        result = Transcript("talk.wav", "de", 1, [])
        page.add_transcript(result)
        for stem in ("talk", "talk-1"):
            Path(self.folder.name, stem + ".srt").write_bytes(b"existing")
        with mock.patch("cohere_asr.subtitle_writers.open", side_effect=OSError("Unexpected read")) as read:
            dialog = ExportNameDialog(self.window, [result], result.key, page.export_options())
            self.assertEqual(dialog.preview.toPlainText(), "talk.srt")
            dialog.pattern.setText("{source}-{track}")
            self.assertEqual(dialog.preview.toPlainText(), "talk-1.srt")
            dialog.reset.click()
            read.assert_not_called()
            dialog.deleteLater()

    def test_new_target_during_confirmation_aborts_before_writing(self):
        page = self.window.results_page
        page.output_dir.set_folder(self.folder.name)
        page.add_transcript(Transcript("talk.wav", "de", 1, []))
        page.format_boxes["txt"].setChecked(True)
        first, second = Path(self.folder.name, "talk.srt"), Path(self.folder.name, "talk.txt")
        first.write_bytes(b"original")

        def confirm(paths):
            second.write_bytes(b"late")
            return True

        with mock.patch.object(self.window, "_may_replace", side_effect=confirm) as prompt, \
                mock.patch.object(self.window, "_notify_error") as notify:
            page.export_all.click()
            prompt.assert_called_once_with([str(first)])
            notify.assert_called_once_with(tr("names.changed"), title=tr("names.title"))
        self.assertEqual(first.read_bytes(), b"original")
        self.assertEqual(second.read_bytes(), b"late")

    @unittest.skipUnless(os.name == "nt", "Windows path limit")
    def test_preview_includes_folder_extension_and_collision_suffix(self):
        page = self.window.results_page
        page.output_dir.set_folder(self.folder.name)
        for track in (1, 2):
            page.add_transcript(Transcript("talk.wav", "de", 1, [], track))
        dialog = ExportNameDialog(self.window, page.all_transcripts(), ("talk.wav", 2, 1), page.export_options())
        room = 259 - len(str(Path(self.folder.name, " (2).srt")).encode("utf-16-le")) // 2
        dialog.pattern.setText("X" * room)
        self.assertTrue(dialog.yesButton.isEnabled())
        dialog.pattern.setText("X" * (room + 1))
        self.assertFalse(dialog.yesButton.isEnabled())
        self.assertEqual(dialog.preview.toPlainText(), tr("names.path_length"))
        dialog.deleteLater()

    def test_confirm_exact_targets_before_writing_anything(self):
        page = self.window.results_page
        page.name_template = "{profile}-v{version}"
        page.output_dir.set_folder(self.folder.name)
        for track in (1, 2, 2):
            page.add_transcript(Transcript("talk.wav", "de", 1, [SubtitleLine(0, 1, "a")], track))
            page.table.item(0, 2).setText(f"edit {track}")
        expected = [str(Path(self.folder.name, f"manual-v{n}.srt")) for n in ("1", "1 (2)", "2")]
        for path in expected[:2]:
            Path(path).write_bytes(b"old")
        with mock.patch.object(self.window, "_may_replace", return_value=False) as confirm:
            page.export_all.click()
            confirm.assert_called_once_with(expected[:2])
            self.assertFalse(Path(expected[2]).exists())
            select_by_data(page.file_choice, ("talk.wav", 2, 1))
            page.export_current.click()
            confirm.assert_called_with(expected[1:2])
            self.assertEqual(Path(expected[1]).read_bytes(), b"old")
            confirm.return_value = True
            page.export_current.click()
            self.assertIn(b"edit 2", Path(expected[1]).read_bytes())
            self.assertEqual(Path(expected[0]).read_bytes(), b"old")


class ResultsEditTest(WindowTestCase):
    def test_a_start_after_the_end_is_rejected(self):
        line = SubtitleLine(1.0, 2.0, "hello")
        self.window.results_page.add_transcript(Transcript("talk.wav", "en", 3.0, [line]))
        self.window.results_page.table.item(0, 0).setText("0:00:09.000")
        self.assertEqual(line.start, 1.0)
        self.assertEqual(self.window.results_page.table.item(0, 0).text(), "0:00:01.000")

    def test_the_word_timing_switch_exports_word_timed_files(self):
        self.window.results_page.word_timing.setChecked(True)
        self.assertIs(self.window.results_page.export_options().renderers, WORD_TIMED_RENDERERS)


class ChineseInterfaceTest(WindowTestCase):
    ui_language = "zh_TW"

    def test_switch_labels_are_translated(self):
        switch = self.window.transcribe_page.use_voice_detection
        self.assertEqual((switch.onText, switch.offText), ("開", "關"))


class WidgetTranslationTest(unittest.TestCase):
    def test_the_navigation_tooltips_follow_the_interface_language(self):
        from cohere_gui.widget_translations import install_widget_translators
        set_language("zh_TW")
        translators = install_widget_translators(APP, "zh_TW")
        folder = tempfile.TemporaryDirectory()
        try:
            window = MainWindow(AppSettings(), os.path.join(folder.name, "settings.json"))
            self.assertEqual(window.navigationInterface.panel.menuButton.toolTip(), "打開導航")
            window.close()
        finally:
            for translator in translators:
                APP.removeTranslator(translator)
            set_language("en")
            folder.cleanup()


if __name__ == "__main__":
    unittest.main()
