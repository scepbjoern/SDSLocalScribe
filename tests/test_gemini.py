"""Exercise the manual export offscreen with synthetic edits and a fake clipboard."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit
from qfluentwidgets import MessageBox

from cohere_asr.transcript import SubtitleLine, Transcript
from cohere_gui.gemini_dialog import GeminiDialog
from cohere_gui.i18n import UI_LANGUAGES, set_language, tr
from cohere_gui.main_window import MainWindow
from cohere_gui.profile_bar import ProfileNameDialog
from cohere_gui.prompt_resources import STANDARD_PROMPTS
from cohere_gui.settings import AppSettings, LanguageProfile, load_prompts, save_settings
from cohere_gui.widgets import select_by_data

APP = QApplication.instance() or QApplication([])


class ManualExportTest(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.addCleanup(set_language, "en")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.settings = str(self.root / "settings.json")
        self.store = self.root / "prompt-templates.json"
        self.source = str(self.root / "sample.mkv")
        self.result = Transcript(self.source, "de", 8, [SubtitleLine(2, 4, "one"), SubtitleLine(5, 7, "two")],
                                 audio_track=3, profile_name="Übung")
        self.clipboard = self.guard("cohere_gui.gemini_dialog.QApplication.clipboard")
        self.browser = self.guard("webbrowser.open")
        self.urls = self.guard("PySide6.QtGui.QDesktopServices.openUrl")
        self.network = self.guard("socket.socket.connect")
        self.picker = self.guard("cohere_gui.gemini_dialog.QFileDialog.getSaveFileName")
        self.picker.return_value = ("", "")
        self.window = MainWindow(AppSettings(profiles={"Other": LanguageProfile()}), self.settings)
        self.addCleanup(self.window.close)
        self.page = self.window.results_page
        self.page.add_transcript(self.result)
        self.window.show()
        self.window.navigationInterface.expand(useAni=False)
        self.window.switchTo(self.page)
        QTest.qWait(300)

    def guard(self, method):
        guard = patch(method)
        self.addCleanup(guard.stop)
        return guard.start()

    def tearDown(self):
        self.network.assert_not_called()
        self.browser.assert_not_called()
        self.urls.assert_not_called()
        self.clipboard.assert_not_called()
        self.assertIsNone(self.page.player._player)

    def open_dialog(self):
        opened = []
        with patch.object(GeminiDialog, "exec", lambda dialog: opened.append(dialog)):
            self.page.gemini.click()
        return opened[0]

    def edit(self, column, value):
        table = self.page.table
        item = table.item(0, column)
        table.setCurrentItem(item)
        table.editItem(item)
        editor = table.indexWidget(table.currentIndex())
        self.assertIsInstance(editor, QLineEdit)
        editor.setText(value)

    def test_live_edits_track_version_profile_and_utf8(self):
        page = self.page
        page.name_template = "{profile}_T{track}_v{version}"
        page.table.item(0, 2).setText("old")
        current = Transcript(self.source, "de", 8, [SubtitleLine(2, 4, "first"), SubtitleLine(5, 7, "second")],
                             audio_track=3, profile_name="Übung")
        page.add_transcript(current)
        page.add_transcript(Transcript(self.source, "de", 4, [SubtitleLine(0, 1, "other")]))
        select_by_data(page.file_choice, current.key)
        self.window.profile_bar.choice.setCurrentIndex(0)
        self.assertEqual(self.window.settings.active_profile, "Other")
        page.table.item(1, 2).setText("  ")
        page.table.item(0, 0).setText("0:02.125")
        self.edit(2, "Grüsse ÄÖÜ")
        self.assertTrue(self.open_dialog().preview.toPlainText().endswith("\nGrüsse ÄÖÜ\n"))
        self.edit(1, "0:03.75")
        dialog = self.open_dialog()
        self.assertEqual(Path(dialog.suggested_path), self.root / "Übung_T3_v2_gemini.txt")
        dialog.prompt.setPlainText("Überblick")
        dialog.timestamps.click()
        expected = "## Prompt\nÜberblick\n\n## Transcript\n[0:00:02.125 – 0:00:03.750] Grüsse ÄÖÜ\n"
        self.assertTrue(dialog.preview.toPlainText() == expected)
        page.file_choice.setCurrentIndex(0)
        self.picker.return_value = (str(self.root / "chosen"), "")
        dialog.save.click()
        self.assertTrue((self.root / "chosen.txt").read_bytes() == expected.encode("utf-8"))
        self.assertFalse(self.store.exists())
        self.assertFalse((self.root / "Übung_T3_v2.txt").exists())

    def test_results_arriving_inside_dialog_do_not_replace_selection(self):
        observed = []

        def arrive(dialog):
            self.page.add_transcript(Transcript(self.source, "de", 1, [], 3))
            self.page.add_transcript(Transcript(self.source, "de", 1, [], 2))
            observed.append(self.page.file_choice.currentData())
            observed.append(self.page.transcripts[self.result.key] is self.result)

        with patch.object(GeminiDialog, "exec", arrive):
            self.page.gemini.click()
        self.assertEqual(observed, [self.result.key, True])
        self.assertEqual(len(self.page.transcripts), 3)

    def test_no_transfers_or_automatic_copy(self):
        dialog = self.open_dialog()
        dialog.prompt.setPlainText(" ")
        self.assertFalse(any(b.isEnabled() for b in (dialog.save_as, dialog.save, dialog.copy)))
        dialog.prompt.setPlainText("Test")
        dialog.timestamps.click()
        self.picker.assert_not_called()
        self.clipboard.assert_not_called()
        dialog.copy.click()
        self.assertEqual(self.clipboard.call_count, 1)
        self.assertTrue(self.clipboard.return_value.setText.call_args.args == (dialog.preview.toPlainText(),))
        self.clipboard.reset_mock()
        dialog.save.click()
        self.picker.assert_called_once()
        self.assertFalse(list(self.root.iterdir()))

    def test_replace_denied_changed_and_accepted(self):
        target = self.root / "chosen.txt"
        target.write_bytes(b"keep")
        self.picker.return_value = (str(target), "")
        with patch.object(self.window, "_may_replace", return_value=False) as confirm:
            dialog = self.open_dialog()
            dialog.save.click()
            confirm.assert_called_once_with([str(target)])
            self.assertEqual(target.read_bytes(), b"keep")

            def change(paths):
                previous = target.stat()
                target.write_bytes(b"edit")
                os.utime(target, ns=(previous.st_atime_ns, previous.st_mtime_ns))
                return True

            confirm.side_effect = change
            dialog.save.click()
            self.assertEqual(dialog.status.text(), tr("names.changed"))
            self.assertEqual(target.read_bytes(), b"edit")
            confirm.side_effect = None
            confirm.return_value = True
            dialog.save.click()
            self.assertTrue(target.read_text("utf-8") == dialog.preview.toPlainText())

    def test_missing_and_empty_results(self):
        window = MainWindow(AppSettings(), self.settings)
        self.assertFalse(window.results_page.gemini.isEnabled())
        window.close()
        with patch.object(self.window, "_notify_error") as error, patch.object(GeminiDialog, "exec") as opening:
            self.result.lines.clear()
            self.page.gemini.click()
            error.assert_called_with(tr("gemini.empty"))
            opening.assert_not_called()

    def test_invalid_suggestions_allow_copy_and_separately_checked_save(self):
        self.page.add_transcript(Transcript(self.source, "de", 8, [], audio_track=2, profile_name="CON"))
        select_by_data(self.page.file_choice, self.result.key)
        for index, pattern in enumerate(("{bad}", "{profile}", "x" * 248)):
            with self.subTest(index=index):
                self.page.name_template = pattern
                dialog = self.open_dialog()
                self.assertEqual(dialog.suggested_path, "")
                dialog.copy.click()
                self.assertEqual(self.clipboard.call_count, 1)
                self.clipboard.reset_mock()
                self.picker.return_value = (str(self.root / "NUL.txt"), "")
                dialog.save.click()
                self.assertEqual(dialog.status.text(), tr("names.reserved"))
                self.assertEqual(self.picker.call_args.args[2], "")
                target = self.root / f"safe-{index}.txt"
                self.picker.return_value = (str(target), "")
                dialog.save.click()
                self.assertTrue(target.read_bytes() == dialog.package.encode("utf-8"))

    @unittest.skipUnless(os.name == "nt", "Windows path length")
    def test_suffix_alone_exceeds_path_limit(self):
        room = 259 - len(str(self.root / "x.txt").encode("utf-16-le")) // 2
        self.page.name_template = "x" * (room + 1)
        self.assertEqual(self.page.suggested_basename(self.result), self.page.name_template)
        dialog = self.open_dialog()
        self.assertEqual(dialog.suggested_path, "")
        self.assertTrue(dialog.copy.isEnabled())
        self.picker.return_value = (str(self.root / (self.page.name_template + "_gemini.txt")), "")
        dialog.save.click()
        self.assertEqual(dialog.status.text(), tr("names.path_length"))
        target = self.root / "short.txt"
        self.picker.return_value = (str(target), "")
        dialog.save.click()
        self.assertTrue(target.is_file())

    def test_unicode_corrections_survive_preview_copy_and_file(self):
        text = "Ä\u00a0B\u2028C\u2029D\u202fÖ"
        self.page.table.item(0, 2).setText(text)
        self.page.table.item(1, 2).setText("")
        dialog = self.open_dialog()
        with patch.object(dialog.preview, "setPlainText", wraps=dialog.preview.setPlainText) as preview:
            dialog.prompt.setPlainText("Test")
            for timed in (False, True):
                dialog.timestamps.setChecked(timed)
                prefix = "[0:00:02.000 – 0:00:04.000] " if timed else ""
                expected = f"## Prompt\nTest\n\n## Transcript\n{prefix}{text}\n"
                self.assertTrue(preview.call_args.args == (expected,))
                dialog.copy.click()
                self.assertTrue(self.clipboard.return_value.setText.call_args.args == (expected,))
                self.clipboard.reset_mock()
        target = self.root / "unicode.txt"
        self.picker.return_value = (str(target), "")
        dialog.save.click()
        self.assertTrue(target.read_bytes() == expected.encode("utf-8"))

    def test_revert_only_template_even_after_clearing_prompt(self):
        dialog = self.open_dialog()
        self.assertFalse(dialog.revert.isEnabled())
        dialog.prompt.setPlainText("Übersicht")
        with patch.object(dialog, "_ask_name", return_value="Einzige"):
            dialog.save_as.click()
        self.assertEqual(dialog.choice.count(), 6)
        stored = self.store.read_bytes()
        dialog.timestamps.click()
        before = dialog.package
        for draft in ("Entwurf", ""):
            dialog.prompt.setPlainText(draft)
            self.assertTrue(dialog.revert.isEnabled())
            dialog.revert.click()
            self.assertTrue(dialog.package == before)
            self.assertFalse(dialog.revert.isEnabled())
            self.assertFalse(dialog.update_prompt.isEnabled())
            self.assertTrue(self.store.read_bytes() == stored)

    def test_templates_are_explicit_prompt_only_and_independent_of_settings(self):
        dialog = self.open_dialog()
        dialog.prompt.setPlainText("Übersicht\nÖffnen")
        with patch.object(dialog, "_ask_name", return_value="Kürze"):
            dialog.save_as.click()
        save_settings(AppSettings(), self.settings)
        self.assertTrue(json.loads(self.store.read_text("utf-8")) == {"Kürze": "Übersicht\nÖffnen"})
        new = self.open_dialog()
        select_by_data(new.choice, "Kürze")
        self.assertTrue(new.prompt.toPlainText() == "Übersicht\nÖffnen")
        new.prompt.setPlainText("Änderung")
        with patch.object(new, "_ask_name", return_value="Neu"):
            new.rename.click()
        self.assertTrue(load_prompts(self.settings) == {"Neu": "Übersicht\nÖffnen"})
        with patch.object(new, "_confirm", return_value=False):
            new.update_prompt.click()
            new.delete.click()
        self.assertTrue(load_prompts(self.settings) == {"Neu": "Übersicht\nÖffnen"})
        with patch.object(new, "_confirm", return_value=True):
            new.update_prompt.click()
            self.assertTrue(load_prompts(self.settings) == {"Neu": "Änderung"})
            new.delete.click()
        self.assertFalse(load_prompts(self.settings))
        self.assertFalse(new.delete.isEnabled())

    def test_builtins_are_localized_and_ready_on_first_open(self):
        self.assertEqual(len(STANDARD_PROMPTS), 5)
        self.assertEqual(len(set(STANDARD_PROMPTS.values())), 5)
        for language in UI_LANGUAGES:
            set_language(language)
            dialog = self.open_dialog()
            self.assertEqual(dialog.choice.count(), 5)
            for index, (key, original) in enumerate(STANDARD_PROMPTS.items()):
                dialog.choice.setCurrentIndex(index)
                self.assertEqual(dialog.choice.itemText(index),
                                 tr("gemini.standard", name=tr(f"gemini.standard.{key}")))
                self.assertEqual(dialog.prompt.toPlainText(), original)
                self.assertIn("Schweizer Hochdeutsch", original)
                self.assertNotIn("ß", original)
                self.assertTrue(dialog.save_as.isEnabled())
                self.assertFalse(dialog.revert.isEnabled())
            self.assertFalse(self.store.exists())

    def test_builtins_coexist_with_same_name_and_save_only_edited_copy(self):
        name = tr("gemini.standard.summary")
        initial = {name: "My existing prompt", "summary": "My other prompt"}
        self.store.write_text(json.dumps(initial), encoding="utf-8")
        original_file = self.store.read_bytes()
        dialog = self.open_dialog()
        select_by_data(dialog.choice, name)
        personal_label = dialog.choice.itemText(dialog.choice.currentIndex())
        self.assertEqual(dialog.prompt.toPlainText(), initial[name])
        select_by_data(dialog.choice, ("standard", "summary"))
        self.assertNotEqual(dialog.choice.itemText(dialog.choice.currentIndex()), personal_label)
        self.assertEqual(dialog.prompt.toPlainText(), STANDARD_PROMPTS["summary"])
        dialog.prompt.setPlainText("Mein Entwurf")
        for button in (dialog.update_prompt, dialog.rename, dialog.delete):
            self.assertFalse(button.isEnabled())
            button.click()
        self.assertEqual(self.store.read_bytes(), original_file)
        self.assertTrue(dialog.revert.isEnabled())
        dialog.revert.click()
        self.assertEqual(dialog.prompt.toPlainText(), STANDARD_PROMPTS["summary"])
        dialog.prompt.appendPlainText("Offene Fragen separat aufführen.")
        expected = dialog.prompt.toPlainText()

        def name_copy(box):
            box.name.setText(name.upper())
            self.assertFalse(box.yesButton.isEnabled())
            box.name.setText("Eigene Übersicht")
            self.assertTrue(box.yesButton.isEnabled())
            return True

        with patch.object(ProfileNameDialog, "exec", name_copy):
            dialog.save_as.click()
        self.assertEqual(load_prompts(self.settings), {**initial, "Eigene Übersicht": expected})
        self.assertEqual(dialog.choice.currentData(), "Eigene Übersicht")
        saved_file = self.store.read_bytes()

        self.window.close()
        restarted = MainWindow(AppSettings(), self.settings)
        self.addCleanup(restarted.close)
        for _ in range(2):
            reopened = GeminiDialog(restarted, self.result, "", self.settings, restarted._may_replace)
            self.assertEqual(reopened.choice.count(), 8)
            select_by_data(reopened.choice, ("standard", "summary"))
            self.assertEqual(reopened.prompt.toPlainText(), STANDARD_PROMPTS["summary"])
            select_by_data(reopened.choice, "Eigene Übersicht")
            self.assertEqual(reopened.prompt.toPlainText(), expected)
            reopened.deleteLater()
        self.assertEqual(self.store.read_bytes(), saved_file)

    def test_broken_templates_and_failed_writes(self):
        dialog = self.open_dialog()
        with patch.object(dialog, "_ask_name", return_value="Test"), \
                patch("cohere_gui.gemini_dialog.save_prompts", side_effect=OSError):
            dialog.save_as.click()
        self.assertEqual(dialog.status.text(), tr("gemini.write_error"))
        self.assertFalse(dialog.prompts)
        self.store.write_bytes(b"{")
        damaged = self.open_dialog()
        self.assertIsNone(damaged.prompts)
        self.assertTrue(damaged.save.isEnabled())
        self.assertFalse(damaged.save_as.isEnabled())
        select_by_data(damaged.choice, ("standard", "cleanup"))
        self.assertEqual(damaged.prompt.toPlainText(), STANDARD_PROMPTS["cleanup"])
        self.assertEqual(self.store.read_bytes(), b"{")

    def test_nested_template_and_replacement_dialogs(self):
        path = self.root / "existing.txt"
        path.write_bytes(b"keep")
        self.picker.return_value = (str(path), "")
        shown = []

        def automate(kind, action):
            original = kind.exec

            def interact(box):
                shown.append(kind)
                QTimer.singleShot(250, lambda: action(box))
                return original(box)

            return patch.object(kind, "exec", interact)

        def name_template(box):
            box.name.setText("Übung")
            box.yesButton.click()

        def prepare(dialog):
            dialog.save_as.click()
            dialog.save.click()
            dialog.cancelButton.click()

        with automate(GeminiDialog, prepare), automate(ProfileNameDialog, name_template), \
                automate(MessageBox, lambda box: box.cancelButton.click()):
            self.page.gemini.click()
        self.assertEqual(shown, [GeminiDialog, ProfileNameDialog, MessageBox])
        self.assertEqual(list(load_prompts(self.settings)), ["Übung"])
        self.assertEqual(path.read_bytes(), b"keep")

    def test_offscreen_modal_layout_and_cancel(self):
        page = self.page
        self.assertEqual((self.window.width(), self.window.height()), (1100, 820))
        self.assertEqual((page.horizontalScrollBar().maximum(), page.verticalScrollBar().maximum()), (0, 0))
        self.assertTrue(page.gemini.isVisible())
        self.assertTrue(self.window.rect().contains(page.gemini.mapTo(self.window, page.gemini.rect().bottomRight())))
        self.assertTrue(page.open_folder.isVisible())
        self.assertTrue(self.window.rect().contains(
            page.open_folder.mapTo(self.window, page.open_folder.rect().bottomRight())))
        for language in UI_LANGUAGES:
            set_language(language)
            dialog = GeminiDialog(self.window, self.result, "test.txt", self.settings, self.window._may_replace)
            fits = []

            def check():
                for widget in (dialog.choice, dialog.delete, dialog.revert, dialog.prompt, dialog.timestamps, dialog.preview,
                               dialog.save, dialog.copy, dialog.cancelButton):
                    fits.append(widget.isVisible() and all(self.window.rect().contains(widget.mapTo(self.window, p))
                                                           for p in (widget.rect().topLeft(), widget.rect().bottomRight())))
                dialog.cancelButton.click()

            QTimer.singleShot(250, check)
            self.assertFalse(dialog.exec())
            self.assertTrue(fits and all(fits))
            dialog.deleteLater()
        self.picker.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))
