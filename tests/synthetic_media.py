"""Tiny Matroska fixtures generated in temporary test folders."""

import av
import numpy as np

from cohere_asr.audio import SAMPLING_RATE


def make_video(path, count=3):
    """Video first, then up to three different tones. The third starts two seconds late."""
    with av.open(str(path), "w") as container:
        video = container.add_stream("mpeg4", rate=10)
        video.width, video.height = 64, 64
        tracks = []
        for tags in ({}, {"title": "Commentary", "language": "eng"}, {"title": "Late"})[:count]:
            stream = container.add_stream("pcm_s16le", rate=SAMPLING_RATE)
            stream.layout = "mono"
            stream.metadata.update(tags)
            tracks.append(stream)
        for index in range(30):
            frame = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), np.uint8), format="rgb24")
            frame.pts = index
            container.mux(video.encode(frame))
        container.mux(video.encode(None))
        for number, stream in enumerate(tracks, 1):
            tone = np.sin(np.arange(SAMPLING_RATE) * 2 * np.pi * 220 * number / SAMPLING_RATE)
            sound = av.AudioFrame.from_ndarray((tone * 20000).astype(np.int16)[None, :], format="s16", layout="mono")
            sound.sample_rate = SAMPLING_RATE
            sound.pts = 2 * SAMPLING_RATE if number == 3 else 0
            container.mux(stream.encode(sound))
            container.mux(stream.encode(None))
