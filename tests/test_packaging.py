# coding:utf-8
"""The app icon and the release zips."""

import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

from pathlib import Path

from PySide6.QtWidgets import QApplication

from cohere_gui.app_icon import WINDOWS_ICON_SIZES, write_windows_icon

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "packaging"))
import pack_release  # noqa: E402

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@unittest.skipUnless(os.name == "nt", "Windows command launcher")
class WindowsLauncherTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name, "Source tree")
        self.folder.mkdir()
        self.launcher = self.folder / "SDSLocalScribe.cmd"
        shutil.copyfile(Path(__file__).resolve().parents[1] / self.launcher.name, self.launcher)

    def launch(self, venv):
        return subprocess.run(["cmd.exe", "/d", "/c", str(self.launcher)], cwd=self.folder.parent,
                              env=dict(os.environ, SDSLOCALSCRIBE_VENV=venv), stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=20)

    def test_missing_environment_reports_the_expected_interpreter(self):
        for venv in ("", str(self.folder / "Other environment")):
            with self.subTest(venv=venv):
                result = self.launch(venv)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"Cannot find", result.stdout)
                self.assertIn(br"Other environment\Scripts\python.exe" if venv else br".venv\Scripts\python.exe",
                              result.stdout)

    @unittest.skipUnless(Path(sys.executable).parent.name.lower() == "scripts", "Requires a Windows venv")
    def test_external_environment_runs_the_entry_point_next_to_the_launcher(self):
        (self.folder / "CohereTranscribeGUI.py").write_text("print('entry point reached')", encoding="utf-8")
        result = self.launch(str(Path(sys.executable).parents[1]))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"entry point reached", result.stdout)


class AppIconTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_windows_icon_holds_every_size_as_png(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "app.ico")
            write_windows_icon(path)
            data = Path(path).read_bytes()
        reserved, kind, count = struct.unpack_from("<HHH", data)
        self.assertEqual((reserved, kind, count), (0, 1, len(WINDOWS_ICON_SIZES)))
        for index, size in enumerate(WINDOWS_ICON_SIZES):
            width, height, *_, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * index)
            self.assertEqual((width or 256, height or 256), (size, size))
            self.assertEqual(data[offset:offset + 8], PNG_SIGNATURE)
            self.assertLessEqual(offset + length, len(data))


class ReleaseZipTest(unittest.TestCase):
    def test_parts_stay_under_the_limit_and_rebuild_the_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            app_folder = os.path.join(folder, "App")
            contents = {"App.exe": os.urandom(300), os.path.join("_internal", "big.dll"): os.urandom(700),
                        os.path.join("_internal", "lib", "other.dll"): os.urandom(600)}
            for path, data in contents.items():
                os.makedirs(os.path.dirname(os.path.join(app_folder, path)), exist_ok=True)
                Path(app_folder, path).write_bytes(data)

            with mock.patch.object(pack_release, "MAX_PART_BYTES", 1000), \
                    mock.patch.object(pack_release, "LARGE_FILE_BYTES", 500):
                parts = pack_release.pack(app_folder, os.path.join(folder, "release"))
            unpacked = os.path.join(folder, "unpacked")
            for part in parts:
                with zipfile.ZipFile(part) as archive:
                    archive.extractall(unpacked)

            self.assertEqual([os.path.basename(part) for part in parts],
                             ["release.part1.zip", "release.part2.zip", "release.part3.zip"])
            self.assertTrue(all(os.path.getsize(part) <= 1000 + 400 for part in parts))
            with zipfile.ZipFile(parts[0]) as archive:
                self.assertIn("App/App.exe", archive.namelist())
            for path, data in contents.items():
                self.assertEqual(Path(unpacked, "App", path).read_bytes(), data)

    def test_a_small_app_is_one_zip(self):
        with tempfile.TemporaryDirectory() as folder:
            app_folder = os.path.join(folder, "App")
            os.makedirs(app_folder)
            Path(app_folder, "App.exe").write_bytes(b"exe")
            parts = pack_release.pack(app_folder, os.path.join(folder, "release"))
            self.assertEqual([os.path.basename(part) for part in parts], ["release.zip"])


if __name__ == "__main__":
    unittest.main()
