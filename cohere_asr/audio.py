# coding:utf-8
"""Read any audio or video file as 16 kHz mono samples, the model's input."""

import logging
from dataclasses import dataclass
from typing import List

import av
import numpy as np

SAMPLING_RATE = 16000

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AudioTrack:
    number: int  # one-based among audio streams only
    title: str
    language: str


class AudioTrackError(ValueError):
    def __init__(self, number: int, count: int):
        self.number = number
        self.count = count
        super().__init__(f"Audio track {number} is unavailable. Select a different track."
                         if count else "This file has no audio tracks.")


class AudioDecodeError(ValueError):
    def __init__(self, number: int):
        self.number = number
        super().__init__(f"Could not decode audio from track {number}. Check the file or select a different track.")


def audio_tracks(path: str) -> List[AudioTrack]:
    """Inspect stream metadata only when the user asks to choose a track."""
    with av.open(path) as container:
        tracks = []
        for number, stream in enumerate(container.streams.audio, 1):
            title = stream.metadata.get("title", "").strip()
            language = stream.metadata.get("language", "").strip()
            tracks.append(AudioTrack(number, title, "" if language.lower() == "und" else language))
        return tracks


def load_audio(path: str, track: int = 1) -> np.ndarray:
    """Samples on the file's own timeline: a video whose sound starts late gets leading silence,
    so subtitle times match the picture."""
    with av.open(path) as container:
        chunks = list(audio_chunks(container, track))
    return np.concatenate(chunks).astype(np.float32, copy=False)


def audio_chunks(container, track: int):
    """Share stream selection, resampling and timeline padding with local playback."""
    streams = container.streams.audio
    if not 1 <= track <= len(streams):
        raise AudioTrackError(track, len(streams))
    stream = streams[track - 1]
    resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLING_RATE)
    decoded = False
    try:
        for index, frame in enumerate(_decodable_frames(container, stream)):
            if index == 0:
                lead = _seconds_before_audio_starts(container, stream, frame)
                if lead > 0:
                    yield np.zeros(round(lead * SAMPLING_RATE), dtype=np.float32)
            for chunk in _resampled(resampler, frame):
                decoded |= bool(chunk.size)
                yield chunk
        for chunk in _resampled(resampler, None):  # flush what the resampler buffered
            decoded |= bool(chunk.size)
            yield chunk
    except av.error.FFmpegError as error:
        raise AudioDecodeError(track) from error
    # Decoded silence counts as audio. Padding for a delayed start does not.
    if not decoded:
        raise AudioDecodeError(track)


def _decodable_frames(container, stream):
    # Damaged data, or a tag the demuxer takes for audio (an APEv2 tag with a cover image at the end of
    # an MP3), is not the recording: it fails to decode, or a stray piece decodes as a frame in another
    # format than the audio's. Players skip both; failing the whole file over them would not.
    audio_format = None
    skipped = 0
    for packet in container.demux(stream):
        try:
            frames = packet.decode()
        except av.error.InvalidDataError:
            skipped += 1
            continue
        for frame in frames:
            audio_format = audio_format or _format_of(frame)
            if _format_of(frame) == audio_format:
                yield frame
            else:
                skipped += 1
    if skipped:
        log.warning("skipped %d pieces of the file that are not its audio", skipped)


def _format_of(frame) -> tuple:
    return frame.sample_rate, frame.layout.name


def _seconds_before_audio_starts(container, stream, frame) -> float:
    if container.start_time is None:
        return 0.0
    # A late Matroska track may have no start timestamp during the initial probe.
    start = frame.time
    if start is None and stream.start_time is not None:
        start = float(stream.start_time * stream.time_base)
    return start - container.start_time / av.time_base if start is not None else 0.0


def _resampled(resampler: av.AudioResampler, frame) -> list:
    return [out.to_ndarray().reshape(-1) for out in resampler.resample(frame)]
