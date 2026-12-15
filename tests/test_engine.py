# coding:utf-8
"""Engine tests that need no model. Run from the repo root: python -m unittest discover tests"""

import os
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from unittest import mock

import numpy as np

from cohere_asr.audio import SAMPLING_RATE
from cohere_asr.chinese_script import ChineseScript, convert_lines
from cohere_asr import model_files
from cohere_asr.model_ids import TESTED_REVISIONS, is_cohere_model
from cohere_asr.script_language import guess_language_from_text
from cohere_asr.runaway_repeats import MAX_REPEATS, trim_runaway_repeats
from cohere_asr.speech_chunks import MAX_PIECE_SECONDS, AudioPiece, _pack_regions, split_at_quiet_middle, split_into_pieces
from cohere_asr.subtitle_writers import (RENDERERS, SUBTITLE_FORMATS, WORD_TIMED_RENDERERS, ExportOptions,
                                         existing_targets, unique_base_paths, write_subtitles)
from cohere_asr.timecode import split_time
from cohere_asr.timed_words import words_from_alignment
from cohere_asr.transcript import PieceTranscript, SubtitleLine, TimedWord, Transcript
from cohere_asr.word_grouping import LineStyle, group_words_into_lines


def word(text, start, end):
    return TimedWord(start=start, end=end, text=text)


class WordsFromAlignmentTest(unittest.TestCase):
    def test_offsets_times_by_piece_start(self):
        alignment = {"text": "Hello there.", "chunks": [
            {"text": "Hello", "timestamp": (0.5, 0.9)},
            {"text": "there.", "timestamp": (1.0, 1.4)},
        ]}
        words = words_from_alignment(alignment, offset_seconds=10.0)
        self.assertEqual([(w.text, w.start, w.end) for w in words],
                         [("Hello", 10.5, 10.9), (" there.", 11.0, 11.4)])

    def test_reattaches_punctuation_the_aligner_dropped(self):
        alignment = {"text": "你好，世界。", "chunks": [
            {"text": "你好", "timestamp": (0.0, 0.5)},
            {"text": "世界", "timestamp": (0.6, 1.0)},
        ]}
        words = words_from_alignment(alignment, offset_seconds=0.0)
        self.assertEqual([w.text for w in words], ["你好，", "世界。"])

    def test_keeps_transcript_spacing_whatever_the_language(self):
        # English transcribed as Japanese: the aligner returns subword pieces without spaces.
        alignment = {"text": "Their thermal", "chunks": [
            {"text": "Their", "timestamp": (0.0, 0.3)},
            {"text": "ther", "timestamp": (0.3, 0.5)},
            {"text": "mal", "timestamp": (0.5, 0.7)},
        ]}
        words = words_from_alignment(alignment, offset_seconds=0.0)
        self.assertEqual(group_words_into_lines(words)[0].text, "Their thermal")

    def test_an_untimed_last_word_keeps_its_space(self):
        alignment = {"text": "Good morning everyone.", "chunks": [{"text": "Good", "timestamp": (0.0, 0.3)}]}
        words = words_from_alignment(alignment, offset_seconds=0.0)
        self.assertEqual("".join(w.text for w in words), "Good morning everyone.")

    def test_keeps_text_before_the_first_timed_word(self):
        alignment = {"text": "「はい」と言った。", "chunks": [
            {"text": "はい", "timestamp": (0.0, 0.3)},
            {"text": "言った", "timestamp": (0.4, 0.8)},
        ]}
        words = words_from_alignment(alignment, offset_seconds=0.0)
        self.assertEqual("".join(w.text for w in words), "「はい」と言った。")


