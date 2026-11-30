"""Recherche de ffmpeg / ffprobe : PATH, réglage explicite (.env), dossiers usuels de Windows et macOS."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import config
from app.cli import ffmpeg_hint


class RechercheFfmpeg(unittest.TestCase):
    def test_reglage_explicite_fichier_et_dossier(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "ffmpeg"
            exe.write_text("#!/bin/sh\n")
            exe.chmod(0o755)
            with mock.patch("shutil.which", side_effect=lambda x: x if os.path.isfile(x) and os.access(x, os.X_OK) else None):
                self.assertEqual(config.find_tool("ffmpeg", str(exe)), str(exe))
                self.assertEqual(config.find_tool("ffmpeg", d), str(exe))

    def test_dossier_usuel_hors_path(self):
        with tempfile.TemporaryDirectory() as d:
            name = "ffprobe.exe" if os.name == "nt" else "ffprobe"
            (Path(d) / name).write_text("x")
            with mock.patch("shutil.which", return_value=None), mock.patch.object(config, "_tool_dirs", return_value=[Path(d)]):
                self.assertEqual(config.find_tool("ffprobe"), str(Path(d) / name))

    def test_introuvable(self):
        with mock.patch("shutil.which", return_value=None), mock.patch.object(config, "_tool_dirs", return_value=[Path("/inexistant")]):
            self.assertIsNone(config.find_tool("ffmpeg"))

    def test_reglage_invalide_retombe_sur_le_path(self):
        with mock.patch("shutil.which", side_effect=lambda x: "/usr/bin/ffmpeg" if x == "ffmpeg" else None):
            self.assertEqual(config.find_tool("ffmpeg", "/n/existe/pas"), "/usr/bin/ffmpeg")

    def test_dossiers_windows_listes(self):
        with mock.patch.object(Path, "home", return_value=Path("/tmp/utilisateur")):
            names = " ".join(str(p) for p in config._tool_dirs(windows=True))
        self.assertIn("WinGet", names)
        self.assertIn("scoop", names)

    def test_message_windows(self):
        with mock.patch("app.cli.os.name", "nt"):
            self.assertIn("winget install Gyan.FFmpeg", ffmpeg_hint())


if __name__ == "__main__":
    unittest.main()
