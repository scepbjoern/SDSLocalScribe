"""Export naming and real writes with synthetic results only."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cohere_asr.export_names import InvalidExportName, export_base_paths
from cohere_asr.subtitle_writers import (SUBTITLE_FORMATS, WORD_TIMED_RENDERERS, ExportOptions,
                                         existing_targets, plan_subtitles, replacements, write_planned, write_subtitles)
from cohere_asr.transcript import SubtitleLine, Transcript


class ExportNamesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.item = Transcript(str(self.folder / "Grüsse.1.mkv"), "de", 4, [SubtitleLine(2, 3, "Ä Ö")],
                               audio_track=3, version=2, profile_name="Übung", start_date="2026-01-02")

    def basename(self, pattern):
        return Path(export_base_paths([self.item], None, pattern)[self.item.key]).name

    def test_default_and_fields(self):
        self.assertEqual(self.basename(None), "Grüsse.1_track-3_v2")
        self.assertEqual(self.basename("{date}-{source}-{profile}-{language}-T{track}-v{version}"),
                         "2026-01-02-Grüsse.1-Übung-de-T3-v2")
        self.item = Transcript("", "", 0, [])
        self.assertEqual(self.basename("{source}-{profile}-{language}-{date}"), "untitled-manual-und-unknown")

    def test_metadata_cannot_supply_paths_or_more_fields(self):
        self.item.profile_name = r"..\X:/A?*{track}"
        self.item.language = "../en"
        [written] = write_subtitles([self.item], ExportOptions(["srt"], name_template="{profile}-{language}"))
        self.assertEqual(Path(written), self.folder / ".._X__A__{track}-.._en.srt")
        self.assertTrue(Path(written).is_file())
        self.item.profile_name = "con "
        with self.assertRaisesRegex(InvalidExportName, "reserved"):
            self.basename("{profile}.hello")

    def test_rejects_windows_devices_paths_and_expression_syntax(self):
        for template in ("", " ", "\u200b", ".", "..", "x.", "y ", "a\0b", "line\nbreak", "a\tb",
                         "x\u202etxt", "AUX", "nuL.txt", "con .foo", "PRN", "COM1", "COM¹", "LPT².a",
                         "CONIN$", "conout$", "C:rel", r"\\server\path", "../x", "{source}:stream",
                         "{}", "{{source}}", "{foo}", "{track:02d}", "{profile!s}", "{source[1]}",
                         "{date.__class__}", "x{", "}", "😀" * 126, *'<>:"/\\|?*'):
            with self.subTest(template=repr(template)), self.assertRaises(InvalidExportName):
                self.basename(template)
        for filler in "\u115f\u1160\u2800\u3164\uffa0":
            with self.subTest(filler=repr(filler)), self.assertRaisesRegex(InvalidExportName, "empty"):
                self.basename(" \u200b" + filler)
            self.assertEqual(self.basename("X" + filler), "X" + filler)

    @unittest.skipUnless(os.name == "nt", "Windows short names")
    def test_new_and_existing_short_aliases_never_replace_long_names(self):
        items = [Transcript(name + ".wav", "en", 1, []) for name in ("synthetic", "SYNTHE~1")]
        for ext in ("srt", "txt"):
            options = ExportOptions([ext], str(self.folder))
            target = self.folder / ("synthetic." + ext)
            for order in (items, items[::-1]):
                with self.assertRaisesRegex(InvalidExportName, "alias"):
                    write_subtitles(order, options)
                self.assertFalse(target.exists())
            target.write_bytes(b"original")
            alias = self.folder / ("SYNTHE~1." + ext)
            if alias.exists():  # Short name creation can be disabled per volume.
                self.assertTrue(alias.samefile(target))
            for selection in (items, items[1:]):
                with self.assertRaisesRegex(InvalidExportName, "alias"):
                    write_subtitles(selection, options)
                self.assertEqual(target.read_bytes(), b"original")

    @unittest.skipUnless(os.name == "nt", "Windows path limit")
    def test_full_utf16_paths_checked_before_any_replacement(self):
        options = ExportOptions(["srt", "txt"], str(self.folder), name_template="{profile}")
        available = 259 - len(str(self.folder / "😀.txt").encode("utf-16-le")) // 2
        self.item.profile_name = "😀" + "x" * available
        for path in write_subtitles([self.item], options):
            self.assertEqual(len(path.encode("utf-16-le")) // 2, 259)
            self.assertTrue(Path(path).is_file())
        first = Transcript("first.wav", "de", 1, [], profile_name="first")
        saved = self.folder / "first.srt"
        saved.write_bytes(b"original")
        for extra in (1, 2):
            self.item.profile_name = "😀" + "x" * (available + extra)
            with self.assertRaisesRegex(InvalidExportName, "path_length"):
                write_subtitles([first, self.item], options)
            self.assertEqual(saved.read_bytes(), b"original")
            self.assertFalse((self.folder / "first.txt").exists())
        # The first file fits, but the second needs a four-character suffix.
        first.profile_name = self.item.profile_name = "😀" + "x" * (available - 3)
        with self.assertRaisesRegex(InvalidExportName, "path_length"):
            plan_subtitles([first], options, [first, self.item])

    def test_changed_or_removed_replacement_stops_entire_plan(self):
        options = ExportOptions(["srt", "txt"], str(self.folder), name_template="test")
        first, second = self.folder / "test.srt", self.folder / "test.txt"
        first.write_bytes(b"keep")
        for change in ("modify", "replace", "remove"):
            second.write_bytes(b"test")
            plan = plan_subtitles([self.item], options)
            if change == "modify":
                second.write_bytes(b"edited")
            elif change == "replace":
                temp = self.folder / "replacement"
                temp.write_bytes(b"test")
                temp.replace(second)
            else:
                second.unlink()
            self.assertEqual(replacements(plan), [str(first), str(second)])
            with self.assertRaisesRegex(InvalidExportName, "changed"):
                write_planned(plan, options)
            self.assertEqual(first.read_bytes(), b"keep")

    def test_new_file_appearing_at_atomic_publish_is_preserved(self):
        options = ExportOptions(["txt"], str(self.folder), name_template="new")
        target = self.folder / "new.txt"
        publish = os.rename if os.name == "nt" else os.link

        def race(source, destination):
            target.write_bytes(b"late")
            publish(source, destination)

        with mock.patch.object(os, publish.__name__, side_effect=race):
            with self.assertRaisesRegex(InvalidExportName, "changed"):
                write_subtitles([self.item], options)
        self.assertEqual(target.read_bytes(), b"late")
        self.assertEqual(list(self.folder.iterdir()), [target])

    def test_validates_suffixes_and_the_entire_batch_before_writing(self):
        other = Transcript("other.wav", "de", 1, [], profile_name="aux")
        for template in ("{profile}", "x" * 249):
            options = ExportOptions(["srt"], str(self.folder), name_template=template)
            with self.assertRaises(InvalidExportName):
                write_subtitles([self.item, other], options)
            self.assertEqual(list(self.folder.iterdir()), [])

    def test_all_formats_single_and_batch_keep_identity_timing_and_encoding(self):
        items = [self.item, Transcript("b/Grüsse.1.wav", "de", 4, [SubtitleLine(0, 1, "B")]),
                 Transcript(self.item.source_path, "de", 4, [SubtitleLine(1, 2, "C")], 2),
                 Transcript("c/Grüsse.1 (2).wav", "de", 4, [SubtitleLine(2, 3, "D")])]
        options = ExportOptions(SUBTITLE_FORMATS, str(self.folder), "utf-8-sig", WORD_TIMED_RENDERERS, "{source}")
        for item, stem in zip(items, ("Grüsse.1", "Grüsse.1 (2)", "Grüsse.1 (3)", "Grüsse.1 (2) (2)")):
            paths = write_subtitles([item], options, items)
            self.assertEqual(paths, [str(self.folder / f"{stem}.{fmt}") for fmt in SUBTITLE_FORMATS])
            self.assertEqual(existing_targets([item], options, items), paths)
            for path, fmt in zip(paths, SUBTITLE_FORMATS):
                self.assertEqual(Path(path).read_bytes(), WORD_TIMED_RENDERERS[fmt](item).encode("utf-8-sig"))
        before = {p: p.read_bytes() for p in self.folder.iterdir()}
        self.assertEqual(existing_targets(items, options), write_subtitles(items, options))
        self.assertEqual(before, {p: p.read_bytes() for p in self.folder.iterdir()})

    def test_folder_scopes_and_windows_case(self):
        items = [Transcript("a/X.wav", "en", 1, []), Transcript("b/x.wav", "en", 1, [])]
        paths = export_base_paths(items, None, "{source}")
        self.assertEqual([Path(p).name for p in paths.values()], ["X", "x"])
        paths = export_base_paths(items, str(self.folder), "{source}")
        self.assertEqual(Path(paths[items[1].key]).name, "x (2)" if os.name == "nt" else "x")
