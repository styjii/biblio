"""Transport HTTP du serveur réel : connexions persistantes, plages d'octets, validateurs de cache, compression, rafales de connexions.

Ces propriétés conditionnent la fluidité sur un WLAN (voir tools/bench_wlan.py pour les mesures)."""
import gzip
import http.client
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

from app import config
from app.cli import BiblioServer
from app.filesystem import rel_of

ROOT = Path(__file__).resolve().parent.parent
PORT = 18811
TOKEN = "transport-token"
PASSWORD = "transport-password"
XHR = {"X-Requested-With": "biblio"}
SIZE = 3 * 1024 * 1024 + 123


class TransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        lib = tmp / "lib"
        lib.mkdir()
        cls.notes = lib / "notes.txt"
        cls.notes.write_text("0123456789" * 100, encoding="utf-8")
        cls.payload = bytes(i * 7 % 251 for i in range(251)) * (SIZE // 251) + b"fin"
        (lib / "gros.bin").write_bytes(cls.payload)
        env = tmp / "test.env"
        env.write_text(f"BIBLIO_TOKEN={TOKEN}\nBIBLIO_PASSWORD={PASSWORD}\n", encoding="utf-8")
        env.chmod(0o600)
        cls.proc = subprocess.Popen(
            [sys.executable, "server.py", str(lib), "-p", str(PORT), "-e", str(env)], cwd=ROOT,
            env=dict(os.environ, XDG_CACHE_HOME=str(tmp / "cache"), XDG_CONFIG_HOME=str(tmp / "cfg"), HOME=str(tmp)),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=1)
                conn.request("GET", "/")
                conn.getresponse().read()
                conn.close()
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("le serveur ne démarre pas")
        conn = http.client.HTTPConnection("127.0.0.1", PORT)
        conn.request("GET", f"/?token={TOKEN}")
        r = conn.getresponse()
        r.read()
        cls.cookie = r.getheader("Set-Cookie", "").split(";")[0]
        conn.close()

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=5)
        cls.tmp.cleanup()

    def conn(self):
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
        self.addCleanup(c.close)
        return c

    def get(self, conn, path, headers=None):
        conn.request("GET", path, headers={"Cookie": self.cookie, **(headers or {})})
        r = conn.getresponse()
        return r, r.read()

    # ---------- connexions persistantes ----------
    def test_une_connexion_sert_plusieurs_requetes(self):
        c = self.conn()
        r1, body1 = self.get(c, "/lock-state")
        sock = c.sock
        self.assertFalse(r1.will_close, "HTTP/1.1 : la connexion doit rester ouverte")
        r2, body2 = self.get(c, "/lock-state")
        self.assertIs(c.sock, sock, "la même connexion TCP a servi la deuxième requête")
        self.assertEqual((r1.status, body1), (r2.status, body2))

    def test_plage_complete_puis_requete_suivante_sur_la_meme_connexion(self):
        """Le Content-Length d'une plage est exact : la requête suivante n'est pas décalée."""
        c = self.conn()
        r, body = self.get(c, "/raw?f=gros.bin", {"Range": "bytes=100-199"})
        sock = c.sock
        self.assertEqual((r.status, len(body)), (206, 100))
        self.assertEqual(body, self.payload[100:200])
        self.assertEqual(r.getheader("Content-Range"), f"bytes 100-199/{len(self.payload)}")
        r, body = self.get(c, "/raw?f=notes.txt")
        self.assertEqual(r.status, 200)
        self.assertEqual(body, self.notes.read_bytes())
        self.assertIs(c.sock, sock)

    def test_erreur_404_ne_desynchronise_pas_la_connexion(self):
        c = self.conn()
        r, _ = self.get(c, "/raw?f=inexistant.bin")
        self.assertEqual(r.status, 404)
        c2 = self.conn()
        r, body = self.get(c2, "/raw?f=notes.txt")
        self.assertEqual((r.status, body), (200, self.notes.read_bytes()))

    def test_post_avec_corps_ferme_la_connexion_et_l_annonce(self):
        c = self.conn()
        c.request("POST", "/save?f=notes.txt", body=b"x" * 50, headers={"Cookie": self.cookie, **XHR, "Content-Type": "text/plain"})
        r = c.getresponse()
        r.read()
        self.assertTrue(r.will_close, "un corps de requête a pu rester non lu : « Connection: close » doit être annoncé")

    def test_post_sans_corps_garde_la_connexion(self):
        c = self.conn()
        c.request("POST", "/upload-auth", body=b"", headers={"Cookie": self.cookie, **XHR})
        r = c.getresponse()
        r.read()
        self.assertFalse(r.will_close)

    def test_lecture_abandonnee_ne_bloque_pas_le_serveur(self):
        """Saut dans la timeline : le navigateur ferme sa lecture en cours ; le serveur sert aussitôt la suivante."""
        for _ in range(5):
            c = self.conn()
            c.request("GET", "/raw?f=gros.bin", headers={"Cookie": self.cookie, "Range": "bytes=0-"})
            r = c.getresponse()
            self.assertEqual(r.status, 206)
            r.read(1000)
            c.close()
        c = self.conn()
        r, body = self.get(c, "/raw?f=gros.bin", {"Range": f"bytes={len(self.payload) - 10}-"})
        self.assertEqual(body, self.payload[-10:])

    # ---------- plages d'octets ----------
    def test_plages(self):
        total = len(self.payload)
        cases = {
            "bytes=0-": (0, total - 1), "bytes=5-9": (5, 9), "bytes=-10": (total - 10, total - 1),
            f"bytes={total - 5}-{total + 500}": (total - 5, total - 1), "bytes=0-0": (0, 0),
        }
        for header, (a, b) in cases.items():
            c = self.conn()
            r, body = self.get(c, "/raw?f=gros.bin", {"Range": header})
            self.assertEqual(r.status, 206, header)
            self.assertEqual(r.getheader("Content-Range"), f"bytes {a}-{b}/{total}", header)
            self.assertEqual(body, self.payload[a:b + 1], header)
            self.assertEqual(r.getheader("Accept-Ranges"), "bytes")

    def test_plages_invalides(self):
        total = len(self.payload)
        for header in (f"bytes={total}-", f"bytes={total + 10}-{total + 20}", "bytes=-0", "bytes=9-5"):
            c = self.conn()
            r, body = self.get(c, "/raw?f=gros.bin", {"Range": header})
            self.assertEqual(r.status, 416, header)
            self.assertEqual(r.getheader("Content-Range"), f"bytes */{total}")
        for header in ("bytes=abc", "items=0-5", "bytes=0-5,10-20"):          # non pris en charge : le fichier entier, comme avant
            c = self.conn()
            r, body = self.get(c, "/raw?f=gros.bin", {"Range": header})
            self.assertEqual((r.status, len(body)), (200, total), header)

    # ---------- validateurs de cache ----------
    def test_etag_et_304(self):
        c = self.conn()
        r, body = self.get(c, "/raw?f=notes.txt")
        etag, modified = r.getheader("ETag"), r.getheader("Last-Modified")
        self.assertTrue(etag and modified)
        self.assertIn("no-cache", r.getheader("Cache-Control"))
        r, body = self.get(c, "/raw?f=notes.txt", {"If-None-Match": etag})
        self.assertEqual((r.status, body), (304, b""))
        self.assertEqual(r.getheader("ETag"), etag)
        r, body = self.get(c, "/raw?f=notes.txt", {"If-Modified-Since": modified})
        self.assertEqual((r.status, body), (304, b""))
        r, body = self.get(c, "/raw?f=notes.txt", {"If-None-Match": '"autre"'})
        self.assertEqual((r.status, len(body)), (200, len(self.notes.read_bytes())))
        self.assertFalse(c.sock is None, "la connexion survit à un 304")

    def test_fichier_modifie_nouvel_etag(self):
        path = Path(self.tmp.name) / "lib" / "change.txt"
        path.write_text("v1", encoding="utf-8")
        c = self.conn()
        r, _ = self.get(c, "/raw?f=change.txt")
        old = r.getheader("ETag")
        time.sleep(0.02)
        path.write_text("version 2", encoding="utf-8")
        r, body = self.get(c, "/raw?f=change.txt", {"If-None-Match": old})
        self.assertEqual((r.status, body), (200, b"version 2"), "un fichier modifié n'est jamais servi périmé")
        self.assertNotEqual(r.getheader("ETag"), old)

    def test_if_range(self):
        c = self.conn()
        r, _ = self.get(c, "/raw?f=gros.bin", {"Range": "bytes=0-9"})
        etag = r.getheader("ETag")
        r, body = self.get(c, "/raw?f=gros.bin", {"Range": "bytes=10-19", "If-Range": etag})
        self.assertEqual((r.status, body), (206, self.payload[10:20]))
        r, body = self.get(c, "/raw?f=gros.bin", {"Range": "bytes=10-19", "If-Range": '"ancienne-version"'})
        self.assertEqual((r.status, len(body)), (200, len(self.payload)), "fichier changé depuis : pas un morceau d'une autre version")

    def test_les_pages_restent_sans_cache(self):
        r, _ = self.get(self.conn(), "/", {"Accept-Encoding": "gzip"})
        self.assertEqual(r.getheader("Cache-Control"), "no-store")

    # ---------- compression ----------
    def test_page_html_compressee_si_acceptee(self):
        c = self.conn()
        r, packed = self.get(c, "/", {"Accept-Encoding": "gzip, deflate, br"})
        self.assertEqual(r.getheader("Content-Encoding"), "gzip")
        self.assertIn("Accept-Encoding", r.getheader("Vary"))
        self.assertEqual(int(r.getheader("Content-Length")), len(packed))
        html = gzip.decompress(packed).decode("utf-8")
        self.assertIn("</html>", html.lower())
        r, plain = self.get(c, "/")
        self.assertIsNone(r.getheader("Content-Encoding"))
        self.assertLess(len(packed), len(plain) / 3, "le HTML embarque CSS et JS : la compression doit en retirer plus des deux tiers")
        self.assertEqual(html, plain.decode("utf-8"))

    def test_gzip_refuse_ou_absent(self):
        for value in ("gzip;q=0", "identity", "br"):
            r, body = self.get(self.conn(), "/", {"Accept-Encoding": value})
            self.assertIsNone(r.getheader("Content-Encoding"), value)
            self.assertIn(b"</html>", body.lower())

    def test_script_d_envoi_valide_par_etag(self):
        c = self.conn()
        r, packed = self.get(c, "/static/upload-worker.js", {"Accept-Encoding": "gzip"})
        etag = r.getheader("ETag")
        self.assertEqual((r.status, r.getheader("Content-Encoding")), (200, "gzip"))
        raw = gzip.decompress(packed)
        r, plain = self.get(c, "/static/upload-worker.js")
        self.assertEqual(plain, raw)
        r, body = self.get(c, "/static/upload-worker.js", {"If-None-Match": etag, "Accept-Encoding": "gzip"})
        self.assertEqual((r.status, body), (304, b""))

    # ---------- rafale de connexions ----------
    def test_file_d_attente_des_connexions(self):
        self.assertGreaterEqual(BiblioServer.request_queue_size, 128, "listen(5) fait perdre des SYN : 1 s de retard par connexion refusée")
        self.assertTrue(BiblioServer.daemon_threads)

    def test_rafale_de_connexions_simultanees(self):
        delays, lock = [], threading.Lock()
        start = threading.Barrier(80)

        def one():
            s = socket.socket()
            start.wait()
            t0 = time.monotonic()
            s.connect(("127.0.0.1", PORT))
            s.sendall(f"GET /lock-state HTTP/1.1\r\nHost: x\r\nCookie: {self.cookie}\r\nConnection: close\r\n\r\n".encode())
            s.recv(4096)
            s.close()
            with lock:
                delays.append(time.monotonic() - t0)

        threads = [threading.Thread(target=one) for _ in range(80)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(delays), 80)
        self.assertLess(max(delays), 0.9, "aucune connexion ne doit attendre la retransmission d'un SYN (1 s)")

    def test_requete_invalide_ou_connexion_fermee_net_ne_genent_pas_le_service(self):
        for raw in (b"\x00\x01garbage\r\n\r\n", b"GET / HTTP/9.9\r\n\r\n", b"GET /raw?f=gros.bin HTTP/1.1\r\nHost: x\r\n"):    # la dernière : requête jamais terminée, puis fermée
            s = socket.create_connection(("127.0.0.1", PORT))
            s.sendall(raw)
            s.close()
        r, body = self.get(self.conn(), "/raw?f=notes.txt")
        self.assertEqual((r.status, body), (200, self.notes.read_bytes()))