class GroupWordsTest(unittest.TestCase):
    def test_breaks_after_sentence_end(self):
        words = [word("One", 0, 0.5), word(" two.", 0.5, 1.2), word(" Three", 1.3, 1.8)]
        lines = group_words_into_lines(words)
        self.assertEqual([line.text for line in lines], ["One two.", "Three"])
        self.assertEqual((lines[0].start, lines[0].end), (0, 1.2))

    def test_breaks_at_long_silence(self):
        words = [word("a", 0, 0.2), word(" b", 3.0, 3.2)]
        self.assertEqual(len(group_words_into_lines(words)), 2)

    def test_overlong_line_splits_at_last_punctuation(self):
        # 8 s of speech with no pause: the 7 s limit forces a cut, placed after the comma.
        words = [word("在俄亥", 0, 2), word("俄州，", 2, 4), word("辛辛", 4, 6), word("纳提", 6, 8)]
        lines = group_words_into_lines(words)
        self.assertEqual([line.text for line in lines], ["在俄亥俄州，", "辛辛纳提"])

    def test_joins_chinese_without_spaces(self):
        words = [word("你好", 0, 0.5), word("世界", 0.5, 1.0)]
        self.assertEqual(group_words_into_lines(words)[0].text, "你好世界")

    def test_a_held_note_breaks_speech_but_not_a_song(self):
        # The aligner ends a held word early, so a sung line shows a gap that is no pause.
        words = [word("言ってしま", 0, 1.0), word("えば、", 2.1, 2.6)]
        self.assertEqual(len(group_words_into_lines(words, LineStyle.SPEECH)), 2)
        self.assertEqual([line.text for line in group_words_into_lines(words, LineStyle.SONG)], ["言ってしまえば、"])


class SplitIntoPiecesTest(unittest.TestCase):
    def test_long_audio_is_cut_at_the_quiet_moment_near_the_limit(self):
        audio = np.ones(70 * SAMPLING_RATE, dtype=np.float32)
        audio[28 * SAMPLING_RATE:28 * SAMPLING_RATE + 640] = 0.0  # a 40 ms pause at 28 s
        pieces = split_into_pieces(audio, voice_detection=None)
        self.assertTrue(all(len(p.samples) <= MAX_PIECE_SECONDS * SAMPLING_RATE for p in pieces))
        self.assertAlmostEqual(pieces[1].start_seconds, 28.0, delta=0.05)
        self.assertEqual(sum(len(p.samples) for p in pieces), len(audio))

    def test_speech_probabilities_match_silero_sequence_model(self):
        from cohere_asr.voice_detection import _sequence_model, speech_probabilities
        audio = np.random.default_rng(0).normal(0, 0.1, 16000 * 40).astype(np.float32)
        seen = []
        ours = speech_probabilities(audio, seen.append)
        np.testing.assert_array_equal(ours, _sequence_model().audio_forward(audio))
        self.assertEqual(seen[-1], 1.0)
        self.assertEqual(seen, sorted(seen))

    def test_packs_nearby_speech_up_to_limit(self):
        regions = [{"start": 0, "end": 10}, {"start": 15, "end": 25}, {"start": 40, "end": 50}]
        self.assertEqual(_pack_regions(regions, max_samples=30), [(0, 25), (40, 50)])


class ChineseScriptTest(unittest.TestCase):
    def test_converts_to_taiwan_traditional(self):
        lines = [SubtitleLine(0, 1, "软件视频", [word("软件", 0, 0.5), word("视频", 0.5, 1)])]
        converted = convert_lines(lines, ChineseScript.TRADITIONAL)[0]
        self.assertEqual(converted.text, "軟體影片")
        self.assertEqual([w.text for w in converted.words], ["軟體", "影片"])


