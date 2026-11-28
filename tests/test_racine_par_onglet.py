"""Accessibilité des ressources : le dossier d'entrée est propre à chaque onglet (adresse `r`, puis page d'origine, puis cookie),
et un dossier inconnu ou inaccessible est signalé au lieu de chercher les chemins dans un autre arbre."""
import http.client
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from app import config

ROOT = Path(__file__).resolve().parent.parent
PORT = 18771
TOKEN = "test-token"


class PickTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        for n in ("a", "b"):
            (t / n).mkdir()
        self.lib = config.Library()
        self.lib.build(None, [(str(t / "a"), "A"), (str(t / "b"), "B")])
        self.a, self.b = self.lib.mounts

    def tearDown(self):
        self.tmp.cleanup()

    def test_priorite_adresse_page_d_origine_cookie(self):
        self.assertEqual(self.lib.pick(self.a.id, self.b.id, self.b.id), (self.a, None))
        self.assertEqual(self.lib.pick("", self.a.id, self.b.id), (self.a, None))
        self.assertEqual(self.lib.pick("", "", self.b.id), (self.b, None))
        self.assertEqual(self.lib.pick(), (self.a, None))

    def test_identifiants_inconnus_signales(self):
        self.assertEqual(self.lib.pick("zzzz")[1], "unknown")
        self.assertEqual(self.lib.pick("", "", "zzzz")[1], "stale")
        self.assertEqual(self.lib.pick("", "zzzz", self.b.id), (self.b, None))     # un Referer inconnu est ignoré


class RootPerTabServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        for name in ("disque-a", "disque-b"):
            (t / name).mkdir()
            (t / name / "doc.txt").write_text(f"contenu-{name}\n", encoding="utf-8")
            (t / name / "page.html").write_text(f"<h1>{name}</h1>", encoding="utf-8")
        cls.t = t
        env = t / "test.env"
        env.write_text(f"BIBLIO_TOKEN={TOKEN}\nBIBLIO_PASSWORD=x\n"
                       f"BIBLIO_DISKS={t / 'disque-a'}=A;{t / 'disque-b'}=B;{t / 'absent'}=Absent\n", encoding="utf-8")
        env.chmod(0o600)
        cls.proc = subprocess.Popen([sys.executable, "server.py", "-p", str(PORT), "-e", str(env)], cwd=ROOT,
                                    env=dict(os.environ, XDG_CACHE_HOME=str(t / "cache"), XDG_CONFIG_HOME=str(t / "cfg"), HOME=str(t)),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=1)
                c.request("GET", "/")
                c.getresponse().read()
                c.close()
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("le serveur ne démarre pas")
        cls.auth = cls.fetch(f"/?token={TOKEN}")[1].getheader("Set-Cookie", "").split(";")[0]
        cls.id_a, cls.id_b, cls.id_absent = (config.Library.mount_id((t / n).resolve()) for n in ("disque-a", "disque-b", "absent"))

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=5)
        cls.tmp.cleanup()

    @classmethod
    def fetch(cls, path, cookie=None, headers=None, method="GET"):
        return cls._fetch(method, path, cookie, headers)

    @classmethod
    def _fetch(cls, method, path, cookie, headers):
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
        h = dict(headers or {})
        if cookie:
            h["Cookie"] = cookie
        c.request(method, path, headers=h)
        r = c.getresponse()
        return r.status, r, r.read().decode("utf-8", "replace")

    def cookie(self, root=None, extra=""):
        return self.auth + (f"; fl_root={root}" if root else "") + extra

    def test_adresse_explicite_l_emporte_sur_le_cookie(self):
        """Un autre onglet a choisi le disque B : l'ancien onglet (disque A) continue de trouver ses fichiers."""
        _, _, body = self.fetch(f"/raw?f=doc.txt&r={self.id_a}", self.cookie(self.id_b))
        self.assertIn("contenu-disque-a", body)
        _, _, body = self.fetch("/raw?f=doc.txt", self.cookie(self.id_b))
        self.assertIn("contenu-disque-b", body)

    def test_requetes_de_la_page_suivent_son_dossier_via_referer(self):
        referer = {"Referer": f"http://127.0.0.1:{PORT}/view?f=doc.txt&r={self.id_a}", "Host": f"127.0.0.1:{PORT}"}
        _, _, body = self.fetch("/raw?f=doc.txt", self.cookie(self.id_b), referer)
        self.assertIn("contenu-disque-a", body)
        autre = {"Referer": f"http://evil.example/view?f=doc.txt&r={self.id_a}"}
        _, _, body = self.fetch("/raw?f=doc.txt", self.cookie(self.id_b), autre)
        self.assertIn("contenu-disque-b", body)                  # une autre origine ne choisit rien

    def test_pages_epinglent_leur_dossier_dans_l_adresse(self):
        _, r, body = self.fetch(f"/view?f=doc.txt&r={self.id_a}", self.cookie(self.id_b))
        self.assertIn(f'window.FLROOT="{self.id_a}"', body)
        self.assertEqual(r.getheader("Referrer-Policy"), "same-origin")

    def test_dossier_explicite_inconnu_signale(self):
        status, _, body = self.fetch("/view?f=doc.txt&r=zzzzzzzz", self.cookie())
        self.assertEqual(status, 404)
        self.assertIn("Dossier d&#x27;entrée inconnu", body)

    def test_cookie_perime_ne_bascule_pas_en_silence(self):
        status, r, body = self.fetch("/view?f=doc.txt", self.cookie("zzzzzzzz"))
        self.assertEqual(status, 404)
        self.assertIn("Dossier d&#x27;entrée introuvable", body)
        self.assertIn("Max-Age=0", r.getheader("Set-Cookie", ""))
        status, _, _ = self.fetch("/", self.cookie("zzzzzzzz"))         # l'accueil reste accessible pour re-choisir
        self.assertEqual(status, 200)

    def test_disque_inaccessible_message_clair(self):
        status, _, body = self.fetch(f"/browse?r={self.id_absent}", self.cookie())
        self.assertEqual(status, 503)
        self.assertIn("inaccessible", body)
        status, _, body = self.fetch(f"/progress?f=x.mp4&r={self.id_absent}", self.cookie())
        self.assertEqual(status, 503)

    def test_apercu_web_porte_son_dossier(self):
        _, _, body = self.fetch(f"/s/{TOKEN}~{self.id_a}/page.html", self.cookie(self.id_b))
        self.assertIn("disque-a", body)
        _, _, body = self.fetch(f"/s/{TOKEN}/page.html", self.cookie(self.id_b))
        self.assertIn("disque-b", body)


if __name__ == "__main__":
    unittest.main()
