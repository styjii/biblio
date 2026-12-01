"""Catégories de la barre latérale (Documents, Images, Vidéos, Musique, Autres) : classement, parcours de tous les dossiers d'entrée,
page « /browse?cat=… »."""
import os
import tempfile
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


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.t = Path(self.tmp.name).resolve()
        for d in ("cur/Cours/2024", "cur/.cache", "cur/.corbeille", "ext/Films"):
            (t / d).mkdir(parents=True)
        for f in ("cur/a.pdf", "cur/Cours/notes.txt", "cur/Cours/2024/r.docx", "cur/clip.mp4", "cur/clip.fr.srt", "cur/s.mp3", "cur/i.png",
                  "cur/setup.exe", "cur/.cache/cache.pdf", "cur/.corbeille/gone.pdf", "ext/cv.pdf", "ext/Films/f.mkv", "ext/z.zip"):
            (t / f).write_bytes(b"x")
        self.lib = config.Library()
        self.lib.build(str(t / "cur"), [(str(t / "ext"), "Externe"), (str(t / "absent"), "Débranché")])
        self.patch = mock.patch.object(config, "library", self.lib)
        self.patch.start()
        catalog.invalidate()

    def tearDown(self):
        self.patch.stop()
        catalog.invalidate()
        self.tmp.cleanup()

    def names(self, mount, cat):
        return sorted(p.name for p in catalog.scan(mount).files[cat])

    def test_parcours_recursif_de_chaque_dossier_d_entree(self):
        cur, ext = self.lib.mounts[0], self.lib.mounts[1]
        self.assertEqual(self.names(cur, "docs"), ["a.pdf", "notes.txt", "r.docx"])
        self.assertEqual(self.names(cur, "videos"), ["clip.mp4"])
        self.assertEqual(self.names(cur, "music"), ["s.mp3"])
        self.assertEqual(self.names(cur, "images"), ["i.png"])
        self.assertEqual(self.names(ext, "docs"), ["cv.pdf"])
        self.assertEqual(self.names(ext, "videos"), ["f.mkv"])
        self.assertEqual(self.names(ext, "other"), ["z.zip"])

    def test_dossiers_caches_et_corbeille_ignores(self):
        every = {p.name for cat in CATEGORIES for p in catalog.scan(self.lib.mounts[0]).files[cat]}
        self.assertNotIn("cache.pdf", every)
        self.assertNotIn("gone.pdf", every)

    def test_sous_titre_rattache_a_une_video_non_liste(self):
        self.assertNotIn("clip.fr.srt", self.names(self.lib.mounts[0], "other"))

    def test_chaque_fichier_dans_une_seule_categorie(self):
        scan = catalog.scan(self.lib.mounts[0])
        listed = [p for cat in CATEGORIES for p in scan.files[cat]]
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(scan.total, 7)

    def test_dossier_d_entree_imbrique_compte_une_seule_fois(self):
        (self.t / "cur" / "inner").mkdir()
        nested = config.Library()
        nested.build(str(self.t / "cur"), [(str(self.t / "cur" / "inner"), "Interne"), (str(self.t / "cur"), "Dossier courant")])
        (self.t / "cur" / "inner" / "doublon.pdf").write_bytes(b"x")
        with mock.patch.object(config, "library", nested):
            catalog.invalidate()
            seen = [(m.name, p.name) for m in nested.mounts for p in catalog.scan(m).files["docs"] if p.name == "doublon.pdf"]
        self.assertEqual(seen, [("Interne", "doublon.pdf")])

    @unittest.skipUnless(hasattr(os, "symlink"), "liens symboliques indisponibles")
    def test_raccourci_qui_reboucle_ne_bloque_pas(self):
        try:
            os.symlink(self.t / "cur", self.t / "cur" / "Cours" / "boucle")
        except OSError:
            self.skipTest("création de lien refusée")
        self.assertEqual(self.names(self.lib.mounts[0], "docs"), ["a.pdf", "notes.txt", "r.docx"])

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "les droits ne s'appliquent pas à root")
    def test_dossier_illisible_ignore_et_compte(self):
        locked = self.t / "cur" / "ferme"
        locked.mkdir()
        (locked / "secret.pdf").write_bytes(b"x")
        locked.chmod(0)
        try:
            scan = catalog.scan(self.lib.mounts[0])
        finally:
            locked.chmod(0o700)
        self.assertEqual(scan.denied, 1)
        self.assertNotIn("secret.pdf", [p.name for p in scan.files["docs"]])

    def test_cache_puis_invalidation(self):
        first = catalog.scan(self.lib.mounts[0])
        (self.t / "cur" / "nouveau.pdf").write_bytes(b"x")
        self.assertIs(catalog.scan(self.lib.mounts[0]), first)                      # changer de catégorie ne relance pas le parcours
        self.assertNotIn("nouveau.pdf", [p.name for p in first.files["docs"]])
        catalog.invalidate()                                                         # une action sur les fichiers l'invalide
        self.assertIn("nouveau.pdf", self.names(self.lib.mounts[0], "docs"))

    def test_page_de_categorie_tous_emplacements_et_disque_absent(self):
        html, total, mounts = category_content("docs")
        self.assertEqual((total, mounts), (4, 2))
        for name in ("a.pdf", "notes.txt", "r.docx", "cv.pdf"):
            self.assertIn(f"data-title='{name}'", html)
        self.assertNotIn("data-title='clip.mp4'", html)
        self.assertIn(f"&r={self.lib.mounts[1].id}", html)                           # une carte du disque externe retrouve son disque
        self.assertIn("Débranché", html)                                             # disque absent : signalé, sans bloquer la page
        self.assertIn("inaccessible", html)

    def test_page_de_categorie_exclusive(self):
        html, total, _ = category_content("videos")
        self.assertEqual(total, 2)
        self.assertNotIn("data-title='a.pdf'", html)
        self.assertNotIn("data-title='s.mp3'", html)

    def test_categorie_vide(self):
        for p in list(self.t.rglob("*.mp3")):
            p.unlink()
        html, total, mounts = category_content("music")
        self.assertEqual((total, mounts), (0, 0))
        self.assertIn("Aucun fichier audio", html)

    def test_barre_laterale_marque_la_categorie_active(self):
        html = sidebar("", "videos")
        self.assertIn("data-cat='videos' title='Retirer le filtre'", html)
        self.assertIn("aria-current='page'", html)
        self.assertIn("href='/browse?cat=docs'", html)                               # les autres restent des liens de catégorie
        self.assertEqual(html.count("aria-current='page'"), 1)


class FrontEndTests(unittest.TestCase):
    def test_le_clic_sur_une_categorie_charge_la_liste_du_serveur(self):
        """Plus de filtre local : un lien de catégorie ne doit pas être intercepté (il charge « /browse?cat=… »)."""
        self.assertNotIn("sl-cat", assets.BROWSE_JS)
        self.assertNotIn("CATEGORIES", assets.BROWSE_JS)
        self.assertIn("sl-cat", assets.SHELL_JS)                                     # seulement l'état « chargement »


if __name__ == "__main__":
    unittest.main()
