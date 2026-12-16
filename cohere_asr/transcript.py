# coding:utf-8
"""What a transcription produces: timed words, grouped into subtitle lines."""

from dataclasses import dataclass, field, replace
from hashlib import sha256
from typing import List, Optional, Tuple

ResultKey = Tuple[str, int, int]  # source, audio track, version within the open window


@dataclass(frozen=True)
class TimedWord:
    """One word (or, for Chinese and Japanese, one token) with its time in seconds.

    `text` starts with a space when the transcript had one before it, so
    joining words reproduces the transcript's own spacing.
    """

    start: float
    end: float
    text: str

    def with_text(self, text: str) -> "TimedWord":
        return replace(self, text=text)


@dataclass
class SubtitleLine:
    start: float
    end: float
    text: str
    words: List[TimedWord] = field(default_factory=list)


@dataclass(frozen=True)
class EchoInputs:
    """Verify both decoded tracks even if a change would cancel out in the output."""
    reference: int
    microphone_digest: bytes = field(repr=False)
    reference_digest: bytes = field(repr=False)

    @classmethod
    def capture(cls, number: int, microphone, reference):
        return cls(number, sha256(microphone).digest(), sha256(reference).digest())


@dataclass
class Transcript:
    source_path: str
    language: str
    duration: float
    lines: List[SubtitleLine]
    audio_track: int = 1  # one-based among audio streams only
    audio_digest: bytes = field(default=b"", repr=False, compare=False)  # in-memory playback check
    version: int = 1
    profile_name: str = ""
    start_date: str = ""  # local ISO date when Start was pressed
    echo_inputs: Optional[EchoInputs] = None

    @property
    def echo_reference(self) -> Optional[int]:
        return self.echo_inputs.reference if self.echo_inputs else None

    @property
    def key(self) -> ResultKey:
        return self.source_path, self.audio_track, self.version


@dataclass
class PieceTranscript:
    """The lines of one audio piece, and whether its decoding ran into the token limit instead of
    ending: the sign of a repetition loop, which leaves the rest of the piece untranscribed."""

    lines: List[SubtitleLine]
    hit_token_limit: bool = False
