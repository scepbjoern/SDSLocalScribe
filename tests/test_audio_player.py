"""Offscreen playback with synthetic audio and no audio output device."""

import os
import tempfile
import time
import unittest
import wave
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import av
import numpy as np
from PySide6.QtCore import QBuffer, QIODevice, QSignalBlocker, Qt
from PySide6.QtMultimedia import QAudioDecoder, QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from cohere_asr.audio import SAMPLING_RATE, load_audio
from cohere_asr.request import TranscriptionRequest
from cohere_asr.shared_batches import SharedBatches
from cohere_asr.subtitle_writers import ExportOptions, RENDERERS, WORD_TIMED_RENDERERS, write_subtitles
from cohere_asr.transcript import PieceTranscript, SubtitleLine, Transcript
from cohere_gui.i18n import set_language, tr
from cohere_gui.results_page import PLAY_COLUMN, ResultsPage
from cohere_gui.review_audio import review_wave
from cohere_gui.widgets import select_by_data
from tests.synthetic_media import make_video

APP = QApplication.instance() or QApplication([])


def until(condition):
    deadline = time.monotonic() + 5
    while not condition() and time.monotonic() < deadline:
        APP.processEvents()
        time.sleep(0.005)
    return condition()


def qt_samples(data):
    """Decode exactly what we handed the player, without routing sound to a device."""
    source = QBuffer()
    source.setData(data)
    source.open(QIODevice.OpenModeFlag.ReadOnly)
    decoder = QAudioDecoder()
    chunks, done = [], []

    def read():
        buffer = decoder.read()
        chunks.append(bytes(buffer.data()))

    decoder.bufferReady.connect(read)
    decoder.finished.connect(lambda: done.append(True))
    decoder.setSourceDevice(source)
    decoder.start()
    if not until(lambda: done):
        raise AssertionError(decoder.errorString())
    return np.frombuffer(b"".join(chunks), dtype="<i2")


