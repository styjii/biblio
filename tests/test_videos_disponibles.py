"""Lecteur vidéo : seules les vidéos réellement existantes et accessibles sont listées ou lues (existence, droits, taille, contenu), avec vérification
côté serveur (app/playable.py) ET côté lecteur (js/watch/01-disponibilite.js, 04-commandes.js)."""
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from app import assets, playable
from app.playable import EMPTY, INVALID, MISSING, UNREADABLE, video_problem
from tests.media_files import MKV_HEAD, MP4_HEAD, write_video

ROOT = Path(__file__).resolve().parent.parent
PORT = 18771
TOKEN = "test-token"
JS = assets.WATCH_JS


class ControleDuFichierTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_video_valide(self):
        for name, head in (("a.mp4", MP4_HEAD), ("b.mkv", MKV_HEAD), ("c.mov", b"\x00\x00\x00\x08wide" + b"\x01" * 20), ("d.webm", MKV_HEAD)):
            write_video(self.dir / name, head=head)
            self.assertIsNone(video_problem(self.dir / name), name)

    def test_formats_a_signature_connue(self):
        samples = {"a.avi": b"RIFF\x00\x00\x00\x00AVI LIST", "b.ogv": b"OggS\x00\x02" + b"\x01" * 20, "c.flv": b"FLV\x01\x05" + b"\x01" * 20,
                   "d.wmv": bytes.fromhex("3026b2758e66cf11") + b"\x01" * 20, "e.mpg": b"\x00\x00\x01\xba" + b"\x01" * 20}
        for name, head in samples.items():
            (self.dir / name).write_bytes(head)
            self.assertIsNone(video_problem(self.dir / name), name)

    def test_absent_vide_illisible_invalide(self):
        self.assertEqual(video_problem(self.dir / "absente.mp4"), MISSING)
        (self.dir / "vide.mp4").write_bytes(b"")
        self.assertEqual(video_problem(self.dir / "vide.mp4"), EMPTY)
        (self.dir / "texte.mp4").write_text("ceci est du texte renommé\n", encoding="utf-8")
        self.assertEqual(video_problem(self.dir / "texte.mp4"), INVALID)
        (self.dir / "zeros.mp4").write_bytes(b"\x00" * 4096)                       # téléchargement abandonné, préalloué
        self.assertEqual(video_problem(self.dir / "zeros.mp4"), INVALID)
        (self.dir / "faux.mkv").write_bytes(MP4_HEAD)                                # mauvais conteneur pour l'extension
        self.assertEqual(video_problem(self.dir / "faux.mkv"), INVALID)
        (self.dir / "dossier.mp4").mkdir()
        self.assertEqual(video_problem(self.dir / "dossier.mp4"), INVALID)

    def test_raccourci_casse_est_absent(self):
        os.symlink(self.dir / "nulle-part.mp4", self.dir / "lien.mp4")
        self.assertEqual(video_problem(self.dir / "lien.mp4"), MISSING)

    def test_droits_retires_et_erreurs_de_lecture(self):
        write_video(self.dir / "a.mp4")
        with mock.patch("app.playable.os.access", return_value=False):
            self.assertEqual(video_problem(self.dir / "a.mp4"), UNREADABLE)
        write_video(self.dir / "b.mp4")
        with mock.patch("builtins.open", side_effect=PermissionError):
            self.assertEqual(video_problem(self.dir / "b.mp4"), UNREADABLE)
        self.assertIsNone(video_problem(self.dir / "b.mp4"))                        # l'échec de lecture n'est pas mémorisé : le droit peut revenir

    def test_suppression_et_modification_vues_aussitot(self):
        path = self.dir / "a.mp4"
        write_video(path)
        self.assertIsNone(video_problem(path))
        self.assertIsNone(video_problem(path))                                      # (verdict du contenu mémorisé)
        path.unlink()
        self.assertEqual(video_problem(path), MISSING)                              # mais l'existence est revérifiée à chaque appel
        path.write_text("plus une vidéo", encoding="utf-8")
        self.assertEqual(video_problem(path), INVALID)                              # contenu changé : nouvel examen

    def test_playable_videos_garde_l_ordre_et_ecarte_les_autres_types(self):
        names = ("a.mp4", "b.mp4", "c.mp4", "notes.txt")
        for name in names:
            write_video(self.dir / name)
        (self.dir / "b.mp4").write_bytes(b"")
        self.assertEqual([f.name for f in playable.playable_videos([self.dir / n for n in names])], ["a.mp4", "c.mp4"])


class ServeurTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.lib = tmp / "lib"
        (cls.lib / "V").mkdir(parents=True)
        for name in ("01-a.mp4", "03-b.mp4", "05-c.mp4"):
            write_video(cls.lib / "V" / name)
        (cls.lib / "V" / "02-vide.mp4").write_bytes(b"")
        (cls.lib / "V" / "04-texte.mp4").write_text("texte renommé\n", encoding="utf-8")
        (cls.lib / "V" / "06-zeros.mp4").write_bytes(b"\x00" * 2048)
        os.symlink(tmp / "nulle-part.mp4", cls.lib / "V" / "07-lien.mp4")
        env = tmp / "test.env"
        env.write_text(f"BIBLIO_TOKEN={TOKEN}\n", encoding="utf-8")
        env.chmod(0o600)
        cls.proc = subprocess.Popen([sys.executable, "server.py", str(cls.lib), "-p", str(PORT), "-e", str(env)], cwd=ROOT,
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

    def get(self, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
        conn.request("GET", path, headers={"Cookie": self.cookie, **(headers or {})})
        response = conn.getresponse()
        return response.status, response.read().decode("utf-8", "replace")

    def config_of(self, page):
        return json.loads(re.search(r"window\.WCFG = (\{.*?\}); window\.WICO", page, re.S).group(1))

    def test_la_liste_ne_contient_que_des_videos_lisibles(self):
        status, page = self.get("/watch?f=V%2F03-b.mp4")
        self.assertEqual(status, 200)
        cfg = self.config_of(page)
        self.assertEqual([item["f"] for item in cfg["items"]], ["V/01-a.mp4", "V/03-b.mp4", "V/05-c.mp4"])
        self.assertEqual(cfg["index"], 1)
        self.assertEqual(page.count("class='row"), 3)                                # lignes affichées = éléments du lecteur
        self.assertIn("2 / 3", page)
        for ecartee in ("02-vide", "04-texte", "06-zeros", "07-lien"):
            self.assertNotIn(ecartee, page)

    def test_pas_de_lecteur_pour_une_video_indisponible(self):
        for name in ("02-vide.mp4", "04-texte.mp4", "06-zeros.mp4", "07-lien.mp4", "absente.mp4"):
            self.assertEqual(self.get(f"/watch?f=V%2F{name}")[0], 404, name)
            self.assertEqual(self.get(f"/raw?f=V%2F{name}", {"Range": "bytes=0-9"})[0], 404, name)
        status, page = self.get("/watch?f=V%2F02-vide.mp4")
        self.assertIn("Le fichier est vide", page)                                    # message clair
        status, _ = self.get("/watch?f=V%2F04-texte.mp4")
        self.assertIn("pas une vidéo valide", self.get("/watch?f=V%2F04-texte.mp4")[1])

    def test_lecture_et_telechargement(self):
        self.assertEqual(self.get("/raw?f=V%2F01-a.mp4", {"Range": "bytes=0-9"})[0], 206)
        self.assertEqual(self.get("/raw?f=V%2F04-texte.mp4&dl=1")[0], 200)           # le téléchargement reste possible (gestion de fichiers)

    def test_controle_de_disponibilite_du_lecteur(self):
        status, body = self.get("/playable?d=V")
        self.assertEqual(status, 200)
        videos = json.loads(body)["videos"]
        self.assertEqual(videos["V/01-a.mp4"], None)
        self.assertEqual(videos["V/02-vide.mp4"], EMPTY)
        self.assertEqual(videos["V/04-texte.mp4"], INVALID)
        self.assertNotIn("V/07-lien.mp4", videos)                                     # raccourci cassé : n'existe pas pour le dossier
        status, body = self.get("/playable?f=V%2F01-a.mp4&f=V%2F02-vide.mp4&f=V%2Fabsente.mp4&f=..%2F..%2Fetc%2Fpasswd")
        videos = json.loads(body)["videos"]
        self.assertEqual((videos["V/01-a.mp4"], videos["V/02-vide.mp4"], videos["V/absente.mp4"]), (None, EMPTY, MISSING))
        self.assertNotEqual(videos["../../etc/passwd"], None)                         # jamais « disponible » hors de la bibliothèque
        self.assertEqual(self.get("/playable?d=inexistant")[0], 503)                  # dossier inaccessible : le lecteur ne retire rien
        self.assertEqual(json.loads(self.get("/playable?d=V")[1])["videos"]["V/03-b.mp4"], None)

    def test_controle_protege_par_le_jeton(self):
        conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
        conn.request("GET", "/playable?d=V")
        response = conn.getresponse()
        response.read()
        self.assertEqual(response.status, 401)

    def test_suppression_pendant_que_la_page_est_ouverte(self):
        extra = self.lib / "V" / "09-temporaire.mp4"
        write_video(extra)
        self.assertIn("V/09-temporaire.mp4", [i["f"] for i in self.config_of(self.get("/watch?f=V%2F01-a.mp4")[1])["items"]])
        extra.unlink()
        self.assertNotIn("V/09-temporaire.mp4", [i["f"] for i in self.config_of(self.get("/watch?f=V%2F01-a.mp4")[1])["items"]])
        self.assertEqual(json.loads(self.get("/playable?f=V%2F09-temporaire.mp4")[1])["videos"]["V/09-temporaire.mp4"], MISSING)

    def test_les_resolutions_ignorent_les_fichiers_invalides(self):
        self.assertEqual(self.get("/variants?f=V%2F04-texte.mp4")[0], 404)
        self.assertEqual(self.get("/variants?f=V%2F01-a.mp4")[0], 200)


class EnvoiDeFichierTests(unittest.TestCase):
    """Un fichier illisible donne une vraie erreur AVANT toute réponse : plus de réponse 200 aussitôt interrompue, prise pour une panne de réseau."""

    def test_le_fichier_est_ouvert_avant_les_en_tetes(self):
        source = (ROOT / "app/routes/base.py").read_text(encoding="utf-8")
        send_file = source.split("    def send_file(")[1].split("    def _send_opened(")[0]
        self.assertLess(send_file.index('open(path, "rb")'), send_file.index("self._send_opened("))
        self.assertIn("except PermissionError:", send_file)
        self.assertIn("self.send_error(403", send_file)
        self.assertIn("self.send_error(404)", send_file)
        opened = source.split("    def _send_opened(")[1].split("    def parse_request(")[0]
        self.assertIn("os.fstat(f.fileno())", opened)           # taille lue sur le fichier DÉJÀ ouvert, pas par chemin
        self.assertIn("st.st_size", opened)
        self.assertNotIn('open(path, "rb")', opened)

    def test_erreurs_distinctes_selon_le_motif(self):
        raw = (ROOT / "app/routes/serve.py").read_text(encoding="utf-8")
        self.assertIn('self.send_error(403 if problem == UNREADABLE else 404, "Vidéo indisponible : " + PROBLEMS[problem])', raw)
        self.assertIn('if kind == "video" and not download:', raw)


class AutresListesTests(unittest.TestCase):
    def test_suggestions_et_categorie_et_accueil(self):
        player = (ROOT / "app/views/player.py").read_text(encoding="utf-8")
        self.assertIn("if is_playable(v):", player)
        self.assertIn("if len(found) == limit:", player)
        category = (ROOT / "app/views/category.py").read_text(encoding="utf-8")
        self.assertIn('if cat == "videos":', category)
        self.assertIn("playable = [(mount, p) for mount, p in present if is_playable(p)]", category)
        self.assertIn("total -= len(present) - len(playable)", category)                    # le bandeau ne compte que les vidéos proposées
        home = (ROOT / "app/views/home.py").read_text(encoding="utf-8")
        self.assertIn('if entry["cat"] == "video" and not is_playable(p):', home)


class LecteurTests(unittest.TestCase):
    def test_module_de_disponibilite(self):
        self.assertEqual(JS.count("const Availability = (() => {"), 1)
        self.assertIn("fetch(`/playable?${query}`", JS)
        self.assertIn("} catch { return null; } finally { clearTimeout(timer); }", JS)      # sans réponse : null, jamais « tout a disparu »
        self.assertIn("setTimeout(() => controller.abort(), 6000)", JS)

    def test_verification_avant_chaque_ouverture(self):
        goto = JS.split("  #goto(target, direction = 1, auto = false) {")[1].split("\n  }\n")[0]
        self.assertIn("this.#start(target, direction, auto);", goto)
        self.assertIn("if (local) {", goto)                                                   # les fichiers de l'appareil n'ont rien à vérifier
        available = JS.split("  async #available(target, direction, auto) {")[1].split("\n  }\n")[0]
        self.assertIn("Availability.files([item.f])", available)
        self.assertIn("if (!result || reason === null || reason === undefined) return target;", available)   # pas de réponse : on tente quand même
        self.assertIn("this.#remove(new Set([item.f]));", available)
        self.assertIn("direction > 0 ? this.#order.next : this.#order.previous", available)
        self.assertIn("this.#goto(this.#order.next, 1, auto)", JS)
        self.assertIn("this.#goto(this.#order.previous, -1)", JS)

    def test_retrait_de_la_liste_de_l_ordre_et_du_compteur(self):
        remove = JS.split("  #remove(files, keep = items[index]?.f) {")[1].split("\n  }\n")[0]
        for part in ("items.splice(i, 1)", "this.#order.remove(removed)", "row.classList.add('gone')", "$('list-pos')", "this.#syncPlaylistUi()"):
            self.assertIn(part, remove)
        self.assertIn("if (!files.has(path) || path === keep) continue;", remove)           # la vidéo de référence n'est jamais retirée
        order = JS.split("class PlayOrder {")[1]
        self.assertIn("remove(removed) {", order)
        self.assertIn("this.#order.filter((i) => !gone.has(i))", order)                    # le mélange en cours est conservé

    def test_revérification_de_la_liste(self):
        watch = JS.split("  #watchAvailability() {")[1].split("\n  }\n")[0]
        for part in ("setTimeout(() => this.#refreshAvailability(), 1500)", "'pageshow'", "'online'", "'visibilitychange'", "20000"):
            self.assertIn(part, watch)
        refresh = JS.split("  async #refreshAvailability() {")[1].split("\n  }\n")[0]
        self.assertIn("if (!found) return;", refresh)

    def test_video_ouverte_qui_disparait(self):
        gone = JS.split("  #onGone(file, reason) {")[1].split("\n  }\n")[0]
        self.assertIn("this.#resume.forget();", gone)                                       # pas de position fantôme
        self.assertIn("video.pause();", gone)
        self.assertIn("this.#ui.showError(", gone)                                          # dernière vidéo : message, pas d'enchaînement
        self.assertIn("this.#remove(new Set([file]), aim);", gone)
        self.assertIn("this.#guard.isGone = () => this.#currentGone();", JS)

    def test_plus_de_rechargements_sans_fin_sur_un_fichier_absent(self):
        guard = JS.split("class PlaybackGuard {")[1].split("\nclass ")[0]
        self.assertIn("async #probe() {", guard)
        self.assertIn("this.#probe();", guard.split("  #onError() {")[1].split("\n  }\n")[0])
        self.assertIn("if (this.#gone) return;", guard.split("  #recover(reason, now = false) {")[1])
        self.assertIn("this.#gone = false;", guard.split("  #retryNow(play = false) {")[1].split("\n  }\n")[0])      # un clic redonne sa chance au fichier
        self.assertIn("abandon() {", guard)

    def test_css_de_la_ligne_retiree(self):
        self.assertIn(".row.gone{pointer-events:none; opacity:0;", assets.CSS)


if __name__ == "__main__":
    unittest.main()
