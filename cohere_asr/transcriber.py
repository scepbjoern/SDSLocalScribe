# coding:utf-8
"""Load Cohere Transcribe 2.0 and turn audio files into subtitle lines."""

from dataclasses import dataclass
from functools import partial
from typing import List, Optional

import torch
from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

from .languages import SUPPORTED_LANGUAGES
from .model_files import local_model_dir
from .progress import Stage, TranscriptionEvents
from .request import TranscriptionRequest
from .runaway_repeats import trim_runaway_repeats
from .shared_batches import SharedBatches
from .speech_chunks import AudioPiece
from .timed_words import words_from_alignment
from .transcript import PieceTranscript, SubtitleLine, Transcript
from .word_grouping import LineStyle, group_words_into_lines

# Decoding is bound by per-step overhead, so wider batches are nearly free: on
# 10-minute files 16 pieces ran 12-24% faster than 8, and PyTorch's peak with the
# 2B model rose from 5.1 to 5.8 GiB, which still fits an 8 GB GPU.
PIECES_PER_BATCH = 16

TORCH_DTYPES = {"float16": torch.float16, "bfloat16": torch.bfloat16, "float32": torch.float32}
# The checkpoint ships in bfloat16. float16 is a little steadier across batch shapes but was
# no more accurate on real recordings, so it stays an option rather than the default.
DEFAULT_PRECISION = "bfloat16"


@dataclass(frozen=True)
class LoadOptions:
    model: str  # a Hugging Face repo id or a local model folder
    device: str = "cuda"
    precision: str = DEFAULT_PRECISION
    cache_dir: Optional[str] = None  # None: the standard Hugging Face cache


class CohereTranscriber:
    def __init__(self, options: LoadOptions):
        self.device = _torch_device(options.device)
        self.dtype = TORCH_DTYPES[options.precision] if self.device.type == "cuda" else torch.float32
        model_dir = local_model_dir(options.model, options.cache_dir)
        self.processor = AutoProcessor.from_pretrained(model_dir, local_files_only=True)
        self.model = AutoModelForSpeechSeq2Seq.from_pretrained(
            model_dir, dtype=self.dtype, local_files_only=True,
        ).to(self.device)
        self.model.eval()

    def transcribe_files(self, paths: List[str], request: TranscriptionRequest, events: TranscriptionEvents) -> None:
        """Report one result per selected track through events, using a single model."""
        run_batch = partial(self._transcribe_batch_and_release, request=request)
        SharedBatches(run_batch, request, events, PIECES_PER_BATCH).run(paths)

    def transcribe(self, path: str, request: TranscriptionRequest) -> Transcript:
        """One track, with any failure raised."""
        if len(request.jobs([path])) != 1:
            raise ValueError("Use transcribe_files for multiple audio tracks.")
        result = _OneFileResult()
        self.transcribe_files([path], request, result)
        return result.transcript()

    def _transcribe_batch_and_release(self, pieces: List[AudioPiece],
                                      request: TranscriptionRequest) -> List[PieceTranscript]:
        transcripts = self._transcribe_batch(pieces, request)
        if self.device.type == "cuda":
            # Every batch has its own shape, so PyTorch's cache fills with blocks it cannot
            # reuse: over 300 clips it held 11 GiB for 5.5 GiB of real use, which spills into
            # system RAM on Windows. Releasing it after each batch cost no measurable time.
            torch.cuda.empty_cache()
        return transcripts

    @torch.inference_mode()
    def _transcribe_batch(self, pieces: List[AudioPiece], request: TranscriptionRequest) -> List[PieceTranscript]:
        language = request.language if request.language in SUPPORTED_LANGUAGES else None
        inputs = self.processor.apply_transcription_request(
            [piece.samples for piece in pieces],
            language=language,
            transcript_mode=request.transcript_mode,
        ).to(self.device, dtype=self.dtype)
        outputs = self.model.generate(**inputs, return_alignment_logits=True)
        # Trimmed before alignment, so word times are not spread over hundreds of repeats.
        row_texts = [trim_runaway_repeats(text) for text in self.processor.decode(outputs.sequences, skip_special_tokens=True)]
        alignments = self.processor.align_word_timestamps(
            row_texts,
            outputs.alignment_logits,
            inputs["attention_mask"],
            language=language,
            audio_chunk_index=inputs["audio_chunk_index"],
        )
        return [PieceTranscript(_lines_of_piece(alignment, piece, request.line_style), hit_token_limit=not ended)
                for alignment, piece, ended in zip(alignments, pieces, self._rows_ended(outputs.sequences))]

    def _rows_ended(self, sequences: torch.Tensor) -> List[bool]:
        """Per row, whether decoding emitted its end token rather than stopping at the length limit."""
        end_tokens = self.model.generation_config.eos_token_id
        end_tokens = end_tokens if isinstance(end_tokens, list) else [end_tokens]
        return torch.isin(sequences, torch.tensor(end_tokens, device=sequences.device)).any(dim=1).tolist()


def _lines_of_piece(alignment: dict, piece: AudioPiece, line_style: LineStyle) -> List[SubtitleLine]:
    words = words_from_alignment(alignment, offset_seconds=piece.start_seconds)
    if words:
        return group_words_into_lines(words, line_style)
    if alignment["text"].strip():
        # Text the aligner could not time keeps the whole piece's span.
        end = piece.start_seconds + piece.seconds
        return [SubtitleLine(start=piece.start_seconds, end=end, text=alignment["text"].strip())]
    return []


class _OneFileResult:
    """Keeps the outcome of a one-file run."""

    def __init__(self):
        self._transcript: Optional[Transcript] = None
        self._error: Optional[Exception] = None

    def file_started(self, index: int, path: str) -> None:
        pass

    def stage_progress(self, index: int, stage: Stage, fraction: float) -> None:
        pass

    def file_done(self, index: int, transcript: Transcript) -> None:
        self._transcript = transcript

    def file_failed(self, index: int, path: str, error: Exception) -> None:
        self._error = error

    def cancel_requested(self) -> bool:
        return False

    def transcript(self) -> Transcript:
        if self._error:
            raise self._error
        return self._transcript


def _torch_device(device: str) -> torch.device:
    if device == "cuda" and torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")
