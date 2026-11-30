"""Lecture de la mémoire : chaque plateforme a son lecteur, le premier qui répond l'emporte."""

import unittest
from unittest import mock

from app.sysinfo import SystemInfo


class MemoireMultiplateforme(unittest.TestCase):
    def _only(self, name, value):
        readers = ["_mem_linux", "_mem_windows", "_mem_macos", "_mem_bsd", "_mem_sysconf", "_mem_psutil"]
        patches = [mock.patch.object(SystemInfo, r, staticmethod(lambda v=(value if r == name else None): v)) for r in readers]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_windows(self):
        self._only("_mem_windows", (16 * 2**30, 6 * 2**30))
        mem = SystemInfo.memory()
        self.assertEqual((mem["total"], mem["free"], mem["percent"]), (16 * 2**30, 6 * 2**30, 62.5))

    def test_macos(self):
        self._only("_mem_macos", (8 * 2**30, 2 * 2**30))
        self.assertEqual(SystemInfo.memory()["used"], 6 * 2**30)

    def test_aucun_lecteur(self):
        self._only("_mem_none", None)
        self.assertIsNone(SystemInfo.memory())

    def test_lecteur_defaillant_ignore(self):
        self._only("_mem_none", None)
        with mock.patch.object(SystemInfo, "_mem_linux", staticmethod(lambda: 1 / 0)), \
             mock.patch.object(SystemInfo, "_mem_windows", staticmethod(lambda: (4 * 2**30, 1 * 2**30))):
            self.assertEqual(SystemInfo.memory()["total"], 4 * 2**30)

    def test_valeur_aberrante_bornee(self):
        self._only("_mem_windows", (2**30, 5 * 2**30))
        self.assertEqual(SystemInfo.memory()["percent"], 0.0)


if __name__ == "__main__":
    unittest.main()
