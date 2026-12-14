"""Catégories de la barre latérale (Documents, Images, Vidéos, Musique, Autres) : classement, parcours de tous les dossiers d'entrée,
page « /browse?cat=… »."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from app import assets, catalog, config
from app.filesystem import CATEGORIES, category_of
from app.views.category import category_content, is_category
from app.views.layout import SIDEBAR_CATS, sidebar

EXPECTED = {
    "docs": ["a.pdf", "a.txt", "a.TXT", "a.doc", "a.docx", "a.xls", "a.xlsx", "a.ppt", "a.pptx", "a.odt", "a.ods", "a.odp", "a.csv",
             "a.rtf", "a.md", "a.html"],
    "images": ["a.png", "a.jpg", "a.jpeg", "a.gif", "a.webp", "a.bmp", "a.svg"],
    "videos": ["a.mp4", "a.mkv", "a.avi", "a.mov", "a.webm", "a.m4v", "a.mpeg", "a.mpg", "a.wmv", "a.flv", "a.3gp", "a.MP4"],
    "music": ["a.mp3", "a.wav", "a.flac", "a.aac", "a.ogg", "a.m4a", "a.wma", "a.opus", "a.MP3"],
    "other": ["a.zip", "a.7z", "a.rar", "a.exe", "a.iso", "a.ini", "a.cfg", "a.json", "a.py", "a.xyz", "a.log", "noext"],
}


class ClassementTests(unittest.TestCase):
    def test_chaque_extension_va_dans_la_bonne_categorie(self):
        for cat, names in EXPECTED.items():
            for name in names:
                with self.subTest(name=name):
                    self.assertEqual(category_of(Path(name)), cat)

    def test_les_cinq_categories_de_la_barre_sont_celles_du_classement(self):
        self.assertEqual([key for key, *_ in SIDEBAR_CATS], list(CATEGORIES))
        self.assertTrue(all(is_category(key) for key in CATEGORIES))
        self.assertFalse(is_category("zzz"))

    def test_un_fichier_a_exactement_une_categorie(self):
        for names in EXPECTED.values():
            for name in names:
                self.assertIn(category_of(Path(name)), CATEGORIES)

    def test_un_ts_est_une_video_seulement_si_le_contenu_est_mpegts(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, video = Path(tmp) / "code.ts", Path(tmp) / "film.ts"
            code.write_text("export const a: number = 1;\n")
            video.write_bytes((b"\x47" + b"\x00" * 187) * 6)
            self.assertEqual(category_of(code), "other")
            self.assertEqual(category_of(video), "videos")


class IndexTests(unittest.TestCase):
    """Index JSON des fichiers : périmètre strict, pas de doublon, lecture sans parcours, mise à jour à la demande."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.t = Path(self.tmp.name).resolve()
        for d in ("cur/Cours/2024", "cur/.cache", "cur/.corbeille", "ext/Films", "outside"):
            (t / d).mkdir(parents=True)
        for f in ("cur/a.pdf", "cur/Cours/notes.txt", "cur/Cours/2024/r.docx", "cur/clip.mp4", "cur/clip.fr.srt", "cur/s.mp3", "cur/i.png",
                  "cur/setup.exe", "cur/.cache/cache.pdf", "cur/.corbeille/gone.pdf", "ext/cv.pdf", "ext/Films/f.mkv", "ext/z.zip",
                  "outside/secret.pdf"):
            (t / f).write_bytes(b"x")
        self.lib = config.Library()
        self.lib.build(str(t / "cur"), [(str(t / "ext"), "Externe"), (str(t / "absent"), "Débranché")])
        self.json = t / "cfg" / "index.json"
        self.patches = [mock.patch.object(config, "library", self.lib), mock.patch.object(config, "INDEX_PATH", self.json)]
        for p in self.patches:
            p.start()
        self.idx = catalog.FileIndex()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def build(self):
        return self.idx._rebuild()

    def names(self, mount, cat):
        return sorted(p.name for p in self.idx.scan(mount).files[cat])

    def entries(self):
        return json.loads(self.json.read_text(encoding="utf-8"))["files"]

    def test_json_cree_avec_chemins_absolus_et_informations_utiles(self):
        self.build()
        data = json.loads(self.json.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], 1)
        entry = next(e for e in data["files"] if e["name"] == "r.docx")
        self.assertEqual(entry, {"path": str(self.t / "cur/Cours/2024/r.docx"), "name": "r.docx", "ext": "docx", "category": "docs",
                                 "root": self.lib.mounts[0].id})
        paths = [e["path"] for e in data["files"]]
        self.assertEqual(len(paths), len(set(paths)))                               # aucun doublon
        self.assertTrue(all(os.path.isabs(p) for p in paths))

    def test_perimetre_strict_dossiers_configures_seulement(self):
        self.build()
        paths = [e["path"] for e in self.entries()]
        self.assertTrue(all(p.startswith((str(self.t / "cur"), str(self.t / "ext"))) for p in paths))
        self.assertNotIn(str(self.t / "outside/secret.pdf"), paths)
        self.assertFalse([p for p in paths if "/." in p])                           # dossiers cachés et corbeille ignorés
        self.assertNotIn("clip.fr.srt", [e["name"] for e in self.entries()])        # sous-titre rattaché à une vidéo

    @unittest.skipUnless(hasattr(os, "symlink"), "liens symboliques indisponibles")
    def test_un_raccourci_vers_l_exterieur_n_est_pas_suivi(self):
        try:
            os.symlink(self.t / "outside", self.t / "cur" / "sortie")
            os.symlink(self.t / "cur", self.t / "cur" / "Cours" / "boucle")
        except OSError:
            self.skipTest("création de lien refusée")
        self.build()
        names = [e["name"] for e in self.entries()]
        self.assertNotIn("secret.pdf", names)
        self.assertEqual(names.count("notes.txt"), 1)                               # et un lien qui reboucle ne duplique rien

    def test_chemin_invalide_ignore(self):
        self.build()
        roots = json.loads(self.json.read_text(encoding="utf-8"))["roots"]
        self.assertFalse(roots[self.lib.mounts[2].id]["available"])
        self.assertFalse(self.idx.scan(self.lib.mounts[2]).indexed)

    def test_dossier_d_entree_imbrique_compte_une_seule_fois(self):
        (self.t / "cur" / "inner").mkdir()
        (self.t / "cur" / "inner" / "doublon.pdf").write_bytes(b"x")
        nested = config.Library()
        nested.build(str(self.t / "cur"), [(str(self.t / "cur" / "inner"), "Interne"), (str(self.t / "cur"), "Dossier courant")])
        with mock.patch.object(config, "library", nested):
            self.build()
        found = [e for e in self.entries() if e["name"] == "doublon.pdf"]
        self.assertEqual([e["root"] for e in found], [nested.mounts[0].id])

    def test_le_parcours_s_arrete_a_trois_niveaux_de_sous_dossiers(self):
        deep = self.t / "cur" / "n1" / "n2" / "n3" / "n4"
        deep.mkdir(parents=True)
        for folder, name in ((self.t / "cur" / "n1", "v1.mp4"), (self.t / "cur" / "n1" / "n2", "v2.mp4"),
                             (self.t / "cur" / "n1" / "n2" / "n3", "v3.mp4"), (deep, "v4.mp4")):
            (folder / name).write_bytes(b"x")
        self.build()
        videos = self.names(self.lib.mounts[0], "videos")
        self.assertIn("v3.mp4", videos)                  # 3e niveau : indexé
        self.assertNotIn("v4.mp4", videos)               # 4e niveau : ignoré
        self.assertEqual(config.INDEX_DEPTH, 3)

    def test_la_profondeur_se_regle_dans_le_env(self):
        deep = self.t / "cur" / "n1" / "n2"
        deep.mkdir(parents=True)
        (self.t / "cur" / "n1" / "v1.mp4").write_bytes(b"x")
        (deep / "v2.mp4").write_bytes(b"x")
        for depth, expected in ((0, {"clip.mp4"}), (1, {"clip.mp4", "v1.mp4"}), (2, {"clip.mp4", "v1.mp4", "v2.mp4"})):
            with mock.patch.object(config, "INDEX_DEPTH", depth):
                self.build()
            self.assertEqual(set(self.names(self.lib.mounts[0], "videos")), expected, depth)

    def test_changer_la_profondeur_reinitialise_l_index_au_demarrage(self):
        self.build()
        self.assertEqual(json.loads(self.json.read_text(encoding="utf-8"))["depth"], config.INDEX_DEPTH)
        same = catalog.FileIndex()
        self.assertTrue(same._load())                     # même profondeur : l'index est repris tel quel
        with mock.patch.object(config, "INDEX_DEPTH", config.INDEX_DEPTH + 1):
            self.assertFalse(catalog.FileIndex()._load())   # profondeur modifiée : périmé, recréé par un parcours
        data = json.loads(self.json.read_text(encoding="utf-8"))
        del data["depth"]                                 # index d'une version sans réglage : recréé une fois
        self.json.write_text(json.dumps(data), encoding="utf-8")
        self.assertFalse(catalog.FileIndex()._load())

    def test_reset_index_supprime_le_fichier(self):
        from app.cli import Application
        self.build()
        self.assertTrue(self.json.exists())
        Application.reset_index()
        self.assertFalse(self.json.exists())
        Application.reset_index()                         # déjà absent : sans erreur

    def test_categories_lues_dans_l_index(self):
        self.build()
        cur, ext = self.lib.mounts[0], self.lib.mounts[1]
        self.assertEqual(self.names(cur, "docs"), ["a.pdf", "notes.txt", "r.docx"])
        self.assertEqual(self.names(cur, "videos"), ["clip.mp4"])
        self.assertEqual(self.names(cur, "music"), ["s.mp3"])
        self.assertEqual(self.names(cur, "images"), ["i.png"])
        self.assertEqual(self.names(cur, "other"), ["setup.exe"])
        self.assertEqual(self.names(ext, "docs"), ["cv.pdf"])
        self.assertEqual(self.names(ext, "other"), ["z.zip"])

    def test_demarrage_sans_json_lance_le_premier_parcours(self):
        with mock.patch.object(self.idx, "refresh") as refresh:
            self.idx.start()
        refresh.assert_called_once()

    def test_demarrage_avec_json_charge_sans_parcourir(self):
        self.build()
        fresh = catalog.FileIndex()
        (self.t / "cur" / "apres.pdf").write_bytes(b"x")                           # ajouté après l'indexation
        with mock.patch.object(fresh, "refresh") as refresh, mock.patch.object(catalog.os, "scandir") as scandir:
            fresh.start()
            self.assertEqual(sorted(p.name for p in fresh.scan(self.lib.mounts[0]).files["docs"]), ["a.pdf", "notes.txt", "r.docx"])
        refresh.assert_not_called()
        scandir.assert_not_called()                                                 # aucun accès au disque pour afficher les catégories

    def test_json_abime_ou_d_une_autre_version_est_recree(self):
        for text in ("{pas du json", json.dumps({"version": 99, "updated": 1, "roots": {}, "files": []}), "[]"):
            with self.subTest(text=text[:12]):
                self.json.parent.mkdir(parents=True, exist_ok=True)
                self.json.write_text(text, encoding="utf-8")
                with mock.patch.object(catalog.FileIndex, "refresh") as refresh:
                    catalog.FileIndex().start()
                refresh.assert_called_once()

    def test_entrees_etrangeres_du_json_sont_ignorees(self):
        self.build()
        data = json.loads(self.json.read_text(encoding="utf-8"))
        data["files"].append({"path": "/etc/passwd", "name": "passwd", "ext": "", "category": "other", "root": self.lib.mounts[0].id})
        data["roots"]["zzzzzzzz"] = {"name": "Ancien", "path": "/ailleurs", "scanned": 0, "available": True, "denied": 0, "truncated": False}
        self.json.write_text(json.dumps(data), encoding="utf-8")
        fresh = catalog.FileIndex()
        self.assertTrue(fresh._load())
        self.assertNotIn("passwd", [p.name for p in fresh.scan(self.lib.mounts[0]).files["other"]])

    def test_mise_a_jour_detecte_nouveaux_supprimes_et_deplaces(self):
        self.build()
        (self.t / "cur" / "a.pdf").unlink()                                         # supprimé
        (self.t / "ext" / "cv.pdf").rename(self.t / "cur" / "Cours" / "cv.pdf")     # déplacé
        (self.t / "cur" / "nouveau.docx").write_bytes(b"x")                         # nouveau
        result = self.build()
        self.assertEqual((result["added"], result["removed"], result["moved"], result["first"]), (1, 1, 1, False))
        self.assertEqual(self.names(self.lib.mounts[0], "docs"), ["cv.pdf", "notes.txt", "nouveau.docx", "r.docx"])
        paths = [e["path"] for e in self.entries()]
        self.assertEqual(len(paths), len(set(paths)))                               # toujours sans doublon

    def test_premiere_indexation_signalee_et_un_seul_parcours_a_la_fois(self):
        self.assertTrue(self.idx.refresh())
        self.assertFalse(self.idx.refresh() and self.idx.status().get("running"))
        for _ in range(100):
            if not self.idx.status()["running"]:
                break
            time.sleep(0.05)
        state = self.idx.status()
        self.assertTrue(state["ok"] and state["first"])
        self.assertEqual(state["total"], len(self.entries()))

    def test_page_de_categorie_depuis_l_index_sans_parcours(self):
        self.build()
        with mock.patch("app.views.category.index", self.idx), mock.patch.object(catalog.os, "scandir") as scandir:
            html, total, mounts = category_content("docs")
        scandir.assert_not_called()
        self.assertEqual((total, mounts), (4, 2))
        for name in ("a.pdf", "notes.txt", "r.docx", "cv.pdf"):
            self.assertIn(f"data-title='{name}'", html)
        self.assertNotIn("data-title='clip.mp4'", html)
        self.assertIn(f"&r={self.lib.mounts[1].id}", html)                           # une carte du disque externe retrouve son disque
        self.assertIn("inaccessible", html)                                          # disque absent : signalé, sans bloquer la page

    def test_fichier_supprime_depuis_l_index_n_est_plus_affiche(self):
        self.build()
        (self.t / "cur" / "a.pdf").unlink()
        with mock.patch("app.views.category.index", self.idx):
            html, total, _ = category_content("docs")
        self.assertNotIn("data-title='a.pdf'", html)
        self.assertIn("a disparu", html)

    def test_categorie_vide_et_exclusivite(self):
        (self.t / "cur" / "s.mp3").unlink()
        self.build()
        with mock.patch("app.views.category.index", self.idx):
            html, total, mounts = category_content("music")
            video_html, _, _ = category_content("videos")
        self.assertEqual((total, mounts), (0, 0))
        self.assertIn("Aucun fichier audio", html)
        self.assertNotIn("data-title='a.pdf'", video_html)

    def test_barre_laterale_marque_la_categorie_active_et_propose_la_mise_a_jour(self):
        html = sidebar("", "videos")
        self.assertIn("data-cat='videos' title='Retirer le filtre'", html)
        self.assertEqual(html.count("aria-current='page'"), 1)
        self.assertIn("href='/browse?cat=docs'", html)
        self.assertIn("id='idx-btn'", html)
        self.assertIn("Mettre à jour les fichiers", html)


class FrontEndTests(unittest.TestCase):
    def test_le_clic_sur_une_categorie_charge_la_liste_du_serveur(self):
        """Plus de filtre local : un lien de catégorie ne doit pas être intercepté (il charge « /browse?cat=… »)."""
        self.assertNotIn("sl-cat", assets.BROWSE_JS)
        self.assertNotIn("CATEGORIES", assets.BROWSE_JS)
        self.assertIn("sl-cat", assets.SHELL_JS)                                     # seulement l'état « chargement »

    def test_bouton_de_mise_a_jour_lance_le_parcours_et_suit_la_progression(self):
        for part in ("/index/refresh", "/index/status", "X-Requested-With", "Analyse en cours", "Index des fichiers actualisé"):
            self.assertIn(part, assets.SHELL_JS)


if __name__ == "__main__":
    unittest.main()