class RelOfTests(unittest.TestCase):
    """rel_of : découpage de chaîne, même résultat que Path.relative_to dans tous les cas."""

    def _rel(self, root, p):
        from unittest.mock import PropertyMock
        with mock.patch.object(type(config.library), "root", new=PropertyMock(return_value=root)):
            return rel_of(p)

    def test_equivalence_avec_relative_to(self):
        root = Path("/a/biblio")
        for rel in ("x.mp4", "dossier/x.mp4", "d é/Série 10/x y.mp4", "a/../b.mp4", "dossier/sous dossier/", ".cache/x", "x.tar.gz"):
            p = root / rel
            self.assertEqual(self._rel(root, p), p.relative_to(root).as_posix(), rel)

    def test_racine_a_la_racine_du_disque(self):
        root = Path("/")
        self.assertEqual(self._rel(root, Path("/video.mp4")), "video.mp4")
        self.assertEqual(self._rel(root, Path("/a/b.mp4")), "a/b.mp4")

    def test_prefixe_commun_n_est_pas_un_dossier_parent(self):
        """« /a/biblio2/x » n'est PAS dans « /a/biblio » : même erreur qu'avant."""
        with self.assertRaises(ValueError):
            self._rel(Path("/a/biblio"), Path("/a/biblio2/x.mp4"))
        with self.assertRaises(ValueError):
            self._rel(Path("/a/biblio"), Path("/ailleurs/x.mp4"))

    def test_chemin_egal_a_la_racine(self):
        root = Path("/a/biblio")
        self.assertEqual(self._rel(root, root), root.relative_to(root).as_posix())


if __name__ == "__main__":
    unittest.main()
