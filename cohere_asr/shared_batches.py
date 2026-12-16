# coding:utf-8
"""Transcribe many files through shared GPU batches.

A batch of 16 pieces decodes almost as fast as a batch of one, so a short file on its
own leaves most of the GPU idle. Pieces from consecutive files are queued together,
and each file is finished as soon as its last piece comes back.

A piece whose decoding loops (runs into the token limit) loses everything after the loop,
so it goes back in the queue as two halves.
"""

from collections import deque
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Callable, Deque, Dict, List, Optional

from .audio import SAMPLING_RATE, load_audio
from .chinese_script import convert_lines
from .progress import Stage, TranscriptionEvents
from .request import TranscriptionRequest
from .script_language import guess_language_from_text
from .speech_chunks import AudioPiece, split_at_quiet_middle, split_into_pieces
from .transcript import EchoInputs, PieceTranscript, SubtitleLine, Transcript

# Pieces wait for this many batches' worth, then run shortest first, so each batch pads
# less: on 300 short clips this was 13% faster than running them in list order.
BATCHES_PER_SORT_WINDOW = 4

# Cuts land in a piece's middle third, so parts of a shorter looped piece could fall under 3 s,
# where the model loses context.
MIN_SECONDS_TO_SPLIT_A_LOOP = 9.0

# Takes pieces and returns each piece's transcript, in the same order.
BatchRunner = Callable[[List[AudioPiece]], List[PieceTranscript]]


class Cancelled(Exception):
    pass


@dataclass(eq=False)  # each open file is its own; two with equal fields are still different files
class _OpenFile:
    index: int
    path: str
    track: int
    duration: float
    speech_seconds: float
    pieces_waiting: int
    audio_digest: bytes = field(repr=False)
    echo_inputs: Optional[EchoInputs] = None
    lines_by_start: Dict[float, List[SubtitleLine]] = field(default_factory=dict)
    seconds_done: float = 0.0
    failed: bool = False

    def is_complete(self) -> bool:
        return self.pieces_waiting == 0

    def transcribed_share(self) -> float:
        return self.seconds_done / self.speech_seconds if self.speech_seconds else 1.0

    def lines(self) -> List[SubtitleLine]:
        return [line for start in sorted(self.lines_by_start) for line in self.lines_by_start[start]]


@dataclass(frozen=True)
class _QueuedPiece:
    owner: _OpenFile
    piece: AudioPiece