class SubtitleWritersTest(unittest.TestCase):
    def setUp(self):
        self.transcript = Transcript(
            source_path="/videos/talk.mp4", language="en", duration=5.0,
            lines=[SubtitleLine(0.5, 2.25, "Hello there."), SubtitleLine(3661.0, 3662.5, "One {two}")],
        )

    def test_srt(self):
        self.assertEqual(
            RENDERERS["srt"](self.transcript),
            "1\n00:00:00,500 --> 00:00:02,250\nHello there.\n\n2\n01:01:01,000 --> 01:01:02,500\nOne {two}\n",
        )

    def test_vtt_uses_dot_and_header(self):
        vtt = RENDERERS["vtt"](self.transcript)
        self.assertTrue(vtt.startswith("WEBVTT\n"))
        self.assertIn("00:00:00.500 --> 00:00:02.250\nHello there.", vtt)

    def test_lrc_counts_minutes_past_an_hour(self):
        self.assertIn("[61:01.00]One {two}", RENDERERS["lrc"](self.transcript))

    def test_ass_escapes_override_braces(self):
        ass = RENDERERS["ass"](self.transcript)
        self.assertIn("Dialogue: 0,1:01:01.00,1:01:02.50,Default,,0,0,0,,One (two)", ass)

    def test_every_format_renders(self):
        self.assertEqual(SUBTITLE_FORMATS, ["srt", "vtt", "txt", "lrc", "ass", "smi"])
        for subtitle_format in SUBTITLE_FORMATS:
            self.assertIn("Hello there.", RENDERERS[subtitle_format](self.transcript))

    def test_output_next_to_source_or_in_chosen_folder(self):
        self.assertEqual(unique_base_paths(["/videos/talk.mp4"], "/out"), [os.path.join("/out", "talk")])
        self.assertEqual(unique_base_paths(["/videos/talk.mp4"], None), [os.path.join(os.path.abspath("/videos"), "talk")])

    def test_sources_sharing_a_name_do_not_overwrite_each_other(self):
        bases = unique_base_paths(["/a/talk.wav", "/b/talk.mp4", "/c/TALK.mp3"], "/out")
        self.assertEqual(len(set(map(os.path.normcase, bases))), 3)
        self.assertEqual(bases[1], os.path.join("/out", "talk (2)"))

    def test_existing_targets_lists_the_files_an_export_would_replace(self):
        with tempfile.TemporaryDirectory() as folder:
            options = ExportOptions(["srt", "txt"], folder)
            self.assertEqual(existing_targets([self.transcript], options), [])
            write_subtitles([self.transcript], ExportOptions(["srt"], folder))
            self.assertEqual([os.path.basename(p) for p in existing_targets([self.transcript], options)], ["talk.srt"])

    def test_track_names_cannot_replace_sources_with_matching_suffixes(self):
        first = Transcript("talk.mkv", "en", 1, [], 1)
        second = Transcript("talk.mkv", "en", 1, [], 2)
        other = Transcript("talk_track-2.wav", "en", 1, [], 1)
        with tempfile.TemporaryDirectory() as folder:
            options = ExportOptions(["srt"], folder)
            results = [first, second, other]
            written = write_subtitles(results, options)
            self.assertEqual([Path(path).name for path in written],
                             ["talk.srt", "talk_track-2.srt", "talk_track-2 (2).srt"])
            for result, path in zip(results, written):
                self.assertEqual(existing_targets([result], options, results), [path])

    def test_exporting_one_recording_keeps_the_name_it_gets_among_all_of_them(self):
        first = Transcript("/a/talk.wav", "en", 1.0, [SubtitleLine(0.0, 1.0, "first")])
        second = Transcript("/b/talk.mp4", "en", 1.0, [SubtitleLine(0.0, 1.0, "second")])
        with tempfile.TemporaryDirectory() as folder:
            options = ExportOptions(["srt"], folder)
            write_subtitles([first, second], options)
            written = write_subtitles([second], options, named_among=[first, second])
            self.assertEqual([os.path.basename(path) for path in written], ["talk (2).srt"])
            with open(os.path.join(folder, "talk.srt"), encoding="utf-8") as kept:
                self.assertIn("first", kept.read())

    def test_vtt_shows_typed_markup_characters_as_written(self):
        transcript = Transcript("/videos/talk.mp4", "en", 5.0, [SubtitleLine(0.0, 1.0, "Type <Enter> now & wait.")])
        self.assertIn("Type &lt;Enter&gt; now &amp; wait.", RENDERERS["vtt"](transcript))

    def test_lines_cleared_in_the_table_are_not_exported(self):
        transcript = Transcript("/videos/talk.mp4", "en", 5.0, [SubtitleLine(0.0, 1.0, "kept"), SubtitleLine(1.0, 2.0, " ")])
        with tempfile.TemporaryDirectory() as folder:
            [path] = write_subtitles([transcript], ExportOptions(["txt"], folder))
            with open(path, encoding="utf-8") as written:
                self.assertEqual(written.read(), "kept\n")

    def test_a_failed_write_leaves_the_old_file_whole(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as folder:
            options = ExportOptions(["srt"], folder)
            [path] = write_subtitles([self.transcript], options)
            with mock.patch.dict(RENDERERS, {"srt": lambda transcript: "x" * 10 + "\ud800"}):
                with self.assertRaises(UnicodeEncodeError):
                    write_subtitles([self.transcript], options)
            with open(path, encoding="utf-8") as kept:
                self.assertIn("Hello there.", kept.read())
            self.assertEqual(os.listdir(folder), ["talk.srt"])

    def test_write_subtitles_writes_each_format_with_its_encoding(self):
        with tempfile.TemporaryDirectory() as folder:
            written = write_subtitles([self.transcript], ExportOptions(["srt", "txt"], folder, "utf-8-sig"))
            self.assertEqual([os.path.basename(path) for path in written], ["talk.srt", "talk.txt"])
            with open(written[1], "rb") as text_file:
                self.assertEqual(text_file.read(), b"\xef\xbb\xbfHello there.\nOne {two}\n")


class WordTimedWritersTest(unittest.TestCase):
    def setUp(self):
        self.line = SubtitleLine(1.0, 2.5, "Hello there", [word("Hello", 1.0, 1.5), word(" there", 1.75, 2.5)])
        self.transcript = Transcript("/music/song.mp3", "en", 5.0, [self.line])

    def test_karaoke_ass_fills_each_word_from_its_start_after_a_lead_in(self):
        ass = WORD_TIMED_RENDERERS["ass"](self.transcript)
        self.assertIn("Dialogue: 0,0:00:00.40,0:00:02.50,Default,,0,0,0,,{\\k60}{\\kf75}Hello{\\kf75} there", ass)

    def test_word_timed_lrc_puts_a_time_before_every_word(self):
        lrc = WORD_TIMED_RENDERERS["lrc"](self.transcript)
        self.assertIn("[00:01.00]<00:01.00>Hello<00:01.75> there<00:02.50>\n", lrc)

    def test_an_edited_line_spreads_its_new_text_over_its_time(self):
        self.line.text = "Hi there friend"
        lrc = WORD_TIMED_RENDERERS["lrc"](self.transcript)
        self.assertIn("[00:01.00]<00:01.00>Hi<00:01.50> there<00:02.00> friend<00:02.50>\n", lrc)

    def test_other_formats_stay_line_timed(self):
        for subtitle_format in ("srt", "vtt", "txt", "smi"):
            self.assertIs(WORD_TIMED_RENDERERS[subtitle_format], RENDERERS[subtitle_format])


class TimecodeTest(unittest.TestCase):
    def test_splits_and_rounds_to_the_unit(self):
        self.assertEqual(tuple(split_time(3661.5, 1000)), (1, 1, 1, 500))
        self.assertEqual(tuple(split_time(59.996, 100)), (0, 1, 0, 0))
        self.assertEqual(tuple(split_time(-3, 100)), (0, 0, 0, 0))


class LoadAudioTest(unittest.TestCase):
    def test_audio_order_metadata_and_delayed_track(self):
        from cohere_asr.audio import AudioTrack, AudioTrackError, audio_tracks, load_audio
        from tests.synthetic_media import make_video
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "tracks.mkv")
            make_video(path)
            self.assertEqual(audio_tracks(path), [AudioTrack(1, "", ""), AudioTrack(2, "Commentary", "eng"),
                                                  AudioTrack(3, "Late", "")])
            np.testing.assert_array_equal(load_audio(path), load_audio(path, 1))
            for number, delay in ((1, 0), (2, 0), (3, 2)):
                samples = load_audio(path, number)
                self.assertEqual(len(samples), (delay + 1) * SAMPLING_RATE)
                self.assertFalse(samples[:delay * SAMPLING_RATE].any())
                spectrum = np.abs(np.fft.rfft(samples[-SAMPLING_RATE:]))
                self.assertEqual(spectrum.argmax(), number * 220)
            for number in (0, -1, 4):
                with self.assertRaises(AudioTrackError):
                    load_audio(path, number)

    def test_sound_that_starts_late_in_a_video_keeps_its_place(self):
        import av
        from cohere_asr.audio import load_audio
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "late.mkv")
            with av.open(path, "w") as container:
                video = container.add_stream("mpeg4", rate=10)
                video.width, video.height = 64, 64
                audio = container.add_stream("pcm_s16le", rate=SAMPLING_RATE)
                audio.layout = "mono"
                for index in range(30):
                    frame = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), np.uint8), format="rgb24")
                    frame.pts = index
                    container.mux(video.encode(frame))
                container.mux(video.encode(None))
                tone = (np.sin(np.arange(SAMPLING_RATE) / 5) * 20000).astype(np.int16).reshape(1, -1)
                sound = av.AudioFrame.from_ndarray(tone, format="s16", layout="mono")
                sound.sample_rate = SAMPLING_RATE
                sound.pts = 2 * SAMPLING_RATE  # in 1/16000 s: the sound starts 2 s in
                container.mux(audio.encode(sound))
                container.mux(audio.encode(None))
            samples = load_audio(path)
        first_sound = int(np.argmax(np.abs(samples) > 0.1)) / SAMPLING_RATE
        self.assertAlmostEqual(first_sound, 2.0, delta=0.1)

    def test_an_mp3_with_a_tag_at_its_end_still_loads(self):
        # Some MP3s end in an APEv2 tag holding a cover image. The demuxer reads it as audio: most of it
        # fails to decode, and a stray piece can decode as a frame in another format. Players skip both.
        from cohere_asr.audio import load_audio
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "tagged.mp3")
            audio = _mp3_tone(path, layout="stereo", seconds=2.0)
            frame_header = audio[audio.find(b"\xff\xfb"):][:4]
            noise = np.random.default_rng(0).integers(0, 256, 400, dtype=np.uint8).tobytes()
            stray_mono_frames = _mp3_tone(os.path.join(folder, "stray.mp3"), layout="mono", seconds=0.1)
            tag_data = (frame_header + noise) * 50 + stray_mono_frames
            ape_header = b"APETAGEX" + (2000).to_bytes(4, "little") + len(tag_data).to_bytes(4, "little") + bytes(16)
            with open(path, "ab") as file:
                file.write(ape_header + tag_data)
            samples = load_audio(path)
        self.assertAlmostEqual(len(samples) / SAMPLING_RATE, 2.0, delta=0.1)


