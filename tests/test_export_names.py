"""Export naming and real writes with synthetic results only."""

import os
import tempfile
import unittest
from pathlib import Path

from cohere_asr.export_names import InvalidExportName, export_base_paths
from cohere_asr.subtitle_writers import (SUBTITLE_FORMATS, WORD_TIMED_RENDERERS, ExportOptions,
                                         existing_targets, write_subtitles)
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
        self.assertEqual(self.basename("x" * 251), "x" * 251)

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
