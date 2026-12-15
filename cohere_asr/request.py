# coding:utf-8
"""What the user asks of a transcription: language, transcript style, silence skipping, Chinese script and line style."""

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping, Optional

from .chinese_script import ChineseScript
from .voice_detection import VoiceDetection
from .word_grouping import LineStyle

TRANSCRIPT_MODES = ("verbatim", "clean")


@dataclass(frozen=True)
class TranscriptionRequest:
    language: Optional[str] = None  # None: let the model detect it
    transcript_mode: str = "verbatim"
    # Off by default: the detector drops quiet and whispered speech, and the model does not make up
    # text in silence anyway. Without it, Japanese error rates fell (FLEURS long 5.8% -> 4.4%)
    # and long FLEURS files ran faster; Cohere's own
    # long-audio recipe also cuts at quiet points without a detector.
    voice_detection: Optional[VoiceDetection] = None
    chinese_script: ChineseScript = ChineseScript.AS_IS
    line_style: LineStyle = LineStyle.SPEECH
    # Batch-only overrides, keyed by source path. Profiles contain no media paths.
    audio_tracks: Mapping[str, int] = field(default_factory=dict, repr=False, hash=False)

    def __post_init__(self):
        object.__setattr__(self, "audio_tracks", MappingProxyType(dict(self.audio_tracks)))