def _mp3_tone(path: str, layout: str, seconds: float) -> bytes:
    import av
    channels = 2 if layout == "stereo" else 1
    with av.open(path, "w") as container:
        stream = container.add_stream("libmp3lame", rate=48000)
        stream.layout = layout
        tone = (np.sin(np.arange(int(seconds * 48000)) / 5) * 20000).astype(np.int16)
        sound = av.AudioFrame.from_ndarray(np.tile(tone, channels).reshape(1, -1), format="s16", layout=layout)
        sound.sample_rate, sound.pts = 48000, 0
        container.mux(stream.encode(sound))
        container.mux(stream.encode(None))
    with open(path, "rb") as file:
        return file.read()


class ModelFilesTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY", "USE_HUB_KERNELS"):
            os.environ.pop(name, None)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def make_model(self):
        root = Path(self.folder)
        (root / "config.json").write_text('{"model_type": "cohere_asr_v2"}', encoding="utf-8")
        (root / "alignment_tokenizer").mkdir()
        for name in ("model.safetensors", "processor_config.json", "tokenizer.json", "tokenizer_config.json",
                     "alignment_tokenizer/tokenizer.json", "alignment_tokenizer/tokenizer_config.json"):
            (root / name).touch()

    @mock.patch.object(model_files, "snapshot_download", side_effect=FileNotFoundError("not in cache"))
    def test_missing_cache_only_tries_local_files_once(self, lookup):
        for model, revision in TESTED_REVISIONS.items():
            with self.subTest(model=model), self.assertRaisesRegex(model_files.LocalModelError, "local model folder"):
                model_files.local_model_dir(model, None)
            lookup.assert_called_once_with(model, revision=revision, cache_dir=None,
                                           allow_patterns=model_files.MODEL_FILE_PATTERNS, local_files_only=True)
            lookup.reset_mock()

    @mock.patch.object(model_files, "snapshot_download")
    def test_both_cached_revisions_resolve_to_the_snapshot_folder(self, lookup):
        self.make_model()
        lookup.return_value = self.folder
        for model, revision in TESTED_REVISIONS.items():
            self.assertEqual(model_files.local_model_dir(model, "cache"), self.folder)
            lookup.assert_called_once_with(model, revision=revision, cache_dir="cache",
                                           allow_patterns=model_files.MODEL_FILE_PATTERNS, local_files_only=True)
            lookup.reset_mock()

    @mock.patch.object(model_files, "snapshot_download")
    def test_missing_folders_and_unknown_ids_never_trigger_a_hub_lookup(self, lookup):
        for model in ("", "  ", self.folder, os.path.join(self.folder, "gone"), "CohereLabs/cohere-transcribe-other"):
            with self.subTest(model=model), self.assertRaises(model_files.LocalModelError):
                model_files.local_model_dir(model, None)
        lookup.assert_not_called()

    @mock.patch.object(model_files, "snapshot_download")
    def test_folder_and_snapshot_need_the_word_timing_tokenizer(self, lookup):
        self.make_model()
        Path(self.folder, "alignment_tokenizer", "tokenizer.json").unlink()
        lookup.return_value = self.folder
        for model in (self.folder, *TESTED_REVISIONS):
            with self.subTest(model=model), self.assertRaises(model_files.LocalModelError):
                model_files.local_model_dir(model, None)

    @mock.patch.object(model_files, "snapshot_download")
    def test_transformers_only_loads_from_disk(self, lookup):
        from cohere_asr import transcriber
        self.make_model()
        with mock.patch.object(transcriber, "AutoProcessor") as processor, \
                mock.patch.object(transcriber, "AutoModelForSpeechSeq2Seq") as model:
            engine = transcriber.CohereTranscriber(transcriber.LoadOptions(self.folder, device="cpu"))
        lookup.assert_not_called()
        processor.from_pretrained.assert_called_once_with(self.folder, local_files_only=True)
        model.from_pretrained.assert_called_once_with(self.folder, dtype=engine.dtype, local_files_only=True)


