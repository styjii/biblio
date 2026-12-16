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


class CorbeilleSynchronisationTests(unittest.TestCase):
    """Régression : le compteur annonçait des éléments que la liste n'affichait pas (et qu'on ne pouvait ni restaurer ni supprimer)."""

    @classmethod
    def setUpClass(cls):
        cls.s = Server(18773)

    @classmethod
    def tearDownClass(cls):
        cls.s.stop()

    def setUp(self):
        self.s.reset()

    @property
    def trash_dir(self):
        return self.s.lib / ".corbeille"

    def counter(self, cookie=None):
        """Nombre affiché par la barre latérale (0 si aucune pastille)."""
        import re
        m = re.search(r"href='/trash'.*?<span class='sl-tag'>(\d+)</span>", self.s.get("/browse", cookie)[1], re.S)
        return int(m.group(1)) if m else 0

    def listed(self, cookie=None):
        import re
        return re.findall(r"class='titem' data-id='([^']+)'", self.s.get("/trash", cookie)[1])

    def plant(self, item_id, meta, data="x"):
        self.trash_dir.mkdir(exist_ok=True)
        if data is not None:
            (self.trash_dir / item_id).write_text(data, encoding="utf-8")
        if meta is not None:
            (self.trash_dir / f"{item_id}.json").write_text(meta, encoding="utf-8")

    def test_compteur_liste_et_disque_toujours_identiques(self):
        s, cookie = self.s, self.s.unlock()
        (s.lib / "vide").mkdir()
        for n in ("f1.txt", "f2.txt", "f3.txt"):
            (s.lib / n).write_text(n, encoding="utf-8")
            self.assertEqual(s.post(f"/delete?f={n}", cookie)[0], 200)
        for d in ("vide", "dossier"):                                   # dossier vide et dossier avec sous-dossier
            self.assertEqual(s.post(f"/delete?f={d}", cookie)[0], 200)
        self.assertEqual(len(self.listed(cookie)), 5)
        self.assertEqual(self.counter(cookie), 5)
        self.assertEqual(len(list(self.trash_dir.glob("*.json"))), 5)

    def test_fiche_corrompue_visible_restaurable_et_supprimable(self):
        s, cookie = self.s, self.s.unlock()
        self.plant("1700000000001-aaaaaa", "", "contenu 1")              # fiche vide (écriture interrompue)
        self.plant("1700000000002-bbbbbb", json.dumps({"name": "x", "path": 7}), "contenu 2")   # fiche mal typée
        self.plant("1700000000003-cccccc", None, "contenu 3")            # élément sans fiche
        self.assertEqual(sorted(self.listed(cookie)), ["1700000000001-aaaaaa", "1700000000002-bbbbbb", "1700000000003-cccccc"])
        self.assertEqual(self.counter(cookie), 3)
        status, answer = s.post("/trash/restore?id=1700000000001-aaaaaa", cookie)
        self.assertEqual((status, answer["ok"]), (200, True))
        self.assertEqual((s.lib / answer["path"]).read_text(encoding="utf-8"), "contenu 1")       # rien n'est perdu
        self.assertEqual(s.post("/trash/purge?id=1700000000003-cccccc", cookie)[0], 200)
        self.assertEqual(s.post("/trash/empty", cookie)[1]["count"], 1)
        self.assertEqual(self.listed(cookie), [])
        self.assertEqual(self.counter(cookie), 0)
        self.assertEqual([p.name for p in self.trash_dir.iterdir()], [])                           # plus aucun résidu sur le disque

    def test_fiche_sans_element_est_nettoyee_et_non_comptee(self):
        cookie = self.s.unlock()
        self.plant("1700000000004-dddddd", json.dumps({"name": "z", "path": "z"}), None)
        self.assertEqual(self.counter(cookie), 0)
        self.assertEqual(self.listed(cookie), [])
        self.assertEqual(list(self.trash_dir.glob("*.json")), [])

    def test_restauration_en_groupe_conserve_noms_et_structure(self):
        s, cookie = self.s, self.s.unlock()
        (s.lib / "vide").mkdir()
        (s.lib / "dossier" / "sous" / "profond").mkdir()
        (s.lib / "dossier" / "sous" / "profond" / "b.txt").write_text("b\n", encoding="utf-8")
        for target in ("notes.txt", "vide", "dossier"):
            s.post(f"/delete?f={target}", cookie)
        ids = self.listed(cookie)
        self.assertEqual(len(ids), 3)
        status, answer = s.post("/trash/restore?" + "&".join(f"id={i}" for i in ids), cookie)
        self.assertEqual((status, answer["ok"], answer["count"]), (200, True, 3))
        self.assertEqual((s.lib / "notes.txt").read_text(encoding="utf-8"), "bonjour\n")
        self.assertTrue((s.lib / "vide").is_dir() and not list((s.lib / "vide").iterdir()))
        self.assertEqual((s.lib / "dossier" / "sous" / "a.txt").read_text(encoding="utf-8"), "a\n")
        self.assertEqual((s.lib / "dossier" / "sous" / "profond" / "b.txt").read_text(encoding="utf-8"), "b\n")
        self.assertEqual((self.listed(cookie), self.counter(cookie)), ([], 0))

    def test_suppression_definitive_en_groupe_et_partielle(self):
        s, cookie = self.s, self.s.unlock()
        for n in ("g1.txt", "g2.txt", "g3.txt"):
            (s.lib / n).write_text(n, encoding="utf-8")
            s.post(f"/delete?f={n}", cookie)
        ids = self.listed(cookie)
        status, answer = s.post(f"/trash/purge?id={ids[0]}&id={ids[1]}", cookie)
        self.assertEqual((status, answer["ok"], answer["count"]), (200, True, 2))
        self.assertEqual(self.listed(cookie), [ids[2]])
        self.assertEqual(self.counter(cookie), 1)
        # un identifiant inconnu dans le lot n'empêche pas de traiter les autres, et il est signalé
        status, answer = s.post(f"/trash/purge?id={ids[2]}&id=1700000000009-ffffff", cookie)
        self.assertEqual((status, answer["count"], answer["missing"], answer["ok"]), (200, 1, 1, False))
        self.assertEqual(self.listed(cookie), [])

    def test_dossier_imbriques_restaures_dans_le_desordre_sans_perte(self):
        s, cookie = self.s, self.s.unlock()
        s.post("/delete?f=dossier/sous/a.txt", cookie)
        s.post("/delete?f=dossier/sous", cookie)
        s.post("/delete?f=dossier", cookie)
        for item_id in reversed(self.listed(cookie)):                    # du plus ancien au plus récent, puis l'inverse : jamais de perte
            self.assertEqual(s.post(f"/trash/restore?id={item_id}", cookie)[0], 200)
        found = sorted(p.relative_to(s.lib).as_posix() for p in s.lib.rglob("a.txt"))
        self.assertEqual(len(found), 1)
        self.assertEqual((s.lib / found[0]).read_text(encoding="utf-8"), "a\n")
        self.assertEqual(self.listed(cookie), [])

    def test_cadenas_verrouille_puis_deverrouille(self):
        s = self.s
        cookie = s.unlock()
        s.post("/delete?f=notes.txt", cookie)
        (item_id,) = self.listed(cookie)
        locked = s.cookie                                                  # session sans déverrouillage
        for path in (f"/trash/restore?id={item_id}", f"/trash/purge?id={item_id}", "/trash/empty"):
            status, _, body = s.fetch("POST", path, b"", XHR, locked)
            self.assertEqual((status, '"locked": true' in body), (403, True), path)
        self.assertEqual(self.listed(cookie), [item_id])                    # rien n'a bougé
        self.assertIn(item_id, s.get("/trash", locked)[1])                  # la page reste lisible et affiche l'élément
        self.assertEqual(s.post(f"/trash/restore?id={item_id}", cookie)[0], 200)   # et tout fonctionne après déverrouillage

    def test_page_vide_et_compteur_a_zero_apres_vidage(self):
        s, cookie = self.s, self.s.unlock()
        s.post("/delete?f=notes.txt", cookie)
        s.post("/trash/empty", cookie)
        self.assertIn("La corbeille est vide", s.get("/trash", cookie)[1])
        self.assertEqual(self.counter(cookie), 0)


