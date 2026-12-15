# coding:utf-8
"""The main window: wires the pages to the model and the background workers."""

import logging
import os
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import List, Optional

from PySide6.QtCore import Qt
from qfluentwidgets import (FluentIcon, FluentWindow, InfoBar, InfoBarPosition, MessageBox, NavigationItemPosition,
                            PlainTextEdit)

from cohere_asr.model_files import local_model_dir
from cohere_asr.export_names import InvalidExportName, check_export_stem
from cohere_asr.subtitle_writers import plan_subtitles, replacements, write_planned
from cohere_asr.transcriber import CohereTranscriber, LoadOptions
from cohere_asr.request import TranscriptionRequest
from cohere_asr.transcript import Transcript

from .app_icon import app_icon
from .export_dialog import ExportNameDialog
from .gemini_dialog import GeminiDialog
from .i18n import tr
from .model_page import ModelPage
from .model_session import ModelSession
from .profile_bar import ProfileBar
from .results_page import ResultsPage
from .settings import AppSettings, load_name_template, save_name_template, save_settings
from .settings_page import SettingsPage
from .time_text import format_duration
from .transcribe_page import TranscribePage
from .workers import TranscribeWorker


@dataclass(frozen=True)
class PendingBatch:
    paths: List[str]
    request: TranscriptionRequest
    profile_name: str
    start_date: str


log = logging.getLogger(__name__)


