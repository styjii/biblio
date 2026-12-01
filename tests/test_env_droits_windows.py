"""Avertissement sur les droits du .env : jamais affiché sous Windows (pas de bits de droits Unix)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.config import EnvFile


class DroitsEnv(unittest.TestCase):
    def _env(self, mode):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = Path(d.name) / ".env"
        path.write_text("BIBLIO_PORT=8088\n")
        path.chmod(mode)
        return EnvFile(path)

    @unittest.skipIf(os.name == "nt", "bits de droits Unix")
    def test_unix_avertit_si_lisible_par_les_autres(self):
        self.assertIn("chmod 600", self._env(0o644).permissions_warning())
        self.assertEqual(self._env(0o600).permissions_warning(), "")

    def test_windows_n_avertit_jamais(self):
        env = self._env(0o644)
        with mock.patch("app.config.os.name", "nt"):
            self.assertEqual(env.permissions_warning(), "")


if __name__ == "__main__":
    unittest.main()
