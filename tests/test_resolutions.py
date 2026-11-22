"""Choix de la résolution vidéo : classement en paliers, recherche des vraies versions d'un fichier, route /variants."""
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

from app.resolution import base_key, effective_height, find_variants, tier_of

ROOT = Path(__file__).resolve().parent.parent
PORT = 18771
TOKEN = "test-token"


class ClassementTests(unittest.TestCase):
    def test_paliers_proposes(self):
        for size, label in [((256, 144), "144p"), ((426, 240), "240p"), ((640, 360), "360p"), ((854, 480), "480p"), ((1280, 720), "720p (HD)"),
                            ((1920, 1080), "1080p (Full HD)"), ((2560, 1440), "1440p (2K)"), ((3840, 2160), "2160p (4K)")]:
            self.assertEqual(tier_of(*size)[1], label, size)

    def test_formats_particuliers(self):
        self.assertEqual(tier_of(1920, 800), (1080, "1080p (Full HD)"))          # film large : classé par sa largeur
        self.assertEqual(tier_of(1080, 1920), (1080, "1080p (Full HD)"))         # vidéo verticale
        self.assertEqual(tier_of(640, 480), (480, "480p"))                       # 4:3
        self.assertEqual(tier_of(1088, 1920)[0], 1080)                           # petite tolérance : hauteur multiple de 16
        self.assertEqual(effective_height(1280, 720), 720)

    def test_une_resolution_hors_palier_garde_sa_vraie_valeur(self):
        self.assertEqual(tier_of(1080, 608), (None, "608p"))                    # jamais arrondie à un palier qu'elle n'atteint pas
        self.assertEqual(tier_of(7680, 4320), (None, "4320p"))

    def test_titre_sans_mention_de_resolution(self):
        for name in ("Film (360P)", "film_720p", "Film", "FILM [1080p]", "film.4K", "Film - 2160p"):
            self.assertEqual(base_key(name), "film", name)
        self.assertEqual(base_key("movie.1080p.x264"), "movie x264")
        self.assertEqual(base_key("Park 4K"), "park")
        self.assertEqual(base_key("Space 2001"), "space 2001")                  # une année n'est pas une résolution
        self.assertEqual(base_key("Anime 720p60"), "anime 720p60")              # jeton collé à autre chose : pas une mention de résolution
        self.assertEqual(base_key("À 40 ans_ ce PDG (360P)"), "à 40 ans ce pdg")


class FauxFichier:
    def __init__(self, name):
        self.name = name
        self.stem, self.suffix = name.rsplit(".", 1)[0], "." + name.rsplit(".", 1)[1]

    def __eq__(self, other):
        return isinstance(other, FauxFichier) and self.name == other.name

    def __hash__(self):
        return hash(self.name)


class RechercheTests(unittest.TestCase):
    @staticmethod
    def probe_from(table):
        return lambda path: table.get(path.name)

    def test_versions_du_meme_titre_triees_de_la_plus_haute_a_la_plus_basse(self):
        files = {n: FauxFichier(n) for n in ("film.mp4", "film (360P).mp4", "film_720p.mp4", "autre.mp4")}
        table = {"film.mp4": {"w": 1920, "h": 1080, "duration": 100.0}, "film (360P).mp4": {"w": 640, "h": 360, "duration": 100.2},
                 "film_720p.mp4": {"w": 1280, "h": 720, "duration": 99.8}, "autre.mp4": {"w": 1920, "h": 1080, "duration": 100.0}}
        found = find_variants(files["film (360P).mp4"], list(files.values()), self.probe_from(table))
        self.assertEqual([v["label"] for v in found], ["1080p (Full HD)", "720p (HD)", "360p"])
        self.assertEqual([v["current"] for v in found], [False, False, True])
        self.assertNotIn("autre.mp4", [v["path"].name for v in found])

    def test_resolution_mesuree_et_non_lue_dans_le_nom(self):
        """Un fichier nommé « 1080p » qui fait 640×360 est présenté pour ce qu'il est."""
        a, b = FauxFichier("film.mp4"), FauxFichier("film_1080p.mp4")
        table = {"film.mp4": {"w": 1920, "h": 1080, "duration": 60.0}, "film_1080p.mp4": {"w": 640, "h": 360, "duration": 60.0}}
        self.assertEqual([v["label"] for v in find_variants(a, [a, b], self.probe_from(table))], ["1080p (Full HD)", "360p"])

    def test_pas_de_version_pas_de_choix(self):
        a, b, c = FauxFichier("film.mp4"), FauxFichier("film_720p.mp4"), FauxFichier("film 360p.mp4")
        probe = self.probe_from({"film.mp4": {"w": 1920, "h": 1080, "duration": 100.0}, "film_720p.mp4": {"w": 1280, "h": 720, "duration": 240.0},
                                 "film 360p.mp4": None})
        self.assertEqual(find_variants(a, [a, b, c], probe), [])                # autre durée (autre vidéo) ou illisible : écartées
        self.assertEqual(find_variants(a, [a], probe), [])
        self.assertEqual(find_variants(a, [a, b], lambda path: None), [])       # sans ffprobe : rien n'est affirmé
        self.assertEqual(find_variants(FauxFichier("(720p).mp4"), [FauxFichier("(720p).mp4")], probe), [])   # titre vide : aucun regroupement

    def test_meme_palier_distingue_par_le_format(self):
        a, b = FauxFichier("film.mp4"), FauxFichier("film.mkv")
        table = {"film.mp4": {"w": 1280, "h": 720, "duration": 50.0}, "film.mkv": {"w": 1280, "h": 720, "duration": 50.0}}
        self.assertEqual(sorted(v["label"] for v in find_variants(a, [a, b], self.probe_from(table))), ["720p (HD) · MKV", "720p (HD) · MP4"])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg / ffprobe ne sont pas installés")
