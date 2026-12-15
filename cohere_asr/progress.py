# coding:utf-8
"""What a transcription run reports while it works through its files."""

from enum import Enum
from typing import Protocol

from .transcript import Transcript


class Stage(Enum):
    READING_AUDIO = "reading_audio"
    FINDING_SPEECH = "finding_speech"
    TRANSCRIBING = "transcribing"


class TranscriptionEvents(Protocol):
    """Indices identify (file, track) pairs in TranscriptionRequest.jobs order."""

    def file_started(self, index: int, path: str) -> None: ...

    def stage_progress(self, index: int, stage: Stage, fraction: float) -> None: ...

    def file_done(self, index: int, transcript: Transcript) -> None: ...

    def file_failed(self, index: int, path: str, error: Exception) -> None: ...

    def cancel_requested(self) -> bool: ...