class SileroImportTest(unittest.TestCase):
    def test_loading_silero_keeps_the_torch_thread_count(self):
        import torch
        from cohere_asr.voice_detection import _silero_vad
        for name in [name for name in sys.modules if name.split(".")[0] == "silero_vad"]:
            del sys.modules[name]  # so the import, and its side effect, runs again
        torch.set_num_threads(3)
        _silero_vad.cache_clear()
        _silero_vad()
        self.assertEqual(torch.get_num_threads(), 3)


class LanguageAndModelIdTest(unittest.TestCase):
    def test_guess_language_from_script(self):
        self.assertEqual(guess_language_from_text("今日はいい天気です"), "ja")
        self.assertEqual(guess_language_from_text("今天天气很好"), "zh")
        self.assertEqual(guess_language_from_text("안녕하세요"), "ko")
        self.assertEqual(guess_language_from_text("Hello"), "und")
        self.assertEqual(guess_language_from_text("Xin chào các bạn"), "vi")
        self.assertEqual(guess_language_from_text(""), "und")

    def test_the_dominant_script_wins_over_stray_characters(self):
        self.assertEqual(guess_language_from_text("我們去吃の拉麵，好嗎？今天天氣很好，大家都很開心"), "zh")
        self.assertEqual(guess_language_from_text("We watched 千と千尋の神隠し last night with friends"), "und")
        self.assertEqual(guess_language_from_text("東京駅で友達と会いました"), "ja")

    def test_recognises_cohere_repo_ids(self):
        self.assertTrue(is_cohere_model("CohereLabs/cohere-transcribe-2.0-nano"))
        self.assertFalse(is_cohere_model("large-v3"))

    def test_a_local_folder_needs_a_readable_cohere_transcribe_config(self):
        configs = {'{"model_type": "cohere_asr_v2"}': True, '{"model_type": "cohere"}': False,
                   '{"model_type": "cohere_as': False}
        for config, expected in configs.items():
            with tempfile.TemporaryDirectory() as folder:
                with open(os.path.join(folder, "config.json"), "w", encoding="utf8") as config_file:
                    config_file.write(config)
                self.assertEqual(is_cohere_model(folder), expected, config)


