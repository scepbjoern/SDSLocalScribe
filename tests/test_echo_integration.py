"""Synthetic, offscreen AEC tests. Never connect an audio output."""
import os
import tempfile
import unittest
from dataclasses import FrozenInstanceError, replace
from hashlib import sha256
from pathlib import Path
from threading import Event, current_thread, main_thread
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import av
import numpy as np
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QWidget

from cohere_asr.audio import SAMPLING_RATE, audio_tracks, load_audio
from cohere_asr.echo import EchoError, cancel_echo
from cohere_asr.export_names import export_base_paths
from cohere_asr.request import EchoCancellation, TranscriptionRequest
from cohere_asr.shared_batches import Cancelled, SharedBatches
from cohere_asr.transcript import PieceTranscript, SubtitleLine
from cohere_asr.voice_detection import VoiceDetection
from cohere_gui.i18n import UI_LANGUAGES, set_language, tr
from cohere_gui.main_window import MainWindow
from cohere_gui.review_audio import AudioChanged, review_wave
from cohere_gui.settings import AppSettings
from cohere_gui.transcribe_page import AudioTrackDialog, MediaItem
from cohere_gui.workers import TranscribeWorker
from tests.synthetic_media import make_video
from tests.test_audio_player import APP, qt_samples, until


class EchoRequestTest(unittest.TestCase):
    def test_explicit_immutable_pair(self):
        for mic, ref in [(0, 1), (1, -1), (1, True), (1.0, 2), (2, 2)]:
            with self.assertRaises(ValueError):
                EchoCancellation(mic, ref)
        pair = EchoCancellation(2, 3)
        mapping = {"a": pair}
        with self.assertRaises(ValueError):
            TranscriptionRequest(echo_cancellation=mapping)
        request = TranscriptionRequest(audio_tracks={"a": (2, 3)}, echo_cancellation=mapping)
        mapping.clear()
        with self.assertRaises(TypeError):
            request.echo_cancellation["a"] = pair
        with self.assertRaises(FrozenInstanceError):
            pair.reference = 1
        self.assertEqual(request.jobs(["a", "b"]), [("a", 2), ("a", 3), ("b", 1)])
        self.assertEqual(request.reference_for("a", 2), 3)
        self.assertIsNone(request.reference_for("a", 3))
        self.assertIsNone(request.reference_for("b", 2))