@dataclass
class SharedBatches:
    run_batch: BatchRunner
    request: TranscriptionRequest
    events: TranscriptionEvents
    batch_size: int
    queue: Deque[_QueuedPiece] = field(default_factory=deque)

    def run(self, paths: List[str]) -> None:
        for index, (path, track) in enumerate(self.request.jobs(paths)):
            self._stop_if_asked()
            opened = self._open(index, path, track)
            if opened and opened.is_complete():  # no speech at all
                self._finish(opened)
            while len(self.queue) >= self._window_size():
                self._run_next_window()
        while self.queue:
            self._run_next_window()

    def _window_size(self) -> int:
        return self.batch_size * BATCHES_PER_SORT_WINDOW

    def _open(self, index: int, path: str, track: int) -> Optional[_OpenFile]:
        self.events.file_started(index, path)
        try:
            self.events.stage_progress(index, Stage.READING_AUDIO, 0.0)
            audio = load_audio(path, track=track)
            number = self.request.reference_for(path, track)
            echo_inputs = None
            if number is not None:
                from .echo import cancel_echo

                self._stop_if_asked()
                reference = load_audio(path, track=number)
                echo_inputs = EchoInputs.capture(number, audio, reference)
                audio = cancel_echo(audio, reference, cancelled=self.events.cancel_requested)
                del reference
                self._stop_if_asked()
            # Hash the decoded timeline before any speech detection or chunking.
            audio_digest = sha256(audio).digest()
            self.events.stage_progress(index, Stage.READING_AUDIO, 1.0)
            pieces = split_into_pieces(
                audio, self.request.voice_detection, echo_cancelled=echo_inputs is not None,
                on_progress=lambda fraction: self.events.stage_progress(index, Stage.FINDING_SPEECH, fraction),
            )
        except Cancelled:
            raise
        except Exception as error:  # one unreadable file must not stop the rest
            self._stop_if_asked()  # includes InterruptedError during echo cancellation
            self.events.file_failed(index, path, error)
            return None
        opened = _OpenFile(index, path, track, len(audio) / SAMPLING_RATE, audio_digest=audio_digest,
                           echo_inputs=echo_inputs,
                           speech_seconds=sum(piece.seconds for piece in pieces), pieces_waiting=len(pieces))
        self.queue.extend(_QueuedPiece(opened, piece) for piece in pieces)
        return opened

    def _run_next_window(self) -> None:
        count = min(self._window_size(), len(self.queue))
        window = sorted((self.queue.popleft() for _ in range(count)), key=lambda queued: len(queued.piece.samples))
        for start in range(0, len(window), self.batch_size):
            self._run_batch([queued for queued in window[start:start + self.batch_size] if not queued.owner.failed])

    def _run_batch(self, batch: List[_QueuedPiece]) -> None:
        self._stop_if_asked()
        if not batch:
            return
        owners = list(dict.fromkeys(queued.owner for queued in batch))
        for owner in owners:
            self.events.stage_progress(owner.index, Stage.TRANSCRIBING, owner.transcribed_share())
        try:
            results = self.run_batch([queued.piece for queued in batch])
            if len(results) != len(batch):
                raise ValueError("Incomplete transcription batch")
        except Cancelled:
            raise
        except Exception as error:
            if len(owners) == 1:
                self._fail(owners[0], error)
                return
            results = None
        if results is None:
            # Retry separately after releasing the failed call's traceback and tensors.
            for owner in owners:
                self._run_batch([queued for queued in batch if queued.owner is owner])
            return
        self._stop_if_asked()
        for queued, result in zip(batch, results):
            self._take(queued, result)
        for owner in owners:
            self.events.stage_progress(owner.index, Stage.TRANSCRIBING, owner.transcribed_share())
            if owner.is_complete():
                self._finish(owner)

    def _take(self, queued: _QueuedPiece, result: PieceTranscript) -> None:
        owner = queued.owner
        if result.hit_token_limit and queued.piece.seconds >= MIN_SECONDS_TO_SPLIT_A_LOOP:
            # At the front, so the file is not held open until the end of a long run.
            self.queue.extendleft(_QueuedPiece(owner, half) for half in split_at_quiet_middle(queued.piece))
            owner.pieces_waiting += 1
            return
        owner.lines_by_start[queued.piece.start_seconds] = result.lines
        owner.seconds_done += queued.piece.seconds
        owner.pieces_waiting -= 1

    def _finish(self, opened: _OpenFile) -> None:
        try:
            transcript = finished_transcript(opened.path, opened.duration, opened.lines(), self.request,
                                             opened.audio_digest, opened.track, opened.echo_inputs)
        except Exception as error:  # one file's failure must not stop the rest
            self.events.file_failed(opened.index, opened.path, error)
            return
        self.events.file_done(opened.index, transcript)

    def _fail(self, opened: _OpenFile, error: Exception) -> None:
        opened.failed = True
        self.queue = deque(queued for queued in self.queue if queued.owner is not opened)
        self.events.file_failed(opened.index, opened.path, error)

    def _stop_if_asked(self) -> None:
        if self.events.cancel_requested():
            raise Cancelled()


def finished_transcript(path: str, duration: float, lines: List[SubtitleLine],
                        request: TranscriptionRequest, audio_digest: bytes, track: int,
                        echo_inputs: Optional[EchoInputs] = None) -> Transcript:
    language = request.language or guess_language_from_text(" ".join(line.text for line in lines))
    if language == "zh":
        lines = convert_lines(lines, request.chinese_script)
    return Transcript(source_path=path, language=language, duration=duration, lines=lines,
                      audio_track=track, audio_digest=audio_digest, echo_inputs=echo_inputs)
