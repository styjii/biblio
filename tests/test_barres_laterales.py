"""Barres latérales : chacune s'affiche et se masque avec un bouton, et la mise en page suit."""
import unittest

from app import assets
from app.views.layout import shell_open


class BarresLateralesTests(unittest.TestCase):
    def test_boutons_de_l_en_tete(self):
        html = shell_open("files", lock=False)
        self.assertIn("id='nav-toggle'", html)
        self.assertIn("id='list-toggle'", html)

    def test_choix_applique_avant_l_affichage(self):
        for part in ("ui:nav", "nav-off", "ui:list", "list-off"):
            self.assertIn(part, assets.THEME_INIT)

    def test_la_grille_reprend_la_place(self):
        for part in ("html.nav-off .sidebar", "html.list-off .watch > .next", "html.list-off .listen > .lqueue"):
            self.assertIn(part, assets.CSS)

    def test_liste_masquee_sans_defilement_de_la_page(self):
        mode = assets.WATCH_JS.split("#listMode() {")[1].split("\n  }\n")[0]
        self.assertIn("contains('list-off')) return 'static';", mode)


if __name__ == "__main__":
    unittest.main()