class RunawayRepeatsTest(unittest.TestCase):
    def test_a_runaway_repeat_keeps_only_the_allowed_count(self):
        self.assertEqual(trim_runaway_repeats("そして" + "あ" * 500), "そして" + "あ" * MAX_REPEATS)
        self.assertEqual(trim_runaway_repeats("は、" * 200 + "はい"), "は、" * MAX_REPEATS + "はい")

    def test_ordinary_text_and_short_repeats_are_kept(self):
        for text in ("今日はいい天気ですね。", "ははは", "あ" * MAX_REPEATS, "no no no, not that one",
                     "go " * 11, "1000000000000", "ーーーーーーーーーーーー", "Wait.............."):
            self.assertEqual(trim_runaway_repeats(text), text)


class SplitAtQuietMiddleTest(unittest.TestCase):
    def test_cuts_at_the_quiet_moment_in_the_middle_third(self):
        samples = np.full(9 * SAMPLING_RATE, 0.5, dtype=np.float32)
        samples[int(5.0 * SAMPLING_RATE):int(5.1 * SAMPLING_RATE)] = 0.0
        first, second = split_at_quiet_middle(AudioPiece(10.0, samples))
        self.assertAlmostEqual(first.seconds, 5.0, delta=0.1)
        self.assertEqual(len(first.samples) + len(second.samples), len(samples))
        self.assertAlmostEqual(second.start_seconds, 10.0 + first.seconds)


