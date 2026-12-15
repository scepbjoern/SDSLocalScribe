# coding:utf-8
"""Background threads for the slow steps, so the window stays responsive."""

import logging
from typing import List

from PySide6.QtCore import QThread, Signal

from cohere_asr.audio import AudioDecodeError, AudioTrackError
from cohere_asr.model_files import LocalModelError
from cohere_asr.progress import Stage
from cohere_asr.request import TranscriptionRequest
from cohere_asr.shared_batches import Cancelled
from cohere_asr.transcriber import CohereTranscriber, LoadOptions
from cohere_asr.transcript import Transcript

from .i18n import tr
from .progress_estimate import (STAGE_SHARES_WITH_VOICE_DETECTION, STAGE_SHARES_WITHOUT_VOICE_DETECTION,
                                BatchProgress)


log = logging.getLogger(__name__)

class ModelLoadWorker(QThread):
    loaded = Signal(object)  # CohereTranscriber
    failed = Signal(str)

    def __init__(self, options: LoadOptions, parent=None):
        super().__init__(parent)
        self.options = options

    def run(self) -> None:
        try:
            self.loaded.emit(CohereTranscriber(self.options))
        except LocalModelError:
            self.failed.emit(tr("model.unavailable"))
        except (OSError, ValueError) as error:
            self.failed.emit(f"{tr('model.unavailable')}\n{error}")
        except Exception as error:  # shown to the user; the thread must not die silently
            self.failed.emit(f"{type(error).__name__}: {error}")


class TranscribeWorker(QThread):
    file_started = Signal(int, str)  # index, path
    progress = Signal(float, str, float)  # batch fraction 0..1, Stage value, seconds left (-1: not known yet)
    file_done = Signal(object)  # Transcript
    file_failed = Signal(str, str)  # path, error
    batch_done = Signal()
    batch_cancelled = Signal()

    def __init__(self, transcriber: CohereTranscriber, paths: List[str], request: TranscriptionRequest, parent=None):
        super().__init__(parent)
        self.transcriber = transcriber
        self.paths = paths
        self.request = request
        self.cancel_was_requested = False

    def cancel(self) -> None:
        self.cancel_was_requested = True

    def run(self) -> None:
        try:
            self.transcriber.transcribe_files(self.paths, self.request, _SignalEvents(self))
        except Cancelled:
            pass
        except Exception as error:  # the batch must still end, or the window stays in its running state
            log.exception("transcription batch failed")
            self.file_failed.emit("", f"{type(error).__name__}: {error}")
        self.transcriber = None  # a finished worker must not keep the model in GPU memory
        (self.batch_cancelled if self.cancel_was_requested else self.batch_done).emit()


class _SignalEvents:
    """Turns the engine's news into the worker's signals, with the batch's progress and time left."""

    def __init__(self, worker: TranscribeWorker):
        self.worker = worker
        shares = (STAGE_SHARES_WITH_VOICE_DETECTION if worker.request.voice_detection
                  else STAGE_SHARES_WITHOUT_VOICE_DETECTION)
        self.progress = BatchProgress(len(worker.paths), shares)

    def file_started(self, index: int, path: str) -> None:
        self.worker.file_started.emit(index, path)

    def stage_progress(self, index: int, stage: Stage, fraction: float) -> None:
        self._emit_progress(self.progress.update(index, stage, fraction), stage)

    def file_done(self, index: int, transcript: Transcript) -> None:
        self._emit_progress(self.progress.finish_file(index), Stage.TRANSCRIBING)
        self.worker.file_done.emit(transcript)

    def file_failed(self, index: int, path: str, error: Exception) -> None:
        self._emit_progress(self.progress.finish_file(index), Stage.TRANSCRIBING)
        if isinstance(error, AudioTrackError):
            message = (tr("transcribe.track_missing", number=error.number)
                       if error.count else tr("transcribe.no_audio"))
        elif isinstance(error, AudioDecodeError):
            message = tr("transcribe.decode_failed", number=error.number)
        else:
            message = f"{type(error).__name__}: {error}"
        self.worker.file_failed.emit(path, message)

    def cancel_requested(self) -> bool:
        return self.worker.cancel_was_requested

    def _emit_progress(self, fraction: float, stage: Stage) -> None:
        seconds_left = self.progress.seconds_left()
        self.worker.progress.emit(fraction, stage.value, -1.0 if seconds_left is None else seconds_left)
