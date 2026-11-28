"""« .ts » : code TypeScript OU vidéo MPEG Transport Stream. Le contenu tranche, partout dans la bibliothèque."""
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from app import config
from app.filesystem import card_kind, guess_mime, has_mpegts_signature, is_mpegts, kind_of
from app.media import media

ROOT = Path(__file__).resolve().parent.parent
PORT = 18772
TOKEN = "test-token"

CODE = "export interface User { id: number; name: string }\nconst u: User = { id: 1, name: 'a' };\n"


def mpegts(packet=188, count=12, prefix=0):
    """Flux MPEG-TS synthétique : paquets « 0x47 PID ... » (paquets nuls 0x1FFF), avec la variante M2TS (préfixe de 4 octets) si demandé."""
    body = bytes([0x47, 0x1F, 0xFF, 0x10]) + b"\xff" * (188 - 4)
    pad = b"\x00" * (packet - 188 - prefix) if packet > 188 + prefix else b""
    return b"".join(b"\x00" * prefix + body + pad for _ in range(count))


class SignatureTests(unittest.TestCase):
    def test_variantes_mpegts(self):
        self.assertTrue(has_mpegts_signature(mpegts(188)))
        self.assertTrue(has_mpegts_signature(mpegts(192, prefix=4)))     # M2TS : horodatage avant chaque paquet
        self.assertTrue(has_mpegts_signature(mpegts(204)))               # avec correction d'erreurs

    def test_typescript_n_est_pas_mpegts(self):
        self.assertFalse(has_mpegts_signature(CODE.encode()))
        self.assertFalse(has_mpegts_signature(b""))
        self.assertFalse(has_mpegts_signature(b"G" + b"x" * 400))       # un « G » (0x47) isolé ne suffit pas

    def test_un_seul_paquet_ou_synchro_perdue_refuse(self):
        self.assertFalse(has_mpegts_signature(mpegts(188, count=2)))
        broken = bytearray(mpegts(188, count=8))
        broken[188 * 2] = 0x00                                          # synchro perdue au 3e paquet
        self.assertFalse(has_mpegts_signature(bytes(broken)))


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data):
        p = self.t / name
        p.write_bytes(data if isinstance(data, bytes) else data.encode())
        return p

    def test_classement_par_contenu(self):
        code, video = self.write("service.ts", CODE), self.write("match.ts", mpegts())
        self.assertEqual((kind_of(code), card_kind(code)), ("text", "text"))
        self.assertEqual((kind_of(video), card_kind(video)), ("video", "video"))
        self.assertTrue(is_mpegts(video) and not is_mpegts(code))

    def test_type_mime(self):
        self.assertEqual(guess_mime(self.write("a.ts", mpegts())), "video/mp2t")
        self.assertEqual(guess_mime(self.write("b.ts", CODE)), "text/typescript; charset=utf-8")

    def test_extension_en_majuscules_et_fichier_illisible(self):
        self.assertEqual(kind_of(self.write("CLIP.TS", mpegts())), "video")
        self.assertEqual(kind_of(self.t / "absent.ts"), "text")         # illisible : traité comme du code, sans exception

    def test_changement_de_contenu_pris_en_compte(self):
        p = self.write("x.ts", CODE)
        self.assertEqual(kind_of(p), "text")
        p.write_bytes(mpegts(count=20))                                  # taille différente : la mémoire n'est pas réutilisée
        self.assertEqual(kind_of(p), "video")

    def test_autres_extensions_inchangees(self):
        for name, kind in (("a.mp4", "video"), ("a.mkv", "video"), ("a.tsx", "text"), ("a.mts", "text"), ("a.py", "text"),
                           ("a.png", "image"), ("a.mp3", "audio"), ("a.pdf", "pdf"), ("a.zip", "binary")):
            with self.subTest(name=name):
                self.assertEqual(kind_of(self.write(name, b"G" * 10)), kind)

    def test_sous_titres_rattaches_a_une_video_mpegts(self):
        video, code = self.write("film.ts", mpegts()), self.write("app.ts", CODE)
        fr, other = self.write("film.fr.srt", "1\n"), self.write("app.fr.srt", "1\n")
        attached = media.attached_subtitles([video, code, fr, other])
        self.assertIn(fr, attached)
        self.assertNotIn(other, attached)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        lib = t / "lib"
        lib.mkdir()
        (lib / "service.ts").write_text(CODE, encoding="utf-8")
        (lib / "match.ts").write_bytes(mpegts(count=40))
        env = t / "test.env"
        env.write_text(f"BIBLIO_TOKEN={TOKEN}\nBIBLIO_PASSWORD=x\nBIBLIO_DISKS={lib}=L\n", encoding="utf-8")
        env.chmod(0o600)
        cls.proc = subprocess.Popen([sys.executable, "server.py", "-p", str(PORT), "-e", str(env)], cwd=ROOT,
                                    env=dict(os.environ, XDG_CACHE_HOME=str(t / "cache"), XDG_CONFIG_HOME=str(t / "cfg"), HOME=str(t)),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=1)
                c.request("GET", "/")
                c.getresponse().read()
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("le serveur ne démarre pas")
        cls.cookie = cls.get(f"/?token={TOKEN}")[1].getheader("Set-Cookie", "").split(";")[0]

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=5)
        cls.tmp.cleanup()

    @classmethod
    def get(cls, path, cookie=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
        c.request("GET", path, headers={**(headers or {}), **({"Cookie": cookie} if cookie else {})})
        r = c.getresponse()
        return r.status, r, r.read()

    def test_liste_range_lecteur_et_lecture(self):
        _, _, page = self.get("/browse", self.cookie)
        page = page.decode()
        self.assertIn("Vidéos", page)                                       # match.ts est rangé dans le groupe des vidéos
        status, r, _ = self.get("/watch?f=match.ts", self.cookie)
        self.assertEqual(status, 200)
        status, r, body = self.get("/raw?f=match.ts", self.cookie, {"Range": "bytes=0-187"})
        self.assertEqual((status, r.getheader("Content-Type")), (206, "video/mp2t"))
        self.assertEqual(body[0], 0x47)

    def test_typescript_reste_du_code(self):
        status, _, body = self.get("/watch?f=service.ts", self.cookie)
        self.assertNotEqual(status, 200)                                    # pas une vidéo : le lecteur la refuse
        status, _, body = self.get("/view?f=service.ts", self.cookie)
        self.assertEqual(status, 200)
        self.assertIn("interface User", body.decode())
        status, r, body = self.get("/raw?f=service.ts", self.cookie)
        self.assertTrue(r.getheader("Content-Type").startswith("text/plain"))


@unittest.skipUnless(shutil.which("node"), "node absent")
class LocalSniffTests(unittest.TestCase):
    """Fichiers de l'appareil (accueil) : même règle côté navigateur."""

    def run_js(self, script):
        src = (ROOT / "frontend/js/watch/03-fichiers-locaux.js").read_text(encoding="utf-8")
        prog = f"{src}\n;(async () => {{ {script} }})().then((v) => console.log(JSON.stringify(v)));"
        out = subprocess.run(["node", "-e", prog], capture_output=True, text=True, timeout=20, check=True).stdout
        return json.loads(out)

    def test_classement(self):
        ts = ",".join(str(b) for b in mpegts(count=8))
        result = self.run_js(f"""
          const mk = (name, bytes, type = 'video/mp2t') => ({{name, type, slice: () => ({{arrayBuffer: async () => new Uint8Array(bytes).buffer}})}});
          const video = mk('match.ts', [{ts}]);
          const code = mk('service.ts', [...Buffer.from("export const a: number = 1;\\n")]);
          const other = {{name: 'film.mp4', type: 'video/mp4'}};
          const before = LocalFiles.kindOf(code);                 // jamais examiné : pas une vidéo
          await LocalFiles.sniff([video, code, other]);
          return [before, LocalFiles.kindOf(video), LocalFiles.kindOf(code), LocalFiles.kindOf(other)];""")
        self.assertEqual(result, [None, "video", None, "video"])


if __name__ == "__main__":
    unittest.main()
