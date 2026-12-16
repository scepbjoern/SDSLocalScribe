# coding:utf-8
"""Cut audio into the pieces sent to Cohere Transcribe.

Pieces are at most MAX_PIECE_SECONDS long, so a batch of them has a bounded
GPU memory cost however long the file is. With voice detection on, silence
is dropped and nearby speech is packed together first. Anything still too
long is cut at its quietest moment near the limit, so cuts rarely land
inside a word.
"""

from dataclasses import dataclass
from typing import Callable, Iterator, List, Optional, Tuple

import numpy as np

from .audio import SAMPLING_RATE
from .voice_detection import VoiceDetection, find_speech

# Below the processor's own 35 s limit, so it never splits a piece again.
MAX_PIECE_SECONDS = 30.0
QUIET_SEARCH_SECONDS = 5.0
LOUDNESS_FRAME_SECONDS = 0.02
AEC_GAP_SAMPLES = round(1.5 * SAMPLING_RATE)
AEC_PAD_SAMPLES = round(0.3 * SAMPLING_RATE)


@dataclass(frozen=True)
class AudioPiece:
    start_seconds: float
    samples: np.ndarray

    @property
    def seconds(self) -> float:
        return len(self.samples) / SAMPLING_RATE


def split_into_pieces(audio: np.ndarray, voice_detection: Optional[VoiceDetection],
                      on_progress: Callable[[float], None] = lambda fraction: None, *,
                      echo_cancelled: bool = False) -> List[AudioPiece]:
    """`on_progress` gets the share of voice detection done (0 to 1); without detection it is not called."""
    split_zeros = echo_cancelled and voice_detection is None
    if voice_detection:
        spans = _speech_spans(audio, voice_detection, on_progress)
    elif split_zeros:
        spans = _echo_spans(audio)
    else:
        spans = [(0, len(audio))]
    return [
        AudioPiece(start / SAMPLING_RATE, audio[start:end])
        for span in spans
        for start, end in _cut_at_quiet_points(audio, span)
        if end > start and (not split_zeros or np.any(audio[start:end]))
    ]


def _echo_spans(audio: np.ndarray) -> Iterator[Tuple[int, int]]:
    """Keep ASR alignment local across long runs of exact zeros left by AEC.

    A gap as long as a block cannot hide between two nonzero samples of that
    block. Only its first and last nonzero positions matter, even in hours
    of audio. All bounds stay on the original sample timeline.
    """
    start = end = 0
    for offset in range(0, len(audio), AEC_GAP_SAMPLES):
        active = audio[offset:offset + AEC_GAP_SAMPLES] != 0
        if not active.any():
            continue
        first = offset + int(active.argmax())
        if first - end >= AEC_GAP_SAMPLES:
            if end:
                yield start, end + AEC_PAD_SAMPLES
            start = first - AEC_PAD_SAMPLES
        end = offset + len(active) - int(active[::-1].argmax())
    if end:
        yield start, end + AEC_PAD_SAMPLES if len(audio) - end >= AEC_GAP_SAMPLES else len(audio)


def split_at_quiet_middle(piece: AudioPiece) -> Tuple[AudioPiece, AudioPiece]:
    """Two halves of a piece, cut at its quietest moment in the middle third."""
    length = len(piece.samples)
    cut = _quietest_sample_between(piece.samples, length // 3, 2 * length // 3)
    return (AudioPiece(piece.start_seconds, piece.samples[:cut]),
            AudioPiece(piece.start_seconds + cut / SAMPLING_RATE, piece.samples[cut:]))


def _speech_spans(audio: np.ndarray, settings: VoiceDetection,
                  on_progress: Callable[[float], None]) -> List[Tuple[int, int]]:
    return _pack_regions(find_speech(audio, settings, on_progress), int(MAX_PIECE_SECONDS * SAMPLING_RATE))


def _pack_regions(speech: List[dict], max_samples: int) -> List[Tuple[int, int]]:
    pieces: List[list] = []
    for region in speech:
        if pieces and region["end"] - pieces[-1][0] <= max_samples:
            pieces[-1][1] = region["end"]
        else:
            pieces.append([region["start"], region["end"]])
    return [tuple(piece) for piece in pieces]


def _cut_at_quiet_points(audio: np.ndarray, span: Tuple[int, int]) -> List[Tuple[int, int]]:
    max_samples = int(MAX_PIECE_SECONDS * SAMPLING_RATE)
    start, end = span
    cuts = []
    while end - start > max_samples:
        cut = _quietest_sample(audio, start + max_samples)
        cuts.append((start, cut))
        start = cut
    cuts.append((start, end))
    return cuts


def _quietest_sample(audio: np.ndarray, limit: int) -> int:
    return _quietest_sample_between(audio, limit - int(QUIET_SEARCH_SECONDS * SAMPLING_RATE), limit)


def _quietest_sample_between(audio: np.ndarray, start: int, end: int) -> int:
    """Middle of the quietest LOUDNESS_FRAME_SECONDS frame that fits between start and end."""
    frame = int(LOUDNESS_FRAME_SECONDS * SAMPLING_RATE)
    frames = audio[start:start + (end - start) // frame * frame].reshape(-1, frame)
    quietest = int(np.argmin(np.square(frames).mean(axis=1)))
    return start + quietest * frame + frame // 2
