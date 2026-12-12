"""Lecteur vidéo : pas de menu du navigateur à l'appui long (ou au clic droit), pas de contour de focus autour de l'image en plein écran."""
import re
import unittest

from app import assets
from lecteur import watch_html

WATCH_HTML = watch_html()


class AppuiLongTests(unittest.TestCase):
    js = assets.WATCH_JS

    def test_menu_contextuel_bloque_sur_le_lecteur(self):
        body = self.js.split("#bindNoContextMenu() {")[1].split("\n  }\n")[0]
        self.assertIn("this.#on(this.#box, 'contextmenu'", body)
        self.assertIn("e.preventDefault()", body)
        self.assertIn("'dragstart'", body)                   # la vidéo ne se glisse pas non plus

    def test_les_champs_de_saisie_gardent_leur_menu(self):
        body = self.js.split("#bindNoContextMenu() {")[1].split("\n  }\n")[0]
        self.assertIn("closest('input, textarea, select')", body)

    def test_branche_dans_le_constructeur(self):
        constructor = self.js.split("constructor(settings, host) {")[1].split("\n  }\n")[0]
        self.assertIn("this.#bindNoContextMenu();", constructor)

    def test_gabarit_sans_telechargement_natif(self):
        self.assertRegex(WATCH_HTML, r"<video id='player'[^>]*controlsList='nodownload'")

    def test_css_sans_menu_ni_selection_au_toucher(self):
        self.assertRegex(assets.CSS, r"\.player,\.player video\{-webkit-touch-callout:none;")
        self.assertIn("-webkit-tap-highlight-color:transparent", assets.CSS)


class ContourPleinEcranTests(unittest.TestCase):
    js = assets.WATCH_JS

    def test_aucun_contour_sur_le_conteneur_ni_la_video_en_plein_ecran(self):
        css = assets.CSS
        for selector in (".player:fullscreen", ".player:-webkit-full-screen", ".player video:focus-visible",
                         ".player:fullscreen video", ".player:focus-visible"):
            self.assertIn(selector, css.split("outline:none!important")[0].rsplit("/* appui long", 1)[1])

    def test_le_contour_est_retire_avec_important(self):
        self.assertIn("outline:none!important", assets.CSS)

    def test_les_commandes_gardent_leur_focus_clavier(self):
        self.assertIn(".vp-b:focus-visible{outline:2px solid #fff;", assets.CSS)

    def test_le_focus_de_la_video_est_retire_a_l_entree_en_plein_ecran(self):
        body = self.js.split("#blurFocus() {")[1].split("\n  }\n")[0]
        self.assertIn("active === video || active === this.#box", body)
        self.assertIn("this.#on(document, 'fullscreenchange', () => this.#blurFocus());", self.js)


if __name__ == "__main__":
    unittest.main()