class EchoIntegrationTest(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.addCleanup(set_language, "en")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name, "test.mkv"))
        make_video(self.path)
        self.pair = EchoCancellation(3, 2)
        self.window = MainWindow(AppSettings(), str(Path(folder.name, "settings.json")))
        self.addCleanup(self.window.close)
        self.window.show()
        self.window.navigationInterface.expand(useAni=False)
        self.page = self.window.transcribe_page
        self.page.add_paths([self.path])
        self.results = self.window.results_page
        self.events = Mock()
        self.events.cancel_requested.return_value = False
        self.heard = []

        def recognize(pieces):
            self.heard.extend(pieces)
            return [PieceTranscript([SubtitleLine(0, 1, "sample")]) for piece in pieces]

        self.request = TranscriptionRequest(audio_tracks={self.path: (2, 3)},
                                            echo_cancellation={self.path: self.pair})
        self.engine = SharedBatches(recognize, self.request, self.events, 2)
        factory = patch("cohere_gui.audio_player._media_player", side_effect=QMediaPlayer)
        self.factory = factory.start()
        self.addCleanup(factory.stop)

    def dialog(self):
        return AudioTrackDialog(self.window, MediaItem(self.path), audio_tracks(self.path))

    def test_choose_both_roles_and_optional_reference(self):
        for lang in UI_LANGUAGES:
            set_language(lang)
            dialog = self.dialog()
            dialog.show()
            APP.processEvents()
            self.assertFalse(dialog.aec.isChecked())
            dialog.aec.click()
            self.assertFalse(dialog.yesButton.isEnabled())
            self.assertIsNone(dialog.microphone.currentData())
            self.assertIsNone(dialog.reference.currentData())
            dialog.microphone.setCurrentIndex(3)
            dialog.reference.setCurrentIndex(3)
            dialog.boxes[3].click()
            self.assertFalse(dialog.yesButton.isEnabled())
            dialog.boxes[3].click()
            dialog.reference.setCurrentIndex(2)
            self.assertFalse(dialog.yesButton.isEnabled())
            dialog.boxes[3].click()
            dialog.boxes[1].click()
            self.assertEqual(dialog.selected_echo(), self.pair)
            self.assertEqual(dialog.selected_tracks(), (3,))
            self.assertIn("Commentary", dialog.reference.currentText())
            self.assertIn("Late", dialog.microphone.currentText())
            self.assertTrue(dialog.yesButton.isEnabled())
            self.assertFalse(dialog.player.has_preview())
            # The scroll area and the outer dialog settle in successive layout passes.
            APP.processEvents()
            self.assertTrue(until(lambda: dialog.buttonGroup.y() > dialog.scroll.geometry().bottom()))
            self.assertEqual(dialog.scroll.horizontalScrollBar().maximum(), 0)
            self.assertEqual(dialog.scroll.verticalScrollBar().maximum(), 0)
            for widget in (dialog.player.slider, dialog.player.speed, dialog.reference, dialog.yesButton):
                self.assertTrue(widget.isVisible())
                self.assertTrue(dialog.widget.rect().contains(widget.mapTo(dialog.widget, widget.rect().bottomRight())))
            self.assertGreater(dialog.player.slider.width(), 40)
            dialog.close()

        def select(dialog):
            dialog.aec.click()
            dialog.boxes[1].click()
            dialog.boxes[2].click()
            dialog.boxes[3].click()
            dialog.microphone.setCurrentIndex(3)
            dialog.reference.setCurrentIndex(2)
            return True

        with patch.object(AudioTrackDialog, "exec", select):
            self.page.track_button.click()
        self.assertEqual(self.page.request().echo_cancellation, self.request.echo_cancellation)
        self.assertEqual(self.page.request().audio_tracks, self.request.audio_tracks)
        self.assertIn("AEC", self.page.file_list.item(0).text())
        self.page.file_list.clear()
        self.page.add_paths([self.path])
        self.assertFalse(self.page.request().echo_cancellation)

    def test_small_track_dialog_scrolls_without_hiding_buttons(self):
        parent = QWidget()
        parent.resize(720, 540)
        parent.show()
        self.addCleanup(parent.close)
        for lang in UI_LANGUAGES:
            set_language(lang)
            dialog = AudioTrackDialog(parent, MediaItem(self.path), audio_tracks(self.path))
            dialog.show()
            APP.processEvents()
            self.assertTrue(parent.rect().contains(dialog.widget.geometry()))
            self.assertEqual(dialog.scroll.horizontalScrollBar().maximum(), 0)
            dialog.aec.click()
            dialog.boxes[3].click()
            dialog.microphone.setCurrentIndex(3)
            dialog.reference.setCurrentIndex(2)
            with patch("cohere_asr.echo.cancel_echo", side_effect=EchoError("ambiguous")):
                dialog.player.toggle.click()
                self.assertTrue(until(lambda: dialog.player._job is None))
            self.assertEqual(dialog.player.message.text(), tr("aec.ambiguous_preview"))
            self.assertNotEqual(dialog.player.message.text(), tr("aec.ambiguous"))
            self.factory.assert_not_called()
            APP.processEvents()
            self.assertTrue(until(lambda: dialog.buttonGroup.y() > dialog.scroll.geometry().bottom()))
            viewport = dialog.scroll.viewport()
            self.assertEqual(dialog.scroll.horizontalScrollBar().maximum(), 0)
            for widget in (dialog.boxes[1], dialog.aec, dialog.microphone, dialog.reference,
                           dialog.player.toggle, dialog.player.speed, dialog.player.message):
                dialog.scroll.ensureWidgetVisible(widget, 0, 0)
                self.assertTrue(widget.isVisible())
                self.assertTrue(viewport.rect().contains(widget.mapTo(viewport, widget.rect().topLeft())))
                self.assertTrue(viewport.rect().contains(widget.mapTo(viewport, widget.rect().bottomRight())))
            for button in (dialog.cancelButton, dialog.yesButton):
                self.assertTrue(button.isEnabled())
                self.assertTrue(parent.rect().contains(button.mapTo(dialog, button.rect().bottomRight())))
            dialog.close()

    def test_before_vad_separate_reference_and_changed_source(self):
        mic, ref = (load_audio(self.path, n) for n in (3, 2))
        cleaned = mic * 0.5
        self.engine.request = replace(self.request, voice_detection=VoiceDetection())
        cancel = Mock(return_value=cleaned)
        detector = Mock(side_effect=lambda audio, *_: [{"start": 0, "end": len(audio)}])
        with patch("cohere_asr.echo.cancel_echo", cancel), \
                patch("cohere_asr.speech_chunks.find_speech", detector):
            self.engine.run([self.path])
            self.events.file_failed.assert_not_called()
            np.testing.assert_array_equal(cancel.call_args.args[0], mic)
            np.testing.assert_array_equal(cancel.call_args.args[1], ref)
            self.assertEqual(cancel.call_count, 1)
            for index, expected in enumerate((ref, cleaned)):
                np.testing.assert_array_equal(detector.call_args_list[index].args[0], expected)
                np.testing.assert_array_equal(self.heard[index].samples, expected)
            raw, processed = [call.args[1] for call in self.events.file_done.call_args_list]
            self.assertIsNone(raw.echo_inputs)
            self.assertEqual(processed.audio_digest, sha256(cleaned).digest())
            for changed in (2, 3):
                make_video(self.path, silent_track=changed)
                with self.assertRaises(AudioChanged):
                    review_wave(self.path, 3, Event(), processed.audio_digest, processed.echo_inputs)
            self.assertEqual(cancel.call_count, 1)

    def test_error_is_localized_and_other_track_continues(self):
        for lang in UI_LANGUAGES:
            set_language(lang)
            for code in ("unrelated", "silent", "ambiguous", "invalid"):
                with self.subTest(language=lang, code=code):
                    worker = TranscribeWorker(Mock(), [self.path], self.request)
                    worker.transcriber.transcribe_files.side_effect = self.run_with_events
                    failures, done = [], []
                    worker.file_failed.connect(lambda index, text: failures.append((index, text)))
                    worker.file_done.connect(done.append)
                    with patch("cohere_asr.echo.cancel_echo", side_effect=EchoError(code)):
                        worker.run()
                    self.assertEqual(failures, [(1, tr("aec." + code))])
                    self.assertEqual([t.audio_track for t in done], [2])

    def run_with_events(self, paths, request, events):
        self.engine.events = events
        self.engine.run(paths)

    def test_cancel_is_not_reported_as_failure(self):
        def interrupt(mic, ref, *, cancelled):
            self.events.cancel_requested.return_value = True
            self.assertTrue(cancelled())
            raise InterruptedError

        with patch("cohere_asr.echo.cancel_echo", interrupt):
            with self.assertRaises(Cancelled):
                self.engine.run([self.path])
        self.events.file_failed.assert_not_called()
        self.events.file_done.assert_not_called()

    def test_preview_off_thread_and_stop_on_change_or_close(self):
        dialog = self.dialog()
        dialog.show()
        dialog.aec.click()
        dialog.boxes[3].click()
        dialog.microphone.setCurrentIndex(3)
        dialog.reference.setCurrentIndex(2)
        player = dialog.player
        seen = []

        def fail(*args, **kwargs):
            seen.append(current_thread())
            error = ValueError()
            error.code = "silent"
            raise error

        with patch("cohere_asr.echo.cancel_echo", fail):
            player.toggle.click()
            self.assertTrue(until(lambda: player._job is None))
            self.assertEqual(player.message.text(), tr("aec.silent"))
            self.assertIsNot(seen[0], main_thread())
            self.factory.assert_not_called()
        with patch("cohere_gui.audio_player.AudioPreparation.start"):
            player.toggle.click()
            first = player._job
            dialog.reference.setCurrentIndex(1)
            self.assertTrue(first.cancelled.is_set())
            player.toggle.click()
            second = player._job
            dialog.reject()
            self.assertTrue(second.cancelled.is_set())

    def test_delayed_microphone_through_dsp_and_both_players(self):
        make_delayed_pair(self.path)
        self.engine.run([self.path])
        self.events.file_failed.assert_not_called()
        results = {call.args[1].audio_track: call.args[1] for call in self.events.file_done.call_args_list}
        cleaned = results[3]
        self.assertEqual(cleaned.duration, 11)
        self.assertEqual(cleaned.echo_reference, 2)
        ref = load_audio(self.path, 2)
        mic = load_audio(self.path, 3)
        self.assertEqual(results[2].audio_digest, sha256(ref).digest())
        audio = np.zeros_like(mic)
        for piece in self.heard:
            if sha256(piece.samples).digest() != results[2].audio_digest:
                start = round(piece.start_seconds * SAMPLING_RATE)
                audio[start:start + len(piece.samples)] = piece.samples
        full = cancel_echo(mic, ref)
        self.assertEqual(sha256(full).digest(), cleaned.audio_digest)
        np.testing.assert_array_equal(audio, full)
        self.assertFalse(audio[:SAMPLING_RATE].any())
        self.assertLess(np.linalg.norm(audio), np.linalg.norm(mic) * 0.7)
        self.assertGreater(np.linalg.norm(audio), 1)
        expected = (np.clip(audio, -1, 1) * 32767).astype("<i2")

        dialog = self.dialog()
        dialog.show()
        dialog.aec.click()
        dialog.boxes[3].click()
        dialog.microphone.setCurrentIndex(3)
        dialog.reference.setCurrentIndex(2)
        self.check_playback(dialog.player, expected)
        dialog.reference.setCurrentIndex(1)
        self.assertFalse(dialog.player.has_preview())
        dialog.close()

        self.window.switchTo(self.results)
        original = replace(cleaned, echo_inputs=None, audio_digest=sha256(mic).digest())
        self.results.add_transcript(original)
        self.results.add_transcript(cleaned)
        self.assertTrue(until(lambda: self.results.isVisible() and self.results.y() == 0))
        self.assertEqual(self.results.horizontalScrollBar().maximum(), 0)
        self.assertEqual(self.results.verticalScrollBar().maximum(), 0)
        self.assertIn("AEC Mic 3 · Ref 2", self.results.file_choice.currentText())
        self.check_playback(self.results.player, expected)
        self.results.player.stop()
        third = replace(original, version=1)
        self.results.add_transcript(third)
        self.assertEqual([t.version for t in self.results.all_transcripts()], [1, 2, 3])
        self.assertNotIn("AEC", self.results.player.track.text())
        for template in (None, "{source}"):
            names = export_base_paths(self.results.all_transcripts(), None, template)
            self.assertEqual(len(set(names.values())), 3)
            self.assertIn("_AEC-mic-3-ref-2", names[cleaned.key])
            self.assertNotIn("AEC", names[original.key])

    def check_playback(self, player, expected):
        self.assertIn("AEC Mic 3 · Ref 2", player.track.text())
        player.toggle.click()
        self.assertTrue(until(lambda: player._loaded), player.message.text())
        player.toggle.click()
        self.assertIsNone(player._player.audioOutput())
        self.assertEqual(player.slider.maximum(), 11000)
        np.testing.assert_array_equal(qt_samples(player._player.sourceDevice().data()), expected)


def make_delayed_pair(path):
    """Track 3 starts a second late, with echo and an independent middle section."""
    rate = SAMPLING_RATE
    rng = np.random.default_rng(7)
    reference = rng.normal(0, 3600, rate * 10).astype(np.int16)
    mic = np.pad(reference[:-1152] // 2, (1152, 0))
    mic[4 * rate:6 * rate] += rng.normal(0, 1400, rate * 2).astype(np.int16)
    with av.open(path, "w") as container:
        tracks = [container.add_stream("pcm_s16le", rate=rate) for _ in range(3)]
        for stream in tracks:
            stream.layout = "mono"
        for stream, samples, start in zip(tracks, (np.zeros(rate, np.int16), reference, mic), (0, rate, rate)):
            frame = av.AudioFrame.from_ndarray(samples[None, :], format="s16", layout="mono")
            frame.sample_rate = rate
            frame.pts = start
            container.mux(stream.encode(frame))
            container.mux(stream.encode(None))