class RecordedEvents:
    def __init__(self, stop_after_batches=None):
        self.done, self.failed, self.stop_after_batches, self.batches = {}, {}, stop_after_batches, 0
        self.progress = {}  # (file index, stage) -> fractions reported, in order

    def file_started(self, index, path):
        pass

    def stage_progress(self, index, stage, fraction):
        self.progress.setdefault((index, stage), []).append(fraction)

    def file_done(self, index, transcript):
        self.done[index] = transcript

    def file_failed(self, index, path, error):
        self.failed[index] = str(error)

    def cancel_requested(self):
        return self.stop_after_batches is not None and self.batches >= self.stop_after_batches


@dataclass
class FakeModel:
    """Stands in for the model: each piece's text is its sample count. Pieces longer than the
    limits (in seconds) make the whole batch fail, or hit the token limit as a loop would."""
    fails_over: Optional[float] = None
    loops_over: Optional[float] = None

    def transcribe(self, pieces):
        if self.fails_over is not None and any(piece.seconds > self.fails_over for piece in pieces):
            raise RuntimeError("out of memory")
        return [PieceTranscript([SubtitleLine(piece.start_seconds, piece.start_seconds + 1, f"{len(piece.samples)}")],
                                hit_token_limit=self.loops_over is not None and piece.seconds > self.loops_over)
                for piece in pieces]


