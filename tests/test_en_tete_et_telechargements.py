"""En-tête fixe avec bouton « Retour » (coque de l'application) et une seule commande de téléchargement par contenu."""
import http.client
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests.media_files import write_video
from app import assets

ROOT = Path(__file__).resolve().parent.parent
PORT = 18766
TOKEN = "test-token"


class EnTeteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        lib = tmp / "lib"
        (lib / "sub" / "deep").mkdir(parents=True)
        (lib / "sub" / "deep" / "notes.txt").write_text("x\n", encoding="utf-8")
        for name in ("clip-a.mp4", "clip-b.mp4"):
            write_video(lib / "sub" / name)
        for name in ("a.mp3", "b.mp3"):
            (lib / "sub" / name).write_bytes(b"\0" * 64)
        env = tmp / "test.env"
        env.write_text(f"BIBLIO_TOKEN={TOKEN}\n", encoding="utf-8")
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
        conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
        conn.request("GET", f"/?token={TOKEN}")
        response = conn.getresponse()
        response.read()
        cls.cookie = response.getheader("Set-Cookie", "").split(";")[0]

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=5)
        cls.tmp.cleanup()

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
        conn.request("GET", path, headers={"Cookie": self.cookie})
        response = conn.getresponse()
        return response.status, response.read().decode("utf-8", "replace")

    @staticmethod
    def header(page):
        return page.split("<header class='apphead'>")[1].split("</header>")[0]

    # ----- bouton Retour dans l'en-tête -----

    def test_dossier_retour_vers_le_dossier_parent(self):
        status, page = self.get("/browse?folder=sub%2Fdeep")
        self.assertEqual(status, 200)
        head = self.header(page)
        self.assertIn("class='ibtn backbtn' href='/browse?folder=sub' data-back", head)
        self.assertLess(head.index("backbtn"), head.index("class='search'"))       # Retour avant la recherche

    def test_premier_niveau_retour_vers_la_racine_et_racine_vers_l_accueil(self):
        self.assertIn("backbtn' href='/browse' data-back", self.header(self.get("/browse?folder=sub")[1]))
        self.assertIn("backbtn' href='/' data-back", self.header(self.get("/browse")[1]))

    def test_plus_de_lien_dossier_precedent_dans_la_liste(self):
        page = self.get("/browse?folder=sub")[1]
        self.assertNotIn("Dossier précédent", page)
        self.assertNotIn("back-link", page)
        self.assertEqual(page.count("class='ibtn backbtn'"), 1)                               # un seul bouton Retour sur la page

    def test_accueil_sans_retour(self):
        self.assertNotIn("data-back", self.header(self.get("/")[1]))

    def test_pages_de_lecture_ont_le_retour_vers_leur_dossier(self):
        for path in ("/watch?f=sub%2Fclip-b.mp4", "/listen?f=sub%2Fa.mp3"):
            with self.subTest(path=path):
                self.assertIn("backbtn' href='/browse?folder=sub' data-back", self.header(self.get(path)[1]))

    def test_plus_de_bascule_grille_liste_en_double(self):
        page = self.get("/browse?folder=sub")[1]
        self.assertNotIn("id='seg'", page)
        self.assertIn("id='view'", page)                                            # le sélecteur « Affichage » garde tous les modes

    def test_en_tete_colle_en_haut_et_contenu_independant(self):
        rule = re.search(r"\.apphead\{[^}]*\}", assets.CSS).group(0)
        for declaration in ("position:sticky", "top:0", "z-index:30"):
            self.assertIn(declaration, rule)
        self.assertNotIn("overflow", re.search(r"\.app-main\{[^}]*\}", assets.CSS).group(0))      # un conteneur « overflow » casserait l'en-tête collé

    # ----- un seul téléchargement par contenu -----

    def test_video_un_seul_bouton_de_telechargement(self):
        page = self.get("/watch?f=sub%2Fclip-b.mp4")[1]
        self.assertEqual(len(re.findall(r"<a class='vbtn' href='/raw\?dl=1&f=[^']*' download", page)), 1)
        self.assertEqual(page.count("data-act='download'"), 0)

    def test_video_menus_sans_second_telechargement(self):
        js = assets.WATCH_JS
        more = js.split("[data-vmore]")[1].split("return;")[0]
        self.assertNotIn("download", more)                                          # « Plus d'actions » : copier le lien, ouvrir le dossier
        self.assertIn("if (local) row('Télécharger la vidéo'", js)                  # paramètres : seulement pour un fichier local (accueil)
        self.assertIn("row.classList.contains('cur') ? []", js)                     # la ligne de la vidéo en cours n'a pas son propre « Télécharger »

    def test_audio_un_seul_telechargement_par_piste(self):
        page = self.get("/listen?f=sub%2Fa.mp3")[1]
        self.assertEqual(page.count("id='l-dl'"), 1)
        self.assertIn("if (index !== this.#index) entries.splice(1, 0, {icon: 'download'", assets.LISTEN_JS)


if __name__ == "__main__":
    unittest.main()
