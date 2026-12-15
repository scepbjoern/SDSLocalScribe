"""Prepare a single local audio stream for Qt, only on explicit playback."""

import os
import struct
from hashlib import sha256
from pathlib import Path
from threading import Event

import av
import numpy as np
from PySide6.QtCore import QByteArray, QObject, QThreadPool, Signal

from cohere_asr.audio import SAMPLING_RATE, audio_chunks

HEADER_SIZE = 44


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


def review_wave(source: str, track: int, cancelled: Event, expected_digest: bytes) -> QByteArray:
    """Build seekable mono PCM in memory (~96 MB for 50 min), without a second full-size copy."""
    data = QByteArray(HEADER_SIZE, 0)
    digest = sha256()
    # Supply an open file and disallow FFmpeg fetching other resources (e.g. a playlist).
    with _local_file(source).open("rb") as file, av.open(file, options={"protocol_whitelist": "pipe"}) as container:
        for samples in audio_chunks(container, track):
            if cancelled.is_set():
                return QByteArray()
            # Include leading silence and hash before conversion to 16-bit playback samples.
            digest.update(samples)
            data.append((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    if digest.digest() != expected_digest:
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
        self.source = transcript.source_path
        self.track = transcript.audio_track
        self.digest = transcript.audio_digest
        self.samples = round(transcript.duration * SAMPLING_RATE)
        self.cancelled = Event()

    def start(self):
        QThreadPool.globalInstance().start(self._run)

    def _run(self):
        if self.cancelled.is_set():
            return
        changed = False
        try:
            if not self.digest:
                raise ValueError
            data = review_wave(self.source, self.track, self.cancelled, self.digest)
            if data.size() != HEADER_SIZE + 2 * self.samples:
                raise AudioChanged
        except AudioChanged:
            changed = True
            data = QByteArray()
        except Exception:
            data = QByteArray()
        if not self.cancelled.is_set():
            self.ready.emit(data, changed)
