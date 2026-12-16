# coding:utf-8
"""What the user asks of a transcription: language, transcript style, silence skipping, Chinese script and line style."""

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import List, Mapping, Optional, Sequence, Tuple, Union, cast

from .chinese_script import ChineseScript
from .voice_detection import VoiceDetection
from .word_grouping import LineStyle

TRANSCRIPT_MODES = ("verbatim", "clean")


@dataclass(frozen=True)
class EchoCancellation:
    """One microphone and its direct playback reference, both one-based."""
    microphone: int
    reference: int

    def __post_init__(self):
        if (any(type(n) is not int or n < 1 for n in (self.microphone, self.reference))
                or self.microphone == self.reference):
            raise ValueError("Select two distinct audio tracks, numbered from 1.")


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
    audio_tracks: Mapping[str, Union[int, Sequence[int]]] = field(default_factory=dict, repr=False, hash=False)
    echo_cancellation: Mapping[str, EchoCancellation] = field(default_factory=dict, repr=False, hash=False)

    def __post_init__(self):
        frozen = {}
        for path, choice in self.audio_tracks.items():
            numbers = (choice,) if isinstance(choice, int) else tuple(choice)
            if not numbers or any(type(number) is not int or number < 1 for number in numbers):
                raise ValueError("Select at least one audio track, numbered from 1.")
            frozen[path] = tuple(sorted(set(numbers)))
        object.__setattr__(self, "audio_tracks", MappingProxyType(frozen))
        echoes = dict(self.echo_cancellation)
        for path, pair in echoes.items():
            if not isinstance(pair, EchoCancellation) or pair.microphone not in frozen.get(path, (1,)):
                raise ValueError("Select the microphone track for transcription before enabling echo cancellation.")
        object.__setattr__(self, "echo_cancellation", MappingProxyType(echoes))

    def reference_for(self, path: str, track: int) -> Optional[int]:
        pair = self.echo_cancellation.get(path)
        return pair.reference if pair and pair.microphone == track else None

    def jobs(self, paths: List[str]) -> List[Tuple[str, int]]:
        """Event indices follow file order, then audio stream order."""
        # __post_init__ also normalizes the original single-track API.
        choices = cast(Mapping[str, Tuple[int, ...]], self.audio_tracks)
        return [(path, track) for path in paths for track in choices.get(path, (1,))]
