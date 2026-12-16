"""Exact-zero cuts for echo-cancelled ASR, with synthetic samples only."""

import unittest
from hashlib import sha256
from unittest.mock import Mock, patch

import numpy as np

from cohere_asr.audio import SAMPLING_RATE as RATE
from cohere_asr.request import EchoCancellation, TranscriptionRequest
from cohere_asr.shared_batches import SharedBatches
from cohere_asr.speech_chunks import split_into_pieces
from cohere_asr.transcriber import _lines_of_piece
from cohere_asr.transcript import PieceTranscript
from cohere_asr.voice_detection import VoiceDetection
from cohere_asr.word_grouping import LineStyle


class EchoSpansTest(unittest.TestCase):
    def bounds(self, samples):
        return [(round(p.start_seconds * RATE), len(p.samples))
                for p in split_into_pieces(samples, None, echo_cancelled=True)]

    def test_exact_threshold_interior_and_edges(self):
        gap, pad = 24000, 4800
        for offset in (0, 101, gap - 1):
            audio = np.zeros(offset + 2 + gap, dtype=np.float32)
            audio[offset] = audio[-1] = 1
            self.assertEqual(self.bounds(audio), [(0, offset + 1 + pad), (len(audio) - 1 - pad, pad + 1)])
            audio[-2] = 1
            self.assertEqual(self.bounds(audio), [(0, len(audio))])
        edges = np.zeros(2 * gap + 1, dtype=np.float32)
        edges[gap] = 1
        self.assertEqual(self.bounds(edges), [(gap - pad, pad * 2 + 1)])
        self.assertEqual(self.bounds(edges[1:-1]), [(0, len(edges) - 2)])

    def test_tiny_nonzero_breaks_a_gap_and_vad_keeps_its_own_boundaries(self):
        samples = np.zeros(2 * RATE, dtype=np.float32)
        samples[0] = samples[-1] = 1
        samples[RATE] = np.finfo(np.float32).tiny
        self.assertEqual(self.bounds(samples), [(0, len(samples))])
        samples[RATE] = 0
        self.assertEqual(len(self.bounds(samples)), 2)
        self.assertEqual(len(split_into_pieces(samples, None)), 1)
        with patch("cohere_asr.speech_chunks.find_speech", return_value=[{"start": 0, "end": len(samples)}]):
            pieces = split_into_pieces(samples, VoiceDetection(), echo_cancelled=True)
            self.assertEqual(len(pieces), 1)
            np.testing.assert_array_equal(pieces[0].samples, samples)

    def test_quiet_cuts_per_span_and_no_silent_remainder(self):
        samples = np.ones(80 * RATE, dtype=np.float32)
        samples[:8 * RATE] = 0
        samples[36 * RATE:36 * RATE + 640] = 0
        pieces = split_into_pieces(samples, None, echo_cancelled=True)
        self.assertAlmostEqual(pieces[0].start_seconds, 7.7)
        self.assertAlmostEqual(pieces[1].start_seconds, 36, delta=0.05)
        self.assertTrue(all(p.seconds <= 30 for p in pieces))
        np.testing.assert_array_equal(np.concatenate([p.samples for p in pieces]), samples[8 * RATE - 4800:])
        samples = np.ones(31 * RATE, dtype=np.float32)
        samples[30 * RATE - 1600:] = 0
        self.assertEqual(len(self.bounds(samples)), 1)

    def run_pipeline(self, samples):
        request = TranscriptionRequest(echo_cancellation={"test": EchoCancellation(1, 2)})
        events = Mock()
        events.cancel_requested.return_value = False
        seen = []

        def recognize(pieces):
            seen.extend(pieces)
            alignment = {"text": "Test", "chunks": [{"text": "Test", "timestamp": (0.3, 0.6)}]}
            return [PieceTranscript(_lines_of_piece(alignment, p, LineStyle.SPEECH)) for p in pieces]

        with patch("cohere_asr.shared_batches.load_audio", return_value=np.ones_like(samples)), \
                patch("cohere_asr.echo.cancel_echo", return_value=samples), \
                patch("cohere_asr.speech_chunks.find_speech") as detector:
            SharedBatches(recognize, request, events, 2).run(["test"])
            detector.assert_not_called()
        events.file_failed.assert_not_called()
        events.file_done.assert_called_once()
        result = events.file_done.call_args.args[1]
        self.assertEqual(result.duration, len(samples) / RATE)
        self.assertEqual(result.audio_digest, sha256(samples).digest())
        return result, seen

    def test_long_gap_preserves_absolute_words_and_full_digest(self):
        samples = np.zeros(180 * RATE, dtype=np.float32)
        samples[2 * RATE:4 * RATE] = 0.1
        samples[170 * RATE:171 * RATE] = 0.2
        result, pieces = self.run_pipeline(samples)
        self.assertEqual(sorted(p.seconds for p in pieces), [1.6, 2.6])
        self.assertEqual([line.start for line in result.lines], [2, 170])
        self.assertEqual([line.words[0].start for line in result.lines], [2, 170])
        self.assertAlmostEqual(result.lines[-1].words[0].end, 170.3)

    def test_silence_finishes_without_asr(self):
        for length in (RATE, 120 * RATE):
            result, pieces = self.run_pipeline(np.zeros(length, dtype=np.float32))
            self.assertEqual(pieces, [])
            self.assertEqual(result.lines, [])
