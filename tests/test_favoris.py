"""Favoris : clé unique d'un élément (même état sur toutes les pages), repère et entrée de menu sur chaque type de carte."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from app import assets
from app.config import HERE
from app.icons import ICONS

HARNESS = HERE / "tests" / "js" / "favorites_harness.js"


class FavoritesScriptTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js n'est pas installé")
    def test_cle_ajout_retrait_et_etat_des_cartes(self):
        result = subprocess.run(["node", str(HARNESS)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[:600])
        out = json.loads(result.stdout.strip().splitlines()[-1])
        for name, value in out.items():
            if name == "toasts":
                self.assertGreaterEqual(value, 1, "aucun message de confirmation")
            else:
                self.assertTrue(value, name)


class FavoritesMarkupTests(unittest.TestCase):
    def test_chaque_carte_a_son_repere(self):
        for name in ("browse/folder_item", "components/file_card", "components/video_card"):
            text = (HERE / "frontend" / "templates" / f"{name}.html").read_text(encoding="utf-8")
            self.assertIn("class='favmark'", text, name)

    def test_icone_etoile_pleine_et_feuille_de_style(self):
        self.assertIn("star_fill", ICONS)
        css = assets.CSS
        self.assertIn(".favmark", css)
        self.assertIn("[data-fav-on] > .favmark", css)
        self.assertIn(".fav-toast", css)

    def test_les_cartes_video_ont_une_adresse_de_favori(self):
        script = (HERE / "frontend" / "js" / "browse" / "07-nouveau-fichier.js").read_text(encoding="utf-8")
        self.assertIn(".vcard[data-kind]", script)
        menu = (HERE / "frontend" / "js" / "browse" / "01-menu-d-actions.js").read_text(encoding="utf-8")
        self.assertIn("Retirer des favoris", menu)
        self.assertIn("this.#sheet.close()", menu)


if __name__ == "__main__":
    unittest.main()