class CorbeilleConservationTests(unittest.TestCase):
    """BIBLIO_TRASH_DAYS=30 : seuls les éléments de plus de 30 jours disparaissent ; un élément récupéré ne expire jamais d'emblée."""

    @classmethod
    def setUpClass(cls):
        cls.s = Server(18774, "BIBLIO_TRASH_DAYS=30\n")

    @classmethod
    def tearDownClass(cls):
        cls.s.stop()

    def test_delai_de_30_jours(self):
        s = self.s
        trash = s.lib / ".corbeille"
        trash.mkdir()
        old = time.time() - 31 * 86400
        recent = time.time() - 29 * 86400
        for item_id, at in (("1600000000001-aaaaaa", old), ("1600000000002-bbbbbb", recent)):
            (trash / item_id).write_text(item_id, encoding="utf-8")
            (trash / f"{item_id}.json").write_text(json.dumps({"name": item_id, "path": item_id, "dir": False, "size": 1, "at": at}), encoding="utf-8")
        (trash / "1600000000003-cccccc").write_text("sans fiche", encoding="utf-8")     # très ancien fichier, mais sans date connue
        os.utime(trash / "1600000000003-cccccc", (old - 999 * 86400, old - 999 * 86400))
        page = s.get("/trash")[1]
        self.assertNotIn("1600000000001-aaaaaa'", page)                 # expiré : supprimé
        self.assertFalse((trash / "1600000000001-aaaaaa").exists())
        self.assertIn("data-id='1600000000002-bbbbbb'", page)           # 29 jours : conservé
        self.assertIn("data-id='1600000000003-cccccc'", page)           # récupéré : le délai repart d'aujourd'hui
        self.assertTrue((trash / "1600000000003-cccccc").exists())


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