class ReviewAudioTest(unittest.TestCase):
    def setUp(self):
        set_language("en")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name, "Zürich 音軌.mkv"))
        make_video(self.path)
        self.page = ResultsPage()
        self.page.resize(900, 800)
        self.page.show()
        self.addCleanup(self.page.close)
        self.table = self.page.table
        self.controls = self.page.player
        # Exercise Qt's real media backend but never create QAudioOutput.
        factory = patch("cohere_gui.audio_player._media_player", side_effect=QMediaPlayer)
        self.create = factory.start()
        self.addCleanup(factory.stop)
        self.select(3)

    def select(self, number):
        start = 2 if number == 3 else 0
        digest = sha256(load_audio(self.path, number)).digest()
        result = Transcript(self.path, "en", start + 1, [SubtitleLine(start, start + 0.9, "Test")], number, digest)
        self.page.add_transcript(result)
        select_by_data(self.page.file_choice, result.key)
        APP.processEvents()
        return result

    def click(self, row, column):
        pos = self.table.visualItemRect(self.table.item(row, column)).center()
        QTest.mouseClick(self.table.viewport(), Qt.MouseButton.LeftButton, pos=pos)

    def test_player_delivers_only_requested_tone_on_its_own_timeline(self):
        for track in (3, 2, 1):
            with self.subTest(track=track):
                result = self.select(track)
                self.assertIsNone(self.controls._player)
                self.assertIsNone(self.controls._job)
                self.assertIs(self.controls.transcript, result)
                self.click(0, PLAY_COLUMN)
                self.assertTrue(until(lambda: self.controls._loaded))
                player = self.controls._player
                self.assertIsNone(player.audioOutput())
                self.assertEqual(len(player.audioTracks()), 1)
                self.assertTrue(until(lambda: player.position() > result.lines[0].start * 1000))
                self.controls.toggle.click()
                self.assertEqual(player.playbackState(), QMediaPlayer.PlaybackState.PausedState)
                samples = qt_samples(player.sourceDevice().data())
                self.assertEqual(len(samples), SAMPLING_RATE * result.duration)
                self.assertFalse(samples[:-SAMPLING_RATE].any())
                self.assertEqual(np.argmax(np.abs(np.fft.rfft(samples[-SAMPLING_RATE:]))), 220 * track)

    def test_seek_pause_rate_end_and_switch(self):
        p = self.controls
        p.slider.setValue(2250)
        self.assertEqual(self.table.active_row, 0)
        self.create.assert_not_called()
        p.toggle.click()
        self.assertTrue(until(lambda: p._loaded))
        p.toggle.click()
        player = p._player
        p.back.click()
        self.assertEqual(player.position(), 0)
        self.assertEqual(self.table.active_row, -1)
        self.assertEqual(p.clock.text(), "00:00 / 00:03")
        p.speed.setCurrentIndex(0)
        self.assertAlmostEqual(player.playbackRate(), 0.75)
        p.speed.setCurrentIndex(1)
        self.assertAlmostEqual(player.playbackRate(), 1.0)
        p.slider.setValue(2700)
        self.assertEqual(player.position(), 2700)
        p.toggle.click()
        self.assertTrue(until(lambda: not p._playing))
        self.assertEqual(p.slider.value(), 3000)
        p.toggle.click()
        self.assertTrue(until(lambda: 0 < player.position() < 2000))
        self.page.add_transcript(Transcript("other.wav", "en", 5.0, []))
        self.assertIs(p._player, player)
        self.page.file_choice.setCurrentIndex(1)
        self.assertEqual(player.playbackState(), QMediaPlayer.PlaybackState.StoppedState)
        self.assertIsNone(p._player)
        self.assertEqual(p.slider.value(), 0)
        self.assertEqual(self.table.active_row, -1)

    def test_late_preparation_cannot_start_after_switch_or_close(self):
        with patch("cohere_gui.audio_player.AudioPreparation.start"):
            p = self.controls
            p.toggle.click()
            first = p._job
            self.select(2)
            self.assertTrue(first.cancelled.is_set())
            p.toggle.click()
            second = p._job
            first.ready.emit(review_wave(self.path, 3, Event(), first.digest), False)
            APP.processEvents()
            self.assertIs(p._job, second)
            self.page.close()
            self.assertTrue(second.cancelled.is_set())
            second.ready.emit(review_wave(self.path, 2, Event(), second.digest), False)
            APP.processEvents()
            self.create.assert_not_called()

    def test_background_result_for_same_file_does_not_redirect_playback(self):
        playing = self.controls.transcript
        self.controls.toggle.click()
        self.assertTrue(until(self.controls.is_playing))
        player = self.controls._player
        other = Transcript(self.path, "en", 1, [], 2, sha256(load_audio(self.path, 2)).digest())
        self.page.add_transcript(other)
        self.assertIs(self.controls._player, player)
        self.assertIs(self.controls.transcript, playing)
        self.assertTrue(self.controls.is_playing())
        select_by_data(self.page.file_choice, other.key)
        self.assertEqual(player.playbackState(), QMediaPlayer.PlaybackState.StoppedState)
        self.assertIs(self.controls.transcript, other)
        self.assertIsNone(self.controls._player)

    def test_time_edit_updates_highlight_and_jump_and_keeps_selection(self):
        result = self.select(3)
        result.lines.append(SubtitleLine(2.6, 2.9, "Second"))
        self.page.add_transcript(result)
        self.controls.seek(2050)
        self.assertEqual(self.table.active_row, 0)
        self.table.item(0, 0).setText("00:02.200")
        self.assertEqual(self.table.active_row, -1)
        self.table.selectRow(1)
        self.click(0, PLAY_COLUMN)
        self.assertEqual(self.controls.slider.value(), 2200)
        self.assertEqual(self.table.currentRow(), 1)
        self.assertEqual(self.table.active_row, 0)
        self.assertTrue(until(lambda: self.controls._loaded))
        self.controls.toggle.click()
        self.click(1, 2)
        pos = self.table.visualItemRect(self.table.item(1, 2)).center()
        QTest.mouseDClick(self.table.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        editor = self.table.findChild(QLineEdit)
        self.assertIsNotNone(editor)
        editor.setText("In progress")
        self.controls.seek(0)
        self.controls.seek(2250)
        self.assertEqual(editor.text(), "In progress")
        self.assertEqual(self.table.currentRow(), 1)
        QTest.keyClick(editor, Qt.Key.Key_Return)
        APP.processEvents()  # Qt queues the delegate's commit on Return.
        self.assertEqual(result.lines[1].text, "In progress")

    def test_missing_empty_or_remote_audio_never_falls_back(self):
        for path, number in ((self.path, 4), (self.path, 2), (self.path + ".missing", 1),
                             ("https://example.invalid/audio.wav", 1), ("//server/share/a.wav", 1)):
            with self.subTest(path=path, number=number):
                make_video(self.path, empty_track=2)
                self.page.add_transcript(Transcript(path, "en", 1, [], number, b"synthetic"))
                self.controls.toggle.click()
                self.assertTrue(until(lambda: not self.controls._playing))
                self.assertEqual(self.controls.message.text(), tr("player.unavailable"))
                self.assertTrue(self.controls.message.isVisible())
                self.create.assert_not_called()

    def test_no_device_still_allows_edit_and_export(self):
        self.create.side_effect = RuntimeError
        self.controls.toggle.click()
        self.assertTrue(until(lambda: not self.controls._playing))
        self.assertEqual(self.controls.message.text(), tr("player.output"))
        self.table.item(0, 2).setText("Edited")
        exported = []
        self.page.export_requested.connect(exported.extend)
        self.page.export_current.click()
        self.assertEqual(exported[0].lines[0].text, "Edited")

    def test_active_row_scroll_and_back_on_a_long_timeline(self):
        lines = [SubtitleLine(i, i + 1, "Test") for i in range(3000)]
        self.page.add_transcript(Transcript("long.wav", "en", 3000, lines))
        self.table.selectRow(0)
        self.controls.slider.setValue(2950000)
        self.controls.back.click()
        APP.processEvents()
        self.assertEqual(self.controls.clock.text(), "49:05 / 50:00")
        self.assertEqual(self.table.active_row, 2945)
        self.assertEqual(self.table.currentRow(), 0)
        rect = self.table.visualItemRect(self.table.item(2945, 2))
        self.assertTrue(self.table.viewport().rect().contains(rect.center()))
        self.create.assert_not_called()

    def test_backend_error_stops_playback_and_clears_highlight(self):
        self.click(0, PLAY_COLUMN)
        self.assertTrue(until(lambda: self.controls._loaded))
        player = self.controls._player
        player.errorOccurred.emit(QMediaPlayer.Error.ResourceError, "")
        self.assertEqual(player.playbackState(), QMediaPlayer.PlaybackState.StoppedState)
        self.assertIsNone(self.controls._player)
        self.assertEqual(self.table.active_row, -1)
        self.assertTrue(self.controls.message.isVisible())

    def test_changed_duration_cannot_play_or_start_a_different_track(self):
        digest = sha256(load_audio(self.path, 2)).digest()
        self.page.add_transcript(Transcript(self.path, "en", 3.0, [], 2, digest))
        self.controls.toggle.click()
        self.assertTrue(until(lambda: not self.controls._playing))
        self.assertEqual(self.controls.message.text(), tr("player.changed"))
        self.create.assert_not_called()

    def test_same_length_replacement_is_rejected_on_new_preparation(self):
        events = Mock()
        events.cancel_requested.return_value = False
        request = TranscriptionRequest(language="en", audio_tracks={self.path: 3})
        line = SubtitleLine(2.0, 2.8, "Sample")
        with patch("av.open", wraps=av.open) as opened:
            SharedBatches(lambda pieces: [PieceTranscript([line])], request, events, 1).run([self.path])
            self.assertEqual(opened.call_count, 1)
        result = events.file_done.call_args.args[1]
        self.assertNotIn("audio_digest", repr(result))
        self.assertEqual(result.audio_digest, sha256(load_audio(self.path, 3)).digest())
        self.page.add_transcript(result)
        self.click(0, PLAY_COLUMN)
        self.assertTrue(until(lambda: self.controls._loaded))
        self.controls.stop()
        self.create.reset_mock()
        make_video(self.path, silent_track=3)
        self.assertEqual(len(load_audio(self.path, 3)), result.duration * SAMPLING_RATE)
        with patch("av.open", wraps=av.open) as opened:
            self.click(0, PLAY_COLUMN)
            self.assertTrue(until(lambda: not self.controls._playing))
            self.assertEqual(opened.call_count, 1)
        self.create.assert_not_called()
        self.assertEqual(self.controls.message.text(), tr("player.changed"))
        self.table.item(0, 2).setText("Änderung 音軌")
        exported = []
        self.page.export_requested.connect(exported.extend)
        self.page.export_current.click()
        self.assertIs(exported[0], result)
        self.assertEqual(exported[0].lines[0].text, "Änderung 音軌")
        for renderers in (RENDERERS, WORD_TIMED_RENDERERS):
            files = write_subtitles(exported, ExportOptions(list(renderers), renderers=renderers))
            for filename, render in zip(files, renderers.values()):
                expected = render(replace(result, audio_digest=b""))
                self.assertEqual(Path(filename).read_text(encoding="utf-8"), expected)

    def test_missing_digest_cannot_bypass_the_audio_check(self):
        self.page.add_transcript(replace(self.controls.transcript, audio_digest=b""))
        self.click(0, PLAY_COLUMN)
        self.assertTrue(until(lambda: not self.controls._playing))
        self.assertEqual(self.controls.message.text(), tr("player.unavailable"))
        self.create.assert_not_called()

    def begin_edit(self, text, row=0, column=2):
        self.click(row, column)
        pos = self.table.visualItemRect(self.table.item(row, column)).center()
        QTest.mouseDClick(self.table.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        editor = self.table.indexWidget(self.table.currentIndex())
        self.assertIsInstance(editor, QLineEdit)
        editor.setText(text)
        return editor

    def long_result(self):
        path = str(Path(self.path).with_suffix(".wav"))
        with wave.open(path, "wb") as output:
            output.setparams((1, 2, SAMPLING_RATE, 0, "NONE", ""))
            output.writeframes(bytes(120 * SAMPLING_RATE * 2))
        lines = [SubtitleLine(i, i + 1, "Test") for i in range(120)]
        return Transcript(path, "en", 120, lines, audio_digest=sha256(load_audio(path)).digest())

    def start_review(self, result, state):
        self.controls.stop()
        self.page.add_transcript(result)
        APP.processEvents()
        if state == "initial":
            self.assertIsNone(self.controls._player)
        else:
            self.controls.toggle.click()
            self.assertTrue(until(lambda: self.controls._loaded))
            if state == "paused":
                self.controls.toggle.click()
                self.assertEqual(self.controls._player.playbackState(), QMediaPlayer.PlaybackState.PausedState)
            else:
                self.assertEqual(self.controls._player.playbackState(), QMediaPlayer.PlaybackState.PlayingState)
        self.table.scrollToItem(self.table.item(91, 2), self.table.ScrollHint.PositionAtCenter)
        APP.processEvents()
        self.assertGreater(self.table.verticalScrollBar().value(), 70)

    def test_play_click_from_editor_uses_original_row_and_edited_start(self):
        source = self.long_result()
        for state in ("initial", "paused", "playing"):
            for column, value in ((2, "Grüezi 音軌"), (0, "0:01:31.375")):
                for target in (91, 92):
                    with self.subTest(state=state, column=column, target=target):
                        result = replace(source, lines=[replace(line) for line in source.lines])
                        self.start_review(result, state)
                        editor = self.begin_edit(value, 91, column)
                        self.assertTrue(editor.hasFocus())
                        pos = self.table.visualItemRect(self.table.item(target, PLAY_COLUMN)).center()
                        self.assertTrue(self.table.viewport().rect().contains(pos))
                        expected = 91375 if target == 91 and column == 0 else target * 1000
                        with patch.object(self.controls, "play_at", wraps=self.controls.play_at) as play:
                            QTest.mouseClick(self.table.viewport(), Qt.MouseButton.LeftButton, pos=pos)
                            play.assert_called_once_with(expected)
                        self.assertFalse(self.table.is_editing())
                        self.assertEqual(self.table.item(91, column).text(), value)
                        self.assertTrue(until(lambda: self.controls._loaded))
                        player = self.controls._player
                        self.assertEqual(player.playbackState(), QMediaPlayer.PlaybackState.PlayingState)
                        self.assertTrue(until(lambda: expected <= player.position() < expected + 500))
                        self.assertEqual(self.table.currentRow(), 91)

    def test_another_result_does_not_interrupt_an_active_edit(self):
        result = self.controls.transcript
        text = "Zürich – 校對 🎧"
        editor = self.begin_edit(text)
        other = Transcript(str(Path(self.path).parent / "other" / Path(self.path).name), "en", 1.0,
                           [SubtitleLine(0, 1, "Second")], 2)
        self.page.add_transcript(other)
        APP.processEvents()
        self.assertIs(self.controls.transcript, result)
        self.assertEqual(self.page.file_choice.currentData(), result.key)
        self.assertEqual(self.page.file_choice.count(), 2)
        self.assertTrue(editor.isVisible())
        self.assertEqual(editor.text(), text)
        QTest.keyClick(editor, Qt.Key.Key_Return)
        APP.processEvents()
        self.page.file_choice.setCurrentIndex(1)
        self.assertEqual(other.lines[0].text, "Second")
        self.page.file_choice.setCurrentIndex(0)
        self.assertEqual(result.lines[0].text, text)
        self.assertEqual(self.table.item(0, 2).text(), text)

    def test_rerun_preserves_active_editor_and_commits_only_to_previous_version(self):
        previous = self.controls.transcript
        editor = self.begin_edit("Grüezi")
        replacement = replace(previous, lines=[replace(previous.lines[0])])
        self.page.add_transcript(replacement)
        self.assertIs(self.controls.transcript, previous)
        self.assertTrue(self.table.is_editing())
        QTest.keyClick(editor, Qt.Key.Key_Return)
        APP.processEvents()
        self.assertEqual(replacement.version, 2)
        select_by_data(self.page.file_choice, replacement.key)
        self.assertEqual(previous.lines[0].text, "Grüezi")
        self.assertEqual(replacement.lines[0].text, "Test")
        self.assertIs(self.controls.transcript, replacement)
        self.assertFalse(self.table.is_editing())

    def test_finishing_an_edit_does_not_scroll_to_an_idle_position(self):
        source = self.long_result()
        for state in ("initial", "paused"):
            for column, value in ((0, "0:01:31.375"), (2, "Edited")):
                with self.subTest(state=state, column=column):
                    result = replace(source, lines=[replace(line) for line in source.lines])
                    self.start_review(result, state)
                    editor = self.begin_edit(value, 91, column)
                    before = self.table.verticalScrollBar().value()
                    QTest.keyClick(editor, Qt.Key.Key_Return)
                    self.assertTrue(until(lambda: not self.table.is_editing()))
                    APP.processEvents()
                    self.assertEqual(self.table.verticalScrollBar().value(), before)
                    self.assertEqual(self.table.item(91, column).text(), value)
                    self.assertFalse(self.controls.is_playing())

    def test_follow_resumes_when_the_editor_closes_without_another_tick(self):
        result = self.long_result()
        self.page.add_transcript(result)
        self.controls.toggle.click()
        self.assertTrue(until(self.controls.is_playing))
        editor = self.begin_edit("Änderung")
        self.controls.seek(58000)
        self.assertEqual(self.table.active_row, 58)
        self.assertEqual(self.table.verticalScrollBar().value(), 0)
        with QSignalBlocker(self.controls._player):
            QTest.keyClick(editor, Qt.Key.Key_Return)
            self.assertTrue(until(lambda: self.table.verticalScrollBar().value() > 0))
        rect = self.table.visualItemRect(self.table.item(58, 2))
        self.assertTrue(self.table.viewport().rect().contains(rect.center()))
        self.assertEqual(self.table.currentRow(), 0)
        self.assertTrue(self.table.item(0, 2).isSelected())
        self.assertEqual(result.lines[0].text, "Änderung")

    def test_close_stops_a_playing_result(self):
        self.controls.toggle.click()
        self.assertTrue(until(lambda: self.controls._loaded))
        player = self.controls._player
        self.page.close()
        self.assertEqual(player.playbackState(), QMediaPlayer.PlaybackState.StoppedState)
        self.assertIsNone(self.controls._player)
