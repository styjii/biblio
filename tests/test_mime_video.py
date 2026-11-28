"""Types MIME des vidéos : indépendants du système (le registre Windows peut ne rien déclarer pour .mp4)."""
import mimetypes
import unittest
from pathlib import Path
from unittest import mock

from app.filesystem import guess_mime


class VideoMimeTests(unittest.TestCase):
    def test_types_video_sans_base_mime_du_systeme(self):
        with mock.patch.object(mimetypes, "guess_type", return_value=(None, None)):
            for name, expected in (("a.mp4", "video/mp4"), ("a.m4v", "video/mp4"), ("a.webm", "video/webm"), ("a.mov", "video/quicktime"),
                                   ("a.mkv", "video/x-matroska"), ("a.avi", "video/x-msvideo"), ("a.ogv", "video/ogg")):
                with self.subTest(name=name):
                    self.assertEqual(guess_mime(Path(name)), expected)


if __name__ == "__main__":
    unittest.main()
