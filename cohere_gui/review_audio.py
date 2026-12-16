"""Prepare a single local audio stream for Qt, only on explicit playback."""

import os
import struct
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from threading import Event
from typing import Optional

import av
import numpy as np
from PySide6.QtCore import QByteArray, QObject, QThreadPool, Signal

from cohere_asr.audio import SAMPLING_RATE, AudioDecodeError, AudioTrackError, audio_chunks
from cohere_asr.request import EchoCancellation
from cohere_asr.transcript import EchoInputs

from .i18n import echo_error_key

HEADER_SIZE = 44


@dataclass(frozen=True)
class EchoPreview:
    source: str
    pair: EchoCancellation


class AudioChanged(ValueError):
    """The decoded samples differ from the audio used for this transcript."""


def _check_drive(path: Path):
    if os.name == "nt":
        import ctypes

        if path.drive.startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 4:
            raise ValueError


def _local_file(source: str) -> Path:
    # Reject network paths before resolving them, then check the target of any symlink.
    if source.replace("\\", "/").startswith("//") or "://" in source:
        raise ValueError
    path = Path(source).absolute()
    _check_drive(path)
    path = path.resolve(strict=True)
    _check_drive(path)
    if not path.is_file():
        raise ValueError
    return path


def _chunks(path: Path, track: int, cancelled: Event):
    # Supply an open file and disallow FFmpeg fetching other resources (e.g. a playlist).
    with path.open("rb") as file, av.open(file, options={"protocol_whitelist": "pipe"}) as container:
        for samples in audio_chunks(container, track):
            if cancelled.is_set():
                raise InterruptedError
            yield samples


def _processed_chunks(path: Path, track: int, reference_number: int, cancelled: Event,
                      inputs: Optional[EchoInputs] = None):
    from cohere_asr.echo import cancel_echo

    try:
        microphone = np.concatenate(list(_chunks(path, track, cancelled)))
        reference = np.concatenate(list(_chunks(path, reference_number, cancelled)))
    except (AudioDecodeError, AudioTrackError) as error:
        if inputs is None:
            raise
        raise AudioChanged from error
    if inputs and EchoInputs.capture(reference_number, microphone, reference) != inputs:
        raise AudioChanged
    audio = cancel_echo(microphone, reference, cancelled=cancelled.is_set)
    del microphone, reference
    for start in range(0, len(audio), SAMPLING_RATE):
        yield audio[start:start + SAMPLING_RATE]


def review_wave(source: str, track: int, cancelled: Event, expected_digest: bytes,
                echo_inputs: Optional[EchoInputs] = None) -> QByteArray:
    """Verify the full timeline before allowing playback of a transcript."""
    path = _local_file(source)
    chunks = (_processed_chunks(path, track, echo_inputs.reference, cancelled, echo_inputs) if echo_inputs
              else _chunks(path, track, cancelled))
    return _wave(chunks, cancelled, expected_digest)


def _wave(chunks, cancelled: Event, expected_digest: Optional[bytes] = None) -> QByteArray:
    """Build seekable mono PCM in memory (~96 MB for 50 min plus any AEC work buffers)."""
    data = QByteArray(HEADER_SIZE, 0)
    digest = sha256()
    try:
        for samples in chunks:
            if cancelled.is_set():
                return QByteArray()
            # Include leading silence and hash before conversion to 16-bit playback samples.
            if expected_digest is not None:
                digest.update(samples)
            data.append((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    except InterruptedError:
        if cancelled.is_set():
            return QByteArray()
        raise
    if expected_digest is not None and digest.digest() != expected_digest:
        raise AudioChanged
    size = data.size() - HEADER_SIZE
    header = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", size + 36, b"WAVE", b"fmt ", 16, 1, 1,
                         SAMPLING_RATE, 2 * SAMPLING_RATE, 2, 16, b"data", size)
    data.replace(0, HEADER_SIZE, header)
    return data


class AudioPreparation(QObject):
    ready = Signal(QByteArray, bool)  # data, source changed

    def __init__(self, transcript):
        super().__init__()
        self.cancelled = Event()
        self.error_key = "player.unavailable"
        self.preview = transcript if isinstance(transcript, EchoPreview) else None
        if self.preview:
            return
        self.source = transcript.source_path
        self.track = transcript.audio_track
        self.digest = transcript.audio_digest
        self.echo_inputs = transcript.echo_inputs
        self.samples = round(transcript.duration * SAMPLING_RATE)

    def start(self):
        QThreadPool.globalInstance().start(self._run)

    def _run(self):
        if self.cancelled.is_set():
            return
        changed = False
        try:
            if self.preview:
                pair = self.preview.pair
                chunks = _processed_chunks(_local_file(self.preview.source), pair.microphone, pair.reference,
                                           self.cancelled)
                data = _wave(chunks, self.cancelled)
            else:
                if not self.digest:
                    raise ValueError
                data = review_wave(self.source, self.track, self.cancelled, self.digest, self.echo_inputs)
                if data.size() != HEADER_SIZE + 2 * self.samples:
                    raise AudioChanged
        except AudioChanged:
            changed = True
            data = QByteArray()
        except Exception as error:
            if self.preview:
                self.error_key = echo_error_key(error, preview=True)
            data = QByteArray()
        if not self.cancelled.is_set():
            self.ready.emit(data, changed)
