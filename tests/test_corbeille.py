"""Corbeille : la suppression déplace (BIBLIO_TRASH), la corbeille se restaure, se purge et se vide ; désactivable dans le .env."""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "test-token"
PASSWORD = "test-password"
XHR = {"X-Requested-With": "biblio"}


class Server:
    """Un serveur réel sur un dossier temporaire, avec les lignes de .env données."""

    def __init__(self, port, extra_env=""):
        self.port = port
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.lib = tmp / "lib"
        self.reset()
        env = tmp / "test.env"
        env.write_text(f"BIBLIO_TOKEN={TOKEN}\nBIBLIO_PASSWORD={PASSWORD}\n{extra_env}", encoding="utf-8")
        env.chmod(0o600)
        self.proc = subprocess.Popen(
            [sys.executable, "server.py", str(self.lib), "-p", str(port), "-e", str(env)], cwd=ROOT,
            env=dict(os.environ, XDG_CACHE_HOME=str(tmp / "cache"), XDG_CONFIG_HOME=str(tmp / "cfg"), HOME=str(tmp)),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                conn.request("GET", "/")
                conn.getresponse().read()
                conn.close()
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("le serveur ne démarre pas")
        self.cookie = self.fetch("GET", f"/?token={TOKEN}")[1].getheader("Set-Cookie", "").split(";")[0]

    def reset(self):
        """Remet la bibliothèque dans son état de départ (un test ne dépend jamais des précédents)."""
        import shutil
        if self.lib.exists():
            shutil.rmtree(self.lib)
        (self.lib / "dossier" / "sous").mkdir(parents=True)
        (self.lib / "notes.txt").write_text("bonjour\n", encoding="utf-8")
        (self.lib / "dossier" / "sous" / "a.txt").write_text("a\n", encoding="utf-8")

    def stop(self):
        self.proc.terminate()
        self.proc.wait(timeout=5)
        self.tmp.cleanup()

    def fetch(self, method, path, body=None, headers=None, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = dict(headers or {})
        if cookie:
            h["Cookie"] = cookie
        conn.request(method, path, body=body, headers=h)
        r = conn.getresponse()
        return r.status, r, r.read().decode("utf-8", "replace")

    def unlock(self):
        _, r, _ = self.fetch("POST", "/unlock", PASSWORD.encode(), XHR, self.cookie)
        cookie = (r.getheader("Set-Cookie") or "").split(";")[0]
        return f"{self.cookie}; {cookie}" if cookie else self.cookie

    def get(self, path, cookie=None):
        status, _, body = self.fetch("GET", path, cookie=cookie or self.cookie)
        return status, body

    def post(self, path, cookie):
        status, _, body = self.fetch("POST", path, b"", XHR, cookie)
        return status, json.loads(body)


class CorbeilleActiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Server(18771)

    @classmethod
    def tearDownClass(cls):
        cls.s.stop()

    def setUp(self):
        self.s.reset()

    def trash_ids(self):
        return sorted(p.name[:-5] for p in (self.s.lib / ".corbeille").glob("*.json"))

    def test_cycle_complet_supprimer_restaurer_purger(self):
        s, cookie = self.s, self.s.unlock()
        status, answer = s.post("/delete?f=notes.txt", cookie)
        self.assertEqual((status, answer), (200, {"ok": True, "trashed": True}))
        self.assertFalse((s.lib / "notes.txt").exists())
        (item_id,) = self.trash_ids()
        self.assertEqual((s.lib / ".corbeille" / item_id).read_text(encoding="utf-8"), "bonjour\n")      # déplacé, pas effacé
        page = s.get("/trash")[1]
        for marker in ("notes.txt", "Restaurer", "Vider la corbeille", f"data-id='{item_id}'"):
            self.assertIn(marker, page)
        # la liste de la bibliothèque ne montre ni la corbeille ni le fichier
        browse = s.get("/browse")[1]
        self.assertNotIn("data-f='.corbeille", browse)
        self.assertNotIn("data-f='notes.txt'", browse)
        # restauration au même endroit
        status, answer = s.post(f"/trash/restore?id={item_id}", cookie)
        self.assertEqual((status, answer["ok"], answer["path"]), (200, True, "notes.txt"))
        self.assertEqual((s.lib / "notes.txt").read_text(encoding="utf-8"), "bonjour\n")
        self.assertEqual(self.trash_ids(), [])
        # purge définitive
        s.post("/delete?f=notes.txt", cookie)
        (item_id,) = self.trash_ids()
        self.assertEqual(s.post(f"/trash/purge?id={item_id}", cookie)[0], 200)
        self.assertEqual(list((s.lib / ".corbeille").iterdir()), [])
        self.assertEqual(s.post(f"/trash/purge?id={item_id}", cookie)[0], 404)

    def test_dossier_restaure_avec_son_contenu_et_nom_pris(self):
        s, cookie = self.s, self.s.unlock()
        s.post("/delete?f=dossier", cookie)
        self.assertFalse((s.lib / "dossier").exists())
        (item_id,) = self.trash_ids()
        (s.lib / "dossier").mkdir()                                   # le nom d'origine est repris entre-temps
        status, answer = s.post(f"/trash/restore?id={item_id}", cookie)
        self.assertEqual((status, answer["path"]), (200, "dossier (restauré)"))
        self.assertEqual((s.lib / "dossier (restauré)" / "sous" / "a.txt").read_text(encoding="utf-8"), "a\n")
        self.assertTrue((s.lib / "dossier").is_dir())

    def test_restauration_recree_le_dossier_parent(self):
        s, cookie = self.s, self.s.unlock()
        (s.lib / "p").mkdir()
        (s.lib / "p" / "x.txt").write_text("x", encoding="utf-8")
        s.post("/delete?f=p/x.txt", cookie)
        s.post("/delete?f=p", cookie)
        for item_id in self.trash_ids():
            s.post(f"/trash/restore?id={item_id}", cookie)
        self.assertTrue((s.lib / "p").is_dir())

    def test_vider_la_corbeille(self):
        s, cookie = self.s, self.s.unlock()
        (s.lib / "v1.txt").write_text("1", encoding="utf-8")
        (s.lib / "v2.txt").write_text("2", encoding="utf-8")
        s.post("/delete?f=v1.txt", cookie)
        s.post("/delete?f=v2.txt", cookie)
        self.assertGreaterEqual(len(self.trash_ids()), 2)
        status, answer = s.post("/trash/empty", cookie)
        self.assertEqual((status, answer["ok"]), (200, True))
        self.assertGreaterEqual(answer["count"], 2)
        self.assertEqual(self.trash_ids(), [])
        self.assertIn("La corbeille est vide", s.get("/trash")[1])

    def test_actions_verrouillees_sans_cadenas(self):
        s = self.s
        for path in ("/trash/restore?id=1700000000000-abcdef", "/trash/purge?id=1700000000000-abcdef", "/trash/empty"):
            with self.subTest(path=path):
                status, _, body = s.fetch("POST", path, b"", XHR, s.cookie)
                self.assertEqual(status, 403)
                self.assertIn('"locked": true', body)

    def test_identifiants_invalides_et_chemins_interdits(self):
        s, cookie = self.s, self.s.unlock()
        for bad in ("../x", "..%2F..%2Fnotes.txt", "abc", ""):
            with self.subTest(bad=bad):
                self.assertEqual(s.post(f"/trash/purge?id={bad}", cookie)[0], 404)
                self.assertEqual(s.post(f"/trash/restore?id={bad}", cookie)[0], 404)
        # le dossier .corbeille n'est atteignable par aucune route ordinaire
        s.post("/delete?f=dossier/sous/a.txt", cookie)
        (item_id,) = self.trash_ids()
        for path in (f"/raw?f=.corbeille/{item_id}", f"/view?f=.corbeille/{item_id}", "/browse?folder=.corbeille", "/zip?f=.corbeille"):
            with self.subTest(path=path):
                self.assertIn(s.get(path)[0], (403, 404))
        self.assertEqual(s.post("/delete?f=.corbeille", cookie)[0], 403)
        s.post(f"/trash/restore?id={item_id}", cookie)

    def test_archive_zip_sans_la_corbeille(self):
        import io
        import zipfile
        s, cookie = self.s, self.s.unlock()
        (s.lib / "z.txt").write_text("z", encoding="utf-8")
        s.post("/delete?f=z.txt", cookie)
        _, _, _ = s.fetch("GET", "/zip?f=", cookie=s.cookie)
        conn = http.client.HTTPConnection("127.0.0.1", s.port, timeout=10)
        conn.request("GET", "/zip?f=", headers={"Cookie": s.cookie})
        names = zipfile.ZipFile(io.BytesIO(conn.getresponse().read())).namelist()
        self.assertFalse([n for n in names if ".corbeille" in n], names)

    def test_barre_laterale_et_boite_de_suppression(self):
        page = self.s.get("/browse")[1]
        self.assertIn("href='/trash'", page)
        self.assertIn('"trash": true', page)


class CorbeilleDesactiveeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Server(18772, "BIBLIO_TRASH=0\n")

    @classmethod
    def tearDownClass(cls):
        cls.s.stop()

    def setUp(self):
        self.s.reset()

    def test_suppression_definitive_et_page_absente(self):
        s, cookie = self.s, self.s.unlock()
        status, answer = s.post("/delete?f=notes.txt", cookie)
        self.assertEqual((status, answer), (200, {"ok": True, "trashed": False}))
        self.assertFalse((s.lib / "notes.txt").exists())
        self.assertFalse((s.lib / ".corbeille").exists())
        self.assertEqual(s.get("/trash")[0], 404)
        browse = s.get("/browse")[1]
        self.assertNotIn("href='/trash'", browse)
        self.assertIn('"trash": false', browse)

    def test_les_elements_deja_presents_restent_restaurables(self):
        s = self.s
        trash = s.lib / ".corbeille"
        trash.mkdir()
        item_id = "1700000000000-abcdef"
        (trash / item_id).write_text("ancien", encoding="utf-8")
        (trash / f"{item_id}.json").write_text(json.dumps({"name": "vieux.txt", "path": "vieux.txt", "dir": False, "size": 6, "at": 1.7e9}), encoding="utf-8")
        status, page = s.get("/trash")
        self.assertEqual(status, 200)
        self.assertIn("vieux.txt", page)
        self.assertIn("BIBLIO_TRASH=0", page)
        status, answer = s.post(f"/trash/restore?id={item_id}", s.unlock())
        self.assertEqual((status, answer["path"]), (200, "vieux.txt"))
        self.assertEqual((s.lib / "vieux.txt").read_text(encoding="utf-8"), "ancien")


class ReglageTests(unittest.TestCase):
    def test_valeurs_du_reglage(self):
        sys.path.insert(0, str(ROOT))
        from app.config import parse_flag
        for raw in ("1", "true", "Oui", "ON", "", None):
            self.assertTrue(parse_flag(raw, True), raw)
        for raw in ("0", "false", "non", "OFF", " 0 "):
            self.assertFalse(parse_flag(raw, True), raw)
        self.assertFalse(parse_flag("", False))


if __name__ == "__main__":
    unittest.main()
