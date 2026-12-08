"""Envoi de fichiers : tout est vérifié AVANT le transfert, côté serveur ; un échec ne laisse ni fichier partiel ni temporaire."""
import hashlib
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config, uploads  # noqa: E402

TOKEN, PASSWORD = "test-token", "test-password"
XHR = {"X-Requested-With": "biblio"}


class Server:
    """Un vrai serveur sur un dossier temporaire, déverrouillé et muni d'un jeton d'envoi."""

    def __init__(self, port, extra_env=""):
        self.port = port
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.lib = t / "lib"
        self.lib.mkdir()
        env = t / "test.env"
        env.write_text(f"BIBLIO_TOKEN={TOKEN}\nBIBLIO_PASSWORD={PASSWORD}\n{extra_env}", encoding="utf-8")
        env.chmod(0o600)
        self.cfg = t / "cfg"
        self.proc = subprocess.Popen(
            [sys.executable, "server.py", str(self.lib), "-p", str(port), "-e", str(env)], cwd=ROOT,
            env=dict(os.environ, XDG_CACHE_HOME=str(t / "cache"), XDG_CONFIG_HOME=str(self.cfg), HOME=str(t)),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(80):
            try:
                self.request("GET", "/")
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("le serveur ne démarre pas")
        status, r, _ = self.request("GET", f"/?token={TOKEN}")
        auth = r.getheader("Set-Cookie", "").split(";")[0]
        status, r, _ = self.request("POST", "/unlock", PASSWORD.encode(), XHR, auth)
        self.cookie = auth + "; " + r.getheader("Set-Cookie", "").split(";")[0]

    def request(self, method, path, body=None, headers=None, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        h = dict(headers or {})
        if cookie:
            h["Cookie"] = cookie
        conn.request(method, path, body=body, headers=h)
        r = conn.getresponse()
        return r.status, r, r.read().decode("utf-8", "replace")

    def ticket(self):
        status, _, body = self.request("POST", "/upload-auth", b"", XHR, self.cookie)
        return json.loads(body)["ticket"]

    def check(self, files, d="", over=False, ticket=None):
        """Contrôle préalable : files = [(nom, taille), …] -> liste des verdicts."""
        payload = json.dumps({"files": [{"n": n, "s": s} for n, s in files]}).encode()
        url = f"/upload-check?d={d}" + ("&o=1" if over else "")
        status, _, body = self.request("POST", url, payload, {**XHR, "X-Upload-Ticket": ticket or self.ticket(), "Content-Type": "application/json"},
                                       self.cookie)
        data = json.loads(body)
        return data["results"] if data.get("ok") else data

    def upload(self, name, data, d="", over=False, headers=None, ticket=None):
        url = f"/upload?d={d}&n={name}" + ("&o=1" if over else "")
        status, _, body = self.request("POST", url, data, {**XHR, "X-Upload-Ticket": ticket or self.ticket(), **(headers or {})}, self.cookie)
        return status, json.loads(body)

    def temporaires(self):
        return [p for p in self.lib.rglob("*") if p.name.endswith(".fl-tmp")]

    def stop(self):
        self.proc.terminate()
        self.proc.wait(timeout=5)
        self.tmp.cleanup()


class PrevalidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Server(18791, "BIBLIO_MAX_UPLOAD_MB=1\n")
        (cls.s.lib / "present.txt").write_text("original", encoding="utf-8")
        (cls.s.lib / "dossier").mkdir()

    @classmethod
    def tearDownClass(cls):
        cls.s.stop()

    def setUp(self):
        self.lib = self.s.lib

    # ---------------------------------------------------------------- contrôle préalable (rien n'est écrit)
    def test_controle_prealable_verdict_par_fichier(self):
        before = sorted(p.name for p in self.lib.rglob("*"))
        r = self.s.check([("nouveau.txt", 10), ("present.txt", 10), ("dossier", 10), ("a/../b.txt", 1), ("lisez.exe", 1),
                          ("gros.bin", 2 * 1024 * 1024)])
        self.assertEqual([x["ok"] for x in r], [True, False, False, False, False, False])
        self.assertEqual([x.get("code") for x in r], [None, "exists", "exists", "name", "type", "size"])
        self.assertIn("coche « Remplacer »", r[1]["error"])
        self.assertIn("Un dossier porte déjà ce nom", r[2]["error"])
        self.assertIn("(.exe)", r[4]["error"])
        self.assertIn("trop volumineux", r[5]["error"])
        self.assertEqual(sorted(p.name for p in self.lib.rglob("*")), before)      # le contrôle n'a rien créé (ni fichier, ni temporaire)

    def test_controle_autorise_le_remplacement_demande(self):
        self.assertTrue(self.s.check([("present.txt", 3)], over=True)[0]["ok"])

    def test_controle_doublons_dans_le_lot(self):
        r = self.s.check([("x/a.txt", 1), ("x/a.txt", 1), ("x/b.txt", 1)])
        self.assertEqual([x["ok"] for x in r], [True, False, True])
        self.assertEqual(r[1]["code"], "dup")

    def test_controle_refuse_les_noms_reserves(self):
        r = self.s.check([(".corbeille/a.txt", 1), ("a.fl-tmp", 1), ("/etc/passwd", 1), ("", 1), ("a\\b.txt", 1)])
        self.assertFalse(any(x["ok"] for x in r), r)
        self.assertIn("corbeille", r[0]["error"])
        self.assertIn(".fl-tmp", r[1]["error"])

    def test_controle_dossier_intermediaire_qui_est_un_fichier(self):
        r = self.s.check([("present.txt/sous.txt", 1)])
        self.assertFalse(r[0]["ok"])
        self.assertIn("n'est pas un dossier", r[0]["error"])

    def test_controle_destination_introuvable_ou_interdite(self):
        self.assertEqual(self.s.check([("a.txt", 1)], d="absent")[0]["code"], "dest")
        self.assertEqual(self.s.check([("a.txt", 1)], d="..")[0]["code"], "path")

    def test_controle_exige_ticket_et_deverrouillage(self):
        payload = json.dumps({"files": [{"n": "a.txt", "s": 1}]}).encode()
        status, _, body = self.s.request("POST", "/upload-check", payload, {**XHR, "X-Upload-Ticket": "faux"}, self.s.cookie)
        self.assertEqual((status, json.loads(body)["code"]), (403, "ticket"))
        status, _, body = self.s.request("POST", "/upload-check", payload, {**XHR, "X-Upload-Ticket": self.s.ticket()}, self.s.cookie.split(";")[0])
        self.assertEqual((status, json.loads(body)["code"]), (403, "locked"))

    def test_controle_corps_illisible(self):
        status, _, body = self.s.request("POST", "/upload-check", b"pas du json", {**XHR, "X-Upload-Ticket": self.s.ticket()}, self.s.cookie)
        self.assertEqual(status, 400)

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "droits Unix, hors administrateur")
    def test_controle_dossier_non_inscriptible(self):
        locked = self.lib / "ferme"
        locked.mkdir()
        locked.chmod(0o555)
        try:
            r = self.s.check([("a.txt", 1)], d="ferme")
            self.assertFalse(r[0]["ok"])
            self.assertEqual(r[0]["code"], "perm")
            self.assertIn("Écriture refusée", r[0]["error"])
        finally:
            locked.chmod(0o755)

    # ---------------------------------------------------------------- envoi : mêmes contrôles, avant de lire le corps
    def test_envoi_nominal(self):
        status, body = self.s.upload("ok.txt", b"contenu")
        self.assertEqual((status, body["ok"]), (200, True))
        self.assertEqual((self.lib / "ok.txt").read_bytes(), b"contenu")
        self.assertEqual(self.s.temporaires(), [])

    def test_envoi_ne_remplace_jamais_sans_autorisation(self):
        status, body = self.s.upload("present.txt", b"ECRASE")
        self.assertEqual(status, 409)
        self.assertIn("Déjà présent", body["error"])
        self.assertEqual((self.lib / "present.txt").read_text(), "original")
        self.assertEqual(self.s.temporaires(), [])

    def test_envoi_avec_autorisation_remplace(self):
        (self.lib / "remplace.txt").write_text("avant", encoding="utf-8")
        status, body = self.s.upload("remplace.txt", b"apres", over=True)
        self.assertEqual(status, 200)
        self.assertEqual((self.lib / "remplace.txt").read_text(), "apres")
        self.assertEqual(self.s.temporaires(), [])

    def test_envoi_refuse_type_et_noms_meme_sans_controle_prealable(self):
        for name, code in (("virus.exe", "type"), ("a.txt.BAT", "type"), (".corbeille/x.txt", "name"), ("evil.fl-tmp", "name")):
            with self.subTest(name=name):
                status, body = self.s.upload(name, b"x")
                self.assertEqual(body["code"], code)
                self.assertGreaterEqual(status, 400)
        self.assertFalse((self.lib / "virus.exe").exists())
        self.assertEqual(self.s.temporaires(), [])

    def test_envoi_trop_volumineux_refuse_avant_ecriture(self):
        status, body = self.s.upload("gros.bin", b"0" * (1024 * 1024 + 1))
        self.assertEqual(status, 413)
        self.assertFalse((self.lib / "gros.bin").exists())
        self.assertEqual(self.s.temporaires(), [])

    def test_somme_de_controle_correcte(self):
        data = b"integrite" * 100
        status, body = self.s.upload("sain.bin", data, headers={"X-Upload-Sha256": hashlib.sha256(data).hexdigest()})
        self.assertEqual(status, 200, body)
        self.assertEqual((self.lib / "sain.bin").read_bytes(), data)

    def test_somme_de_controle_fausse_rien_n_est_enregistre(self):
        status, body = self.s.upload("neuf/sous/corrompu.bin", b"abc", headers={"X-Upload-Sha256": "0" * 64})
        self.assertEqual((status, body["code"]), (422, "integrity"))
        self.assertIn("Rien n'a été enregistré", body["error"])
        self.assertFalse((self.lib / "neuf").exists(), "les dossiers créés pour l'envoi doivent être retirés")
        self.assertEqual(self.s.temporaires(), [])

    def test_somme_de_controle_mal_formee_refusee_avant_le_transfert(self):
        status, body = self.s.upload("x.bin", b"abc", headers={"X-Upload-Sha256": "zzz"})
        self.assertEqual((status, body["code"]), (400, "sha"))

    def test_echec_ne_remplace_pas_l_original(self):
        (self.lib / "intact.txt").write_text("precieux", encoding="utf-8")
        status, body = self.s.upload("intact.txt", b"abc", over=True, headers={"X-Upload-Sha256": "1" * 64})
        self.assertEqual(status, 422)
        self.assertEqual((self.lib / "intact.txt").read_text(), "precieux")

    def test_envoi_de_dossier_cree_les_sous_dossiers(self):
        status, body = self.s.upload("projet/src/a.txt", b"a")
        self.assertEqual(status, 200)
        self.assertEqual((self.lib / "projet" / "src" / "a.txt").read_bytes(), b"a")

    # ---------------------------------------------------------------- interruption : pas de transfert partiel
    def _raw_upload(self, name, declared, sent, close=True):
        s = socket.create_connection(("127.0.0.1", self.s.port), timeout=10)
        head = (f"POST /upload?d=&n={name} HTTP/1.1\r\nHost: x\r\nCookie: {self.s.cookie}\r\nX-Requested-With: biblio\r\n"
                f"X-Upload-Ticket: {self.s.ticket()}\r\nContent-Length: {declared}\r\n\r\n").encode()
        s.sendall(head + sent)
        if close:
            s.close()
            return None
        return s

    def _wait_idle(self, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if not self.s.temporaires():
                return True
            time.sleep(0.1)
        return False

    def test_client_qui_coupe_en_cours_d_envoi_ne_laisse_rien(self):
        self._raw_upload("coupe/partiel.bin", 100000, b"x" * 1000)
        self.assertTrue(self._wait_idle(), "temporaire resté après une coupure")
        time.sleep(0.3)
        self.assertFalse((self.lib / "coupe" / "partiel.bin").exists(), "un fichier partiel ne doit jamais apparaître")
        self.assertFalse((self.lib / "coupe").exists(), "le dossier créé pour l'envoi doit être retiré")

    # ---------------------------------------------------------------- concurrence
    def test_deux_envois_simultanes_du_meme_fichier(self):
        first = self._raw_upload("simultane.bin", 100, b"a" * 10, close=False)
        time.sleep(0.6)                                          # le premier est en cours de réception
        status, body = self.s.upload("simultane.bin", b"b" * 5, over=True)
        self.assertEqual((status, body["code"]), (409, "busy"))
        self.assertIn("déjà en cours", body["error"])
        first.sendall(b"a" * 90)
        reply = first.recv(4096).decode("utf-8", "replace")
        first.close()
        self.assertIn("200", reply.split("\r\n")[0])
        self.assertEqual((self.lib / "simultane.bin").read_bytes(), b"a" * 100)
        self.assertEqual(self.s.temporaires(), [])
        # le contrôle préalable voit aussi qu'un envoi est en cours
        second = self._raw_upload("encours.bin", 100, b"a" * 10, close=False)
        time.sleep(0.6)
        self.assertEqual(self.s.check([("encours.bin", 5)], over=True)[0]["code"], "busy")
        second.sendall(b"a" * 90)
        second.recv(4096)
        second.close()

    def test_envois_paralleles_de_fichiers_differents(self):
        results = []

        def send(i):
            results.append(self.s.upload(f"para{i}.bin", bytes([i]) * 2000)[0])

        threads = [threading.Thread(target=send, args=(i,)) for i in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(results, [200] * 8)
        for i in range(8):
            self.assertEqual((self.lib / f"para{i}.bin").read_bytes(), bytes([i]) * 2000)
        self.assertEqual(self.s.temporaires(), [])

    def test_deux_envois_simultanes_nouveau_fichier_un_seul_gagne(self):
        statuses = []
        barrier = threading.Barrier(2)

        def send(tag):
            ticket = self.s.ticket()
            barrier.wait()
            statuses.append(self.s.upload("course.bin", tag * 3000, ticket=ticket)[0])

        threads = [threading.Thread(target=send, args=(t,)) for t in (b"A", b"B")]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(statuses), [200, 409])
        data = (self.lib / "course.bin").read_bytes()
        self.assertIn(data, (b"A" * 3000, b"B" * 3000))           # contenu entier d'un seul des deux, jamais mélangé
        self.assertEqual(self.s.temporaires(), [])


class SpaceAndTempTests(unittest.TestCase):
    """Espace disque sur un serveur sans limite de taille ; temporaires laissés par un arrêt brutal."""

    @classmethod
    def setUpClass(cls):
        cls.s = Server(18792, "BIBLIO_MAX_UPLOAD_MB=0\n")

    @classmethod
    def tearDownClass(cls):
        cls.s.stop()

    def test_espace_disque_insuffisant_detecte_avant_le_transfert(self):
        r = self.s.check([("enorme.bin", 10 ** 18)])
        self.assertFalse(r[0]["ok"])
        self.assertEqual((r[0]["code"], r[0]["status"]), ("space", 507))
        self.assertIn("Espace disque insuffisant", r[0]["error"])
        self.assertIn("marge de sécurité", r[0]["error"])

    def test_envoi_refuse_avant_de_lire_le_corps(self):
        """Content-Length annonce 1 Eo mais aucun octet de corps n'est envoyé : la réponse 507 arrive quand même, donc la vérification précède la lecture."""
        sock = socket.create_connection(("127.0.0.1", self.s.port), timeout=10)
        sock.sendall((f"POST /upload?d=&n=enorme.bin HTTP/1.1\r\nHost: x\r\nCookie: {self.s.cookie}\r\nX-Requested-With: biblio\r\n"
                      f"X-Upload-Ticket: {self.s.ticket()}\r\nContent-Length: {10 ** 18}\r\n\r\n").encode())
        raw = b""
        while True:                                              # le serveur ferme la connexion après le refus : on lit jusqu'à la fin
            chunk = sock.recv(8192)
            if not chunk:
                break
            raw += chunk
        sock.close()
        reply = raw.decode("utf-8", "replace")
        self.assertIn(" 507 ", reply.split("\r\n")[0])
        self.assertIn("Espace disque insuffisant", reply)
        self.assertFalse((self.s.lib / "enorme.bin").exists())
        self.assertEqual(self.s.temporaires(), [])

    def test_espace_cumule_sur_le_lot(self):
        free = uploads._free_space(self.s.lib)
        each = max(free // 3, 1)                                    # trois fichiers qui, ensemble, dépassent l'espace libre
        r = self.s.check([("a.bin", each), ("b.bin", each), ("c.bin", each), ("d.bin", each)])
        self.assertEqual(r[0]["ok"], True)
        self.assertFalse(r[-1]["ok"])
        self.assertEqual(r[-1]["code"], "space")

    def test_nettoyage_des_temporaires_apres_arret_brutal(self):
        orphan = self.s.lib / ".up-0123456789ab.fl-tmp"
        orphan.write_bytes(b"restes")
        stranger = self.s.lib / "important.txt"                      # un fichier qui n'est pas un temporaire n'est jamais touché
        stranger.write_text("garde", encoding="utf-8")
        journal = self.s.cfg / "biblio" / "uploads"
        journal.mkdir(parents=True, exist_ok=True)
        (journal / "a.json").write_text(json.dumps({"tmp": str(orphan)}), encoding="utf-8")
        (journal / "b.json").write_text(json.dumps({"tmp": str(stranger)}), encoding="utf-8")
        (journal / "c.json").write_text("pas du json", encoding="utf-8")
        with mock.patch.object(config, "CONFIG_DIR", self.s.cfg / "biblio"):
            self.assertEqual(uploads.sweep_orphans(), 1)
        self.assertFalse(orphan.exists())
        self.assertEqual(stranger.read_text(), "garde")
        self.assertEqual(list(journal.glob("*.json")), [])


class UnitTests(unittest.TestCase):
    def test_types_par_defaut_et_derniere_extension(self):
        with mock.patch.object(config, "UPLOAD_ALLOWED", ""), mock.patch.object(config, "UPLOAD_BLOCKED", None):
            for name in ("film.mp4", "doc.pdf", "Makefile", "archive.tar.gz", "script.py"):
                self.assertIsNone(uploads.type_problem(name), name)
            for name in ("setup.exe", "a.pdf.exe", "A.BAT", "x.exe ", "y.exe.", "z.PS1"):
                self.assertIn("refusé", uploads.type_problem(name) or "", name)

    def test_liste_blanche_par_categorie_et_extension(self):
        with mock.patch.object(config, "UPLOAD_ALLOWED", "video, .pdf"), mock.patch.object(config, "UPLOAD_BLOCKED", None):
            self.assertIsNone(uploads.type_problem("a.mkv"))
            self.assertIsNone(uploads.type_problem("a.pdf"))
            self.assertIn("non autorisé", uploads.type_problem("a.png"))
            self.assertIn("sans extension", uploads.type_problem("LICENSE"))
        with mock.patch.object(config, "UPLOAD_ALLOWED", "image, sans-extension"), mock.patch.object(config, "UPLOAD_BLOCKED", None):
            self.assertIsNone(uploads.type_problem("LICENSE"))

    def test_liste_noire_personnalisee_remplace_celle_par_defaut(self):
        with mock.patch.object(config, "UPLOAD_ALLOWED", ""), mock.patch.object(config, "UPLOAD_BLOCKED", "none"):
            self.assertIsNone(uploads.type_problem("setup.exe"))
        with mock.patch.object(config, "UPLOAD_ALLOWED", ""), mock.patch.object(config, "UPLOAD_BLOCKED", ".iso, .dmg"):
            self.assertIsNone(uploads.type_problem("setup.exe"))
            self.assertIn("refusé", uploads.type_problem("disque.ISO"))

    def test_valeurs_inconnues_signalees(self):
        with mock.patch.object(config, "UPLOAD_ALLOWED", "videos, .pdf"), mock.patch.object(config, "UPLOAD_BLOCKED", None):
            self.assertTrue(any("videos" in w for w in uploads.policy_warnings()))

    def test_noms_windows(self):
        for bad in ("a:b.txt", "ADS.txt:cache", "CON.txt", "dossier/nul", "a.txt.", "a.txt ", "x?.txt", "LPT1"):
            self.assertIsNotNone(uploads.name_problem(bad, windows=True), bad)
        for good in ("a b.txt", "dossier/ok.tar.gz", "console.txt"):
            self.assertIsNone(uploads.name_problem(good, windows=True), good)
        self.assertIsNone(uploads.name_problem("a:b.txt", windows=False))       # légal ailleurs que sous Windows

    def test_marge_de_securite(self):
        self.assertEqual(uploads.needed_space(0), config.UPLOAD_MIN_FREE)
        big = 100 * 1024 ** 3
        self.assertEqual(uploads.needed_space(big), big + int(big * config.UPLOAD_FREE_RATIO))

    def test_reservation_d_espace_entre_envois_simultanes(self):
        guard = uploads.UploadGuard()
        with mock.patch.object(uploads, "_free_space", return_value=uploads.needed_space(1000) + 500):
            t1, bad = guard.begin(Path("/x/a"), 1, Path("/x"), 1000)
            self.assertIsNone(bad)
            t2, bad = guard.begin(Path("/x/b"), 1, Path("/x"), 1000)          # même volume : l'espace du premier est déjà réservé
            self.assertEqual((t2, bad.code, bad.status), (None, "space", 507))
            t3, bad = guard.begin(Path("/y/c"), 2, Path("/y"), 1000)          # autre volume : pas concerné
            self.assertIsNone(bad)
            guard.end(Path("/x/a"), t1)
            t4, bad = guard.begin(Path("/x/b"), 1, Path("/x"), 1000)          # l'espace est rendu à la fin du premier envoi
            self.assertIsNone(bad)

    def test_meme_fichier_en_cours(self):
        guard = uploads.UploadGuard()
        with mock.patch.object(uploads, "_free_space", return_value=None):
            t1, _ = guard.begin(Path("/x/a"), 1, Path("/x"), 1)
            t2, bad = guard.begin(Path("/x/a"), 1, Path("/x"), 1)
            self.assertEqual((t2, bad.code), (None, "busy"))
            guard.end(Path("/x/a"), t1)
            self.assertIsNone(guard.begin(Path("/x/a"), 1, Path("/x"), 1)[1])


if __name__ == "__main__":
    unittest.main()
