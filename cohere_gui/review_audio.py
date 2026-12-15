"""Prepare a single local audio stream for Qt, only on explicit playback."""

import os
import struct
from pathlib import Path
from threading import Event

import av
import numpy as np
from PySide6.QtCore import QByteArray, QObject, QThreadPool, Signal

from cohere_asr.audio import SAMPLING_RATE, audio_chunks

HEADER_SIZE = 44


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


def review_wave(source: str, track: int, cancelled: Event) -> QByteArray:
    """Build seekable mono PCM in memory (~96 MB for 50 min), without a second full-size copy."""
    data = QByteArray(HEADER_SIZE, 0)
    # Supply an open file and disallow FFmpeg fetching other resources (e.g. a playlist).
    with _local_file(source).open("rb") as file, av.open(file, options={"protocol_whitelist": "pipe"}) as container:
        for samples in audio_chunks(container, track):
            if cancelled.is_set():
                return QByteArray()
            data.append((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    size = data.size() - HEADER_SIZE
    header = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", size + 36, b"WAVE", b"fmt ", 16, 1, 1,
                         SAMPLING_RATE, 2 * SAMPLING_RATE, 2, 16, b"data", size)
    data.replace(0, HEADER_SIZE, header)
    return data


class AudioPreparation(QObject):
    ready = Signal(QByteArray)

    def __init__(self, transcript):
        super().__init__()
        self.source = transcript.source_path
        self.track = transcript.audio_track
        self.samples = round(transcript.duration * SAMPLING_RATE)
        self.cancelled = Event()

    def start(self):
        QThreadPool.globalInstance().start(self._run)

    def _run(self):
        if self.cancelled.is_set():
            return
        try:
            data = review_wave(self.source, self.track, self.cancelled)
            # A replaced or truncated file may still have a track with the same number.
            if data.size() != HEADER_SIZE + 2 * self.samples:
                data = QByteArray()
        except Exception:
            data = QByteArray()
        if not self.cancelled.is_set():
            self.ready.emit(data)