class RouteVariantsTests(unittest.TestCase):
    """Bout en bout : vraies vidéos, mesurées par ffprobe, servies par le vrai serveur."""

    @classmethod
    def clip(cls, path, width, height, seconds=2):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={width}x{height}:rate=5:duration={seconds}",
                        "-c:v", "mpeg4", "-q:v", "10", "-an", str(path)], check=True, timeout=60)

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name)
        lib = t / "lib"
        lib.mkdir()
        cls.clip(lib / "film.mp4", 1280, 720)
        cls.clip(lib / "film (360P).mp4", 640, 360)
        cls.clip(lib / "film_240p.mp4", 426, 240)
        cls.clip(lib / "film (720p) bonus.mp4", 1280, 720)              # autre titre : n'est pas une version
        cls.clip(lib / "autre.mp4", 640, 360)
        (lib / "film.mp4.copie").write_bytes(b"pas une video")           # extension inconnue : pas une vidéo
        (lib / "notes.txt").write_text("texte\n", encoding="utf-8")
        cls.clip(lib / "long (480p).mp4", 854, 480, seconds=6)          # même titre mais autre durée que « long.mp4 »
        cls.clip(lib / "long.mp4", 1280, 720, seconds=2)
        env = t / "test.env"
        env.write_text(f"BIBLIO_TOKEN={TOKEN}\n", encoding="utf-8")
        env.chmod(0o600)
        cls.proc = subprocess.Popen([sys.executable, "server.py", str(lib), "-p", str(PORT), "-e", str(env)], cwd=ROOT,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    env=dict(os.environ, XDG_CACHE_HOME=str(t / "cache"), XDG_CONFIG_HOME=str(t / "cfg"), HOME=str(t)))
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
        cls.cookie = cls.fetch("GET", f"/?token={TOKEN}")[1].getheader("Set-Cookie", "").split(";")[0]

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=5)
        cls.tmp.cleanup()

    @classmethod
    def fetch(cls, method, path, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
        conn.request(method, path, headers={"Cookie": cookie} if cookie else {})
        r = conn.getresponse()
        return r.status, r, r.read()

    def variants(self, rel):
        status, r, body = self.fetch("GET", f"/variants?f={rel}", self.cookie)
        return status, r, json.loads(body or b"{}")

    def test_versions_reelles_triees_avec_la_courante_marquee(self):
        status, r, data = self.variants("film.mp4")
        self.assertEqual((status, r.getheader("Content-Type").split(";")[0]), (200, "application/json"))
        found = data["variants"]
        self.assertEqual([v["label"] for v in found], ["720p (HD)", "360p", "240p"])      # 1080p, 480p… ne sont pas inventés
        self.assertEqual([v["f"] for v in found], ["film.mp4", "film (360P).mp4", "film_240p.mp4"])
        self.assertEqual([v["current"] for v in found], [True, False, False])
        self.assertEqual(found[1]["q"], "film%20%28360P%29.mp4")                          # prêt pour /raw?f=
        self.assertEqual((found[1]["w"], found[1]["h"], found[1]["tier"]), (640, 360, 360))

    def test_meme_liste_depuis_n_importe_quelle_version(self):
        _, _, from_low = self.variants("film%20%28360P%29.mp4")
        self.assertEqual([v["f"] for v in from_low["variants"]], ["film.mp4", "film (360P).mp4", "film_240p.mp4"])
        self.assertEqual([v["current"] for v in from_low["variants"]], [False, True, False])

    def test_versions_servies_par_la_route_de_lecture(self):
        status, r, body = self.fetch("GET", "/raw?f=film%20%28360P%29.mp4", self.cookie)
        self.assertEqual(status, 200)
        self.assertTrue(len(body) > 1000)

    def test_aucun_choix_sans_autre_version_reelle(self):
        self.assertEqual(self.variants("autre.mp4")[2], {"variants": []})                 # aucune version
        self.assertEqual(self.variants("film%20%28720p%29%20bonus.mp4")[2], {"variants": []})   # titre différent
        self.assertEqual(self.variants("long.mp4")[2], {"variants": []})                  # même titre mais autre durée : autre vidéo

    def test_fichiers_invalides(self):
        for rel in ("notes.txt", "absent.mp4", "..%2F..%2Fetc%2Fpasswd", "film.mp4.copie"):
            self.assertEqual(self.fetch("GET", f"/variants?f={rel}", self.cookie)[0], 404, rel)
        self.assertIn(self.fetch("GET", "/variants?f=film.mp4")[0], (302, 401, 403))      # sans connexion : refusé


class IntegrationTests(unittest.TestCase):
    def test_menu_qualite_seulement_avec_plusieurs_versions(self):
        ui = (ROOT / "frontend/js/watch/03-interface-du-lecteur.js").read_text(encoding="utf-8")
        self.assertIn("if (host.variants.length > 1) {", ui)
        self.assertIn("this.#panel === 'quality'", ui)
        cmd = (ROOT / "frontend/js/watch/04-commandes.js").read_text(encoding="utf-8")
        self.assertIn("this.#variants = found.length > 1 ? found : [];", cmd)
        self.assertIn("if (local || !rel) return;", cmd)                                  # jamais pour un fichier local de l'accueil

    def test_route_declaree_et_erreur_brute(self):
        self.assertIn('path == "/variants"', (ROOT / "app/handler.py").read_text(encoding="utf-8"))
        self.assertIn('"/variants"', (ROOT / "app/routes/base.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