class SharedBatchesTest(unittest.TestCase):
    """Pieces of several files share GPU batches; each file still gets only its own lines."""

    SECONDS = {"a.wav": 5, "b.wav": 70, "c.wav": 5, "long.wav": 24, "silent.wav": 0}

    def setUp(self):
        self.piece_seconds = []

    def test_multitrack_selection_is_frozen_and_cancellable_between_tracks(self):
        from cohere_asr.request import TranscriptionRequest
        from cohere_asr.shared_batches import Cancelled, SharedBatches

        choice = [3, 2, 2]
        request = TranscriptionRequest(audio_tracks={"a.mkv": choice})
        choice.clear()
        self.assertEqual(request.jobs(["a.mkv", "b.wav"]), [("a.mkv", 2), ("a.mkv", 3), ("b.wav", 1)])
        events = RecordedEvents()
        events.cancel_requested = lambda: bool(events.progress)
        model = mock.Mock()
        with mock.patch("cohere_asr.shared_batches.load_audio", return_value=np.ones(SAMPLING_RATE)) as decode:
            with self.assertRaises(Cancelled):
                SharedBatches(model, request, events, 4).run(["a.mkv", "b.wav"])
            decode.assert_called_once_with("a.mkv", track=2)
        model.assert_not_called()
        self.assertFalse(events.failed)

    def test_bad_track_in_shared_inference_does_not_fail_other_tracks(self):
        from cohere_asr.request import TranscriptionRequest
        from cohere_asr.shared_batches import SharedBatches
        request = TranscriptionRequest(audio_tracks={"a.mkv": (2, 3)})
        events = RecordedEvents()
        model = FakeModel(fails_over=2)
        with mock.patch("cohere_asr.shared_batches.load_audio",
                        side_effect=[np.ones(3 * SAMPLING_RATE), np.ones(SAMPLING_RATE)]):
            SharedBatches(model.transcribe, request, events, 4).run(["a.mkv"])
        self.assertEqual(set(events.failed), {0})
        self.assertEqual(events.done[1].audio_track, 3)
        self.assertEqual(events.done[1].duration, 1)

    def run_files(self, paths, events, model=None, batch_size=3):
        from unittest import mock
        from cohere_asr.request import TranscriptionRequest
        from cohere_asr.shared_batches import SharedBatches
        model = model or FakeModel()
        batches = []

        def run_batch(pieces):
            events.batches += 1
            batches.append(len(pieces))
            self.piece_seconds.append([piece.seconds for piece in pieces])
            return model.transcribe(pieces)

        def fake_audio(path, track=1):
            if path == "broken.wav":
                raise OSError("cannot read")
            return np.full(self.SECONDS[path] * SAMPLING_RATE, 0.1, dtype=np.float32)

        request = TranscriptionRequest(language="en", voice_detection=None)
        with mock.patch("cohere_asr.shared_batches.load_audio", fake_audio):
            SharedBatches(run_batch, request, events, batch_size).run(paths)
        return batches

    def test_short_files_share_a_batch_and_keep_their_own_lines(self):
        events = RecordedEvents()
        batches = self.run_files(["a.wav", "b.wav", "c.wav"], events)
        self.assertEqual(batches, [3, 2])  # a + two pieces of b, then b's last piece + c
        self.assertEqual([line.text for line in events.done[0].lines], [str(5 * SAMPLING_RATE)])
        self.assertEqual(len(events.done[1].lines), 3)
        self.assertEqual([line.start for line in events.done[1].lines], sorted(line.start for line in events.done[1].lines))
        self.assertEqual(events.done[1].duration, 70)

    def test_pieces_waiting_together_run_shortest_first(self):
        self.run_files(["b.wav", "a.wav"], RecordedEvents(), batch_size=2)
        flat = [seconds for batch in self.piece_seconds for seconds in batch]
        self.assertEqual(flat, sorted(flat))
        self.assertEqual(flat[0], 5)

    def test_a_failed_batch_fails_only_its_files(self):
        events = RecordedEvents()
        self.run_files(["a.wav", "c.wav", "b.wav"], events, FakeModel(fails_over=10), batch_size=2)
        # only b has pieces over 10 s, and a and c fill their own batch first
        self.assertEqual(set(events.done), {0, 1})
        self.assertEqual(set(events.failed), {2})

    def test_unreadable_and_silent_files_do_not_stop_the_rest(self):
        events = RecordedEvents()
        self.run_files(["broken.wav", "silent.wav", "a.wav"], events)
        self.assertIn("cannot read", events.failed[0])
        self.assertEqual(events.done[1].lines, [])
        self.assertEqual(len(events.done[2].lines), 1)

    def test_a_looped_piece_is_transcribed_again_in_two_halves(self):
        from cohere_asr.progress import Stage
        events = RecordedEvents()
        self.run_files(["long.wav"], events, FakeModel(loops_over=20))
        lines = events.done[0].lines
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0].start, 0)
        self.assertLess(lines[0].start, lines[1].start)
        self.assertEqual(sum(int(line.text) for line in lines), 24 * SAMPLING_RATE)
        self.assertEqual(events.progress[(0, Stage.TRANSCRIBING)][-1], 1.0)

    def test_a_short_looped_piece_keeps_its_own_lines(self):
        events = RecordedEvents()
        batches = self.run_files(["a.wav"], events, FakeModel(loops_over=1))
        self.assertEqual(batches, [1])
        self.assertEqual([line.text for line in events.done[0].lines], [str(5 * SAMPLING_RATE)])

    def test_a_piece_that_keeps_looping_stops_splitting(self):
        from cohere_asr.shared_batches import MIN_SECONDS_TO_SPLIT_A_LOOP
        events = RecordedEvents()
        self.run_files(["long.wav"], events, FakeModel(loops_over=0))
        lines = events.done[0].lines
        self.assertEqual(sum(int(line.text) for line in lines), 24 * SAMPLING_RATE)
        # each line's text is its piece's sample count: every kept piece is too short to split again
        self.assertTrue(all(int(line.text) < MIN_SECONDS_TO_SPLIT_A_LOOP * SAMPLING_RATE for line in lines))
        self.assertGreater(len(lines), 2)

    def test_cancel_stops_between_batches(self):
        from cohere_asr.shared_batches import Cancelled
        events = RecordedEvents(stop_after_batches=1)
        with self.assertRaises(Cancelled):
            self.run_files(["b.wav", "a.wav", "c.wav"], events, batch_size=2)
        self.assertEqual(events.batches, 1)


if __name__ == "__main__":
    unittest.main()