class MainWindow(FluentWindow):
    def __init__(self, settings: AppSettings, settings_file: str):
        super().__init__()
        self.settings = settings
        self.settings_file = settings_file
        self.model = ModelSession(self)
        self.transcribe_worker: Optional[TranscribeWorker] = None
        self.pending_batch: Optional[PendingBatch] = None  # Start was pressed before the model was loaded
        self.running_batch: Optional[PendingBatch] = None
        self.finished_count = 0
        self.failed_count = 0

        self.model_page = ModelPage(self)
        self.transcribe_page = TranscribePage(self)
        self.results_page = ResultsPage(self)
        self.results_page.name_template = load_name_template(settings_file)
        self.settings_page = SettingsPage(settings_file, self)
        self.pages = (self.model_page, self.transcribe_page, self.results_page, self.settings_page)
        self._add_navigation()
        self._connect_signals()
        for page in self.pages:
            page.apply_settings(settings)
        self.profile_bar = ProfileBar(self.model_page, self.transcribe_page, settings)
        self.transcribe_page.column.insertWidget(1, self.profile_bar)

        self.setWindowTitle(tr("app.title"))
        # The Fluent title bar shows only an icon set on the window, not the application's.
        self.setWindowIcon(app_icon())
        self.resize(1100, 820)
        self.setAcceptDrops(True)

    def _add_navigation(self) -> None:
        self.addSubInterface(self.transcribe_page, FluentIcon.MICROPHONE, tr("nav.transcribe"))
        self.addSubInterface(self.results_page, FluentIcon.EDIT, tr("nav.results"))
        self.addSubInterface(self.model_page, FluentIcon.ROBOT, tr("nav.model"))
        self.addSubInterface(self.settings_page, FluentIcon.SETTING, tr("nav.settings"),
                             position=NavigationItemPosition.BOTTOM)

    def _connect_signals(self) -> None:
        self.model.loaded.connect(self._on_model_loaded)
        self.model.failed.connect(self._on_model_failed)
        self.model_page.load_requested.connect(self.load_model)
        self.model_page.unload_requested.connect(self.unload_model)
        self.transcribe_page.start_requested.connect(self.start_transcription)
        self.transcribe_page.cancel_requested.connect(self.cancel_transcription)
        self.results_page.export_requested.connect(self.export)
        self.results_page.gemini_requested.connect(self._prepare_gemini)
        self.results_page.file_names.clicked.connect(self._configure_names)
        self.results_page.invalid_time.connect(lambda text: self._notify_error(tr("results.bad_time", value=text)))

    # --- model ------------------------------------------------------------------------------------

    def _lock_controls(self) -> None:
        self.profile_bar.setEnabled(False)
        self.model_page.lock_controls()

    def _unlock_controls(self) -> None:
        self.model_page.unlock_controls()
        self.profile_bar.setEnabled(True)

    def load_model(self) -> bool:
        """Start loading the chosen model, unless a load is already running; False if the choice is invalid."""
        if self.model.is_loading():
            return True
        problem = self.model_page.selection_problem()
        if problem:
            self._notify_error(problem)
            return False
        self._lock_controls()
        self.model_page.show_status(tr("model.status.loading"))
        self.model.load(self._chosen_load_options())
        return True

    def _chosen_load_options(self) -> LoadOptions:
        return self.model_page.load_options(cache_dir=self.settings_page.cache_folder())

    def unload_model(self) -> None:
        if self.transcribe_worker is None and not self.model.is_loading():
            self.model.release()
            self.model_page.show_status(tr("model.status.none"))

    def _on_model_loaded(self, transcriber: CohereTranscriber) -> None:
        self._unlock_controls()
        self.model_page.show_status(tr("model.status.loaded", model=os.path.basename(self.model_page.selected_model()),
                                       device=transcriber.device.type.upper(),
                                       precision=str(transcriber.dtype).replace("torch.", "")))
        self._notify_success(tr("model.loaded"))
        if self.pending_batch is not None:
            batch, self.pending_batch = self.pending_batch, None
            self._run_worker(batch)

    def _on_model_failed(self, error: str) -> None:
        log.error("model load failed: %s", error)
        self._unlock_controls()
        self.model_page.show_status(tr("model.status.none"))
        if self.pending_batch is not None:
            self.pending_batch = None
            self.transcribe_page.stop_running()
            self.transcribe_page.show_current_file("")
        self._notify_error(error, title=tr("model.load_failed"))

    # --- transcription ----------------------------------------------------------------------------

    def start_transcription(self) -> None:
        paths = self.transcribe_page.paths()
        if not paths:
            self._notify_error(tr("transcribe.no_files"))
            return
        # The files and options are fixed now, so edits made while the model loads do not change this batch.
        batch = PendingBatch(paths, self.transcribe_page.request(), self.settings.active_profile,
                             date.today().isoformat())
        options = self._chosen_load_options()
        if self.model.has_loaded(options):
            try:
                local_model_dir(options.model, options.cache_dir)
            except (OSError, ValueError):
                self._notify_error(tr("model.unavailable"))
                return
            self.transcribe_page.start_running()
            self._run_worker(batch)
            return
        # Loading first (or reloading after the model, device or precision changed) is what the
        # user expects from Start; the batch then begins by itself.
        if self.load_model():
            self.pending_batch = batch
            self.transcribe_page.start_running()
            self.transcribe_page.show_current_file(tr("model.status.loading"))

    def cancel_transcription(self) -> None:
        if self.transcribe_worker is not None:
            self.transcribe_worker.cancel()
        elif self.pending_batch is not None:
            # The model keeps loading, but no batch starts when it is ready.
            self.pending_batch = None
            self.transcribe_page.stop_running()
            self._show_batch_cancelled()

    def _run_worker(self, batch: PendingBatch) -> None:
        self.running_batch = batch
        paths = batch.paths
        self.finished_count = self.failed_count = 0
        self.batch_started = time.monotonic()
        self._lock_controls()
        worker = TranscribeWorker(self.model.transcriber, paths, batch.request, self)
        names = Counter(os.path.basename(path) for path in paths)
        self.track_labels = {
            (path, track): f"{tr('transcribe.track', number=track)} · "
                           f"{path if names[os.path.basename(path)] > 1 else os.path.basename(path)}"
            for path, track in worker.jobs
        }
        worker.active_track.connect(self._show_active_track)
        worker.progress.connect(self.transcribe_page.show_progress)
        worker.file_done.connect(self._on_file_done)
        worker.file_failed.connect(self._on_file_failed)
        worker.batch_done.connect(self._on_batch_done)
        worker.batch_cancelled.connect(self._on_batch_cancelled)
        worker.finished.connect(worker.deleteLater)
        self.transcribe_worker = worker
        worker.start()

    def _show_active_track(self, index: int) -> None:
        jobs = self.transcribe_worker.jobs
        self.transcribe_page.show_current_file(tr("transcribe.file_progress", index=index + 1,
                                                  total=len(jobs), name=self.track_labels[jobs[index]]))

    def _on_file_done(self, transcript: Transcript) -> None:
        self.finished_count += 1
        transcript.profile_name = self.running_batch.profile_name
        transcript.start_date = self.running_batch.start_date
        self.results_page.add_transcript(transcript)
        name = self.track_labels[transcript.source_path, transcript.audio_track]
        self.transcribe_page.add_log_line(tr("transcribe.file_done", name=name,
                                             length=format_duration(transcript.duration), lines=len(transcript.lines)))

    def _on_file_failed(self, index: int, error: str) -> None:
        name = self.track_labels[self.transcribe_worker.jobs[index]] if index >= 0 else tr("transcribe.title")
        log.error("transcription failed for job %d", index + 1)
        self.failed_count += 1
        self.transcribe_page.add_log_line(tr("transcribe.file_failed", name=name, error=error))

    def _on_batch_done(self) -> None:
        self._end_batch()
        self.transcribe_page.show_current_file("")
        self.transcribe_page.show_finished()
        # Files share GPU batches, so their times overlap; only the batch's total time means something.
        summary = tr("transcribe.finished_detail", done=self.finished_count, failed=self.failed_count,
                     time=format_duration(time.monotonic() - self.batch_started))
        self.transcribe_page.add_log_line(summary)
        if self.failed_count:
            self._notify_error(summary, title=tr("transcribe.finished"))
        else:
            self._notify_success(summary, title=tr("transcribe.finished"))
        if self.finished_count:
            self.switchTo(self.results_page)

    def _on_batch_cancelled(self) -> None:
        self._end_batch()
        self._show_batch_cancelled()

    def _end_batch(self) -> None:
        self.running_batch = None
        self.transcribe_worker = None
        self._unlock_controls()
        self.transcribe_page.stop_running()

    def _show_batch_cancelled(self) -> None:
        self.transcribe_page.show_current_file(tr("transcribe.cancelled"))

    # --- export -----------------------------------------------------------------------------------

    def _prepare_gemini(self, result: Transcript) -> None:
        page = self.results_page
        if not any(line.text.strip() for line in result.lines):
            self._notify_error(tr("gemini.empty"))
            return
        try:
            folder = page.output_dir.folder() or os.path.dirname(os.path.abspath(result.source_path))
            stem = page.suggested_basename(result) + "_gemini"
            check_export_stem(folder, stem)
        except InvalidExportName as error:
            self._notify_error(tr(f"names.{error}"), title=tr("names.title"))
            return
        except OSError:
            self._notify_error(tr("names.inaccessible"))
            return
        path = os.path.join(folder, stem + ".txt")
        dialog = GeminiDialog(self, result, path, self.settings_file, self._may_replace)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def _configure_names(self) -> None:
        page = self.results_page
        dialog = ExportNameDialog(self, page.all_transcripts(), page.file_choice.currentData(), page.export_options())
        try:
            if dialog.exec() and dialog.yesButton.isEnabled() and dialog.template != page.name_template:
                save_name_template(self.settings_file, dialog.template)
                page.name_template = dialog.template
        except OSError:
            self._notify_error(tr("names.save_failed"))
        finally:
            dialog.deleteLater()

    def export(self, transcripts: List[Transcript]) -> None:
        options = self.results_page.export_options()
        if not options.formats:
            self._notify_error(tr("results.no_format"))
            return
        # Output names are given out over every result, so exporting one file alone picks the same
        # name ("talk (2)") as exporting all of them, and never another recording's file.
        everything = self.results_page.all_transcripts()
        try:
            plan = plan_subtitles(transcripts, options, everything)
            if not self._may_replace(replacements(plan)):
                return
            written = write_planned(plan, options)
        except InvalidExportName as error:
            self._notify_error(tr(f"names.{error}"), title=tr("names.title"))
            return
        except OSError as error:
            log.error("export failed: %s", type(error).__name__)
            self._notify_error(str(error), title=tr("results.export_failed"))
            return
        self._notify_success("\n".join(written), title=tr("results.exported", count=len(written)))

    def _may_replace(self, existing: List[str]) -> bool:
        """Ask before an export replaces files, which may hold the user's own corrections."""
        if not existing:
            return True
        title = tr("results.replace_title", count=len(existing))
        question = MessageBox(title, "", self)
        question.contentLabel.hide()
        paths = PlainTextEdit()
        paths.setAccessibleName(title)
        paths.setReadOnly(True)
        paths.setFixedSize(560, min(260, 72 + 24 * len(existing)))
        paths.setPlainText("\n".join(existing))
        question.textLayout.addWidget(paths)
        question.cancelButton.setFocus()
        confirmed = bool(question.exec())
        question.deleteLater()
        return confirmed

    # --- window -----------------------------------------------------------------------------------

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.transcribe_page.add_paths([url.toLocalFile() for url in event.mimeData().urls()])
        self.switchTo(self.transcribe_page)

    def closeEvent(self, event) -> None:
        self.results_page.player.stop()
        for page in self.pages:
            page.store_settings(self.settings)
        save_settings(self.settings, self.settings_file)
        if self.transcribe_worker is not None or self.model.is_loading():
            # Model loading and CPU batches can take minutes to stop. Waiting would freeze the window.
            self.end_process_now()
        super().closeEvent(event)

    @staticmethod
    def end_process_now() -> None:
        logging.shutdown()
        os._exit(0)

    def _notify_success(self, content: str, title: str = "") -> None:
        InfoBar.success(title, content, duration=4000, position=InfoBarPosition.TOP_RIGHT, parent=self)

    def _notify_error(self, content: str, title: str = "") -> None:
        InfoBar.error(title or tr("common.error"), content, duration=-1, position=InfoBarPosition.TOP_RIGHT,
                      parent=self, orient=Qt.Orientation.Vertical)
