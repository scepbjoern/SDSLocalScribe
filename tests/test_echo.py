"""Deterministic, synthetic tests for the optional mono echo canceller."""

import unittest

import numpy as np

from benchmarks.echo import (RATE, db_ratio, early_reflections, playback, quiet_case,
                             short_interjections, speech)
from cohere_asr.echo import EchoError, _alignment, cancel_echo


class EchoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = speech(6, 13)
        cls.near = speech(6, 72)
        cls.echo = playback(cls.reference)

    def test_echo_only_and_clock_drift(self):
        for delay, ppm in [(18, 0), (72, 90), (234, -130)]:
            with self.subTest(delay=delay, ppm=ppm):
                echo = playback(self.reference, delay, ppm)
                result = cancel_echo(echo, self.reference)
                self.assertGreater(db_ratio(echo, result), 25)
                if ppm == 0:
                    self.assertGreater(np.mean(result == 0), 0.9)

    def test_double_talk_with_reflections(self):
        for ppm in (0, 90, -130):
            with self.subTest(ppm=ppm):
                echo = playback(self.reference, ppm=ppm)
                result = cancel_echo(self.near + echo, self.reference)
                error = result - self.near
                self.assertGreater(db_ratio(echo, error), 10)
                self.assertGreater(db_ratio(self.near, error), 12)
                gain = np.sum(result * self.near) / np.sum(self.near**2)
                self.assertAlmostEqual(gain, 1, delta=0.05)

    def test_quiet_near_speech_and_surrounding_echo(self):
        for level in (-6, -12, -18, -24):
            with self.subTest(level=level):
                ref, echo, target, region = quiet_case(level)
                result = cancel_echo(echo + target, ref)
                self.assertGreater(db_ratio(target[region], (result - target)[region]), 25)
                self.assertLess(np.mean(result[region] == 0), 0.001)
                self.assertGreater(np.mean(result[:3*RATE] == 0), 0.95)
                self.assertGreater(np.mean(result[-3*RATE:] == 0), 0.95)

    def test_near_only_gap_and_unmatched_tail(self):
        ref = self.reference.copy()
        ref[2*RATE:4*RATE] = 0
        near = np.tile(self.near, 2)
        mic = near.copy()
        mic[:len(ref)] += playback(ref)
        result = cancel_echo(mic, ref)
        np.testing.assert_array_equal(result[3*RATE:4*RATE], near[3*RATE:4*RATE])
        np.testing.assert_array_equal(result[7*RATE:], near[7*RATE:])

    def test_speaker_muted_in_middle(self):
        mic = self.echo + self.near
        gap = slice(2*RATE, 4*RATE)
        mic[gap] = self.near[gap]
        result = cancel_echo(mic, self.reference)
        self.assertGreater(db_ratio(self.near[gap], (result - self.near)[gap]), 12)

    def test_short_inputs_unequal_lengths_padding_and_no_clipping(self):
        ref = self.reference[:2*RATE].copy()
        ref[:1800] = 0
        mic = playback(ref, room=False)[:-137]
        mic[1254] = 1.3
        old_mic, old_ref = mic.copy(), ref.copy()
        result = cancel_echo(mic, ref)
        self.assertEqual(result.dtype, np.float32)
        self.assertEqual(result.shape, mic.shape)
        self.assertTrue(np.isfinite(result).all())
        self.assertFalse(np.shares_memory(result, mic))
        self.assertEqual(result[1254], mic[1254])
        np.testing.assert_array_equal(result, cancel_echo(mic, ref))
        np.testing.assert_array_equal(mic, old_mic)
        np.testing.assert_array_equal(ref, old_ref)

    def test_alternating_close_peaks_share_one_clock(self):
        for ppm, spacing in [(-21, 5), (55, 6)]:
            with self.subTest(ppm=ppm, spacing=spacing):
                ref, echo, near, region = early_reflections(ppm, spacing)
                mic = echo + near
                lag, slope, times = _alignment(mic, ref, None)
                self.assertAlmostEqual(slope * 1e6, ppm, delta=1)
                self.assertAlmostEqual(lag, 97 * 16 + spacing / 2, delta=2)
                self.assertGreater(len(times), 55)
                result = cancel_echo(mic, ref)
                self.assertGreater(db_ratio(echo[:5*RATE], result[:5*RATE]), 23)
                self.assertGreater(np.mean(result[:5*RATE] == 0), 0.55)
                self.assertLess(np.mean(result[region] == 0), 0.01)
                self.assertGreater(db_ratio(near[region], (result - near)[region]), 4)
                with self.assertRaises(EchoError):
                    cancel_echo(ref, mic)

    def test_continuous_quiet_speech_is_not_a_room_noise_floor(self):
        for saturation in (0.55, 0.21):
            with self.subTest(saturation=saturation):
                ref, echo, _, _ = early_reflections(-21, 5, saturation=saturation)
                near = speech(18, 54)
                near *= 10**((db_ratio(echo, near) - 18) / 20)
                result = cancel_echo(echo + near, ref)
                self.assertLess(np.mean(result == 0), 0.01)
                self.assertGreater(np.sum(result * near) / np.sum(near**2), 0.9)

    def test_short_interjections_with_changing_reflection(self):
        for level in (0, -6):
            with self.subTest(level=level):
                ref, echo, near, region = short_interjections(level)
                result = cancel_echo(echo + near, ref)
                self.assertGreater(np.mean(result[~region] == 0), 0.85)
                self.assertLess(np.mean(result[region] == 0), 0.06)
                self.assertGreater(db_ratio(near[region], (result - near)[region]), 5)

    def test_mixed_reference_with_two_stable_delays(self):
        # An advanced microphone copy wins roughly 80–84% of reliable
        # probes in the first two cases. The last case reverses dominance.
        for seconds, ppm in [(2.4, 0), (2.8, 120), (9.6, 0)]:
            with self.subTest(seconds=seconds, ppm=ppm):
                start = round((12 - seconds) * RATE)
                direct = speech(12, 13)
                direct[:start] = 0
                near = speech(12, 72)
                near[start:] = 0
                mic = near + playback(direct, delay_ms=140, ppm=ppm)
                mixed = direct + 0.4 * np.pad(mic[800:], (0, 800))
                with self.assertRaises(EchoError) as error:
                    cancel_echo(mic, mixed)
                self.assertEqual(error.exception.code, "ambiguous")

    def test_advanced_microphone_copy_close_to_playback_delay(self):
        ref = speech(16, 133)
        ref[7*RATE:10*RATE] = 0
        near = speech(16, 75)
        near[:3*RATE] = near[13*RATE:] = 0
        mic = near + 0.63 * np.pad(ref[:-1488], (1488, 0))
        for offset in (-8, -5, 5, 8):
            with self.subTest(offset=offset):
                lag = 1488 + offset
                mixed = (ref + 1.4 * np.pad(mic[lag:], (0, lag))) / 2.4
                with self.assertRaises(EchoError) as error:
                    cancel_echo(mic, mixed)
                self.assertEqual(error.exception.code, "ambiguous")

    def test_varying_echo_gain_does_not_mask_quiet_interjections(self):
        self.check_interjections(0.10, None)

    def test_varying_echo_gain_over_steady_noise(self):
        self.check_interjections(0.05, -26)

    def check_interjections(self, depth, noise_db):
        ref, echo, _, _ = early_reflections(-21, 5, saturation=2)
        echo *= 1 + depth * np.sin(np.arange(len(ref)) * 2 * np.pi * 2.7 / RATE)
        voice = speech(18, 54)
        near = np.zeros_like(ref)
        regions = []
        for start, duration, level in [(8.15, 0.14, -12), (10.03, 0.25, -18), (14.01, 1.2, -24)]:
            region = slice(round(start * RATE), round((start + duration) * RATE))
            near[region] = voice[region] * 10**((level + db_ratio(echo[region], voice[region])) / 20)
            regions.append(region)
        if noise_db is not None:
            noise = np.convolve(np.random.default_rng(319).normal(size=len(ref)), [0.2, 0.5, 0.3], mode="same")
            echo += noise * 10**((noise_db + db_ratio(echo, noise)) / 20)
        result = cancel_echo(echo + near, ref)
        first = regions[0]
        self.assertGreater(db_ratio(near[first], result[first] - near[first]), 5)
        for region in regions:
            self.assertLess(np.mean(result[region] == 0), 0.01)

    def test_isolated_delay_outlier(self):
        mic = self.echo.copy()
        mic[2*RATE:2*RATE+4096] = np.roll(self.echo, 500)[2*RATE:2*RATE+4096]
        clean = cancel_echo(mic, self.reference)
        self.assertGreater(db_ratio(mic[3*RATE:], clean[3*RATE:]), 25)

    def test_rejection(self):
        ref = self.reference
        repeat = np.resize(ref[:3000], len(ref))
        switch = self.echo.copy()
        switch[len(ref)//2:] = np.roll(self.echo, 500)[len(ref)//2:]
        for mic, source, code in [
            (ref, np.zeros_like(ref), "silent"),
            (np.ones_like(ref), ref, "silent"),
            (ref, ref.copy(), "ambiguous"),
            (ref, self.echo, "ambiguous"),
            (switch, ref, "ambiguous"),
            (playback(repeat), repeat, "ambiguous"),
            (self.near, ref, "unrelated"),
            (self.echo, ref[:4000], "invalid"),
            (self.echo, ref.astype(float), "invalid"),
            (self.echo, ref[:, None], "invalid"),
            (np.full_like(ref, np.nan), ref, "invalid"),
            (self.echo, np.full_like(ref, np.inf), "invalid"),
        ]:
            with self.subTest(code=code), self.assertRaises(EchoError) as error:
                cancel_echo(mic, source)
            self.assertEqual(error.exception.code, code)

    def test_cancellation(self):
        for after in (0, 10, 32):
            calls = iter(range(1000))
            with self.subTest(after=after), self.assertRaises(InterruptedError):
                cancel_echo(self.echo, self.reference, cancelled=lambda: next(calls) >= after)
