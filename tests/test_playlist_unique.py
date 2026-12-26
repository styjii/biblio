"""Une seule liste de lecture : « Dans ce dossier ». Le menu des paramètres du lecteur n'en contient pas, il porte les mêmes réglages que la barre de la liste."""
import re
import unittest

from app import assets
from lecteur import watch_html

JS = assets.WATCH_JS
HTML = watch_html()


class MenuSansSecondeListeTests(unittest.TestCase):
    def test_plus_de_sous_menu_liste_de_lecture(self):
        self.assertNotIn("'Liste de lecture'", JS)                     # ni ligne de menu, ni en-tête de panneau
        self.assertNotIn("openMenu('nav')", JS)
        self.assertNotIn("panel === 'nav'", JS)

    def test_precedente_suivante_hors_du_menu(self):
        """Toujours visibles sous l'image : le menu ne les répète pas."""
        root = JS.split("const ic = (name) => icons[name] ?? '';")[1].split("this.#menu.replaceChildren(")[0]
        self.assertNotIn("Vidéo précédente", root)
        self.assertNotIn("Vidéo suivante", root)
        controls = HTML.split("<div class='vp-ui'")[1].split("<div class='vp-skip'")
        self.assertNotIn("data-act='prev'", controls[0])
        self.assertIn("data-act='prev'", controls[1])
        self.assertIn("data-act='next'", controls[1])

    def test_les_reglages_de_la_liste_sont_dans_le_menu(self):
        root = JS.split("const ic = (name) => icons[name] ?? '';")[1].split("this.#menu.replaceChildren(")[0]
        for label in ("Lecture automatique", "Lecture aléatoire", "Répétition"):
            self.assertIn(f"row('{label}'", root)


class BarreDeLaListeTests(unittest.TestCase):
    def test_barre_au_dessus_de_la_liste_unique(self):
        self.assertEqual(HTML.count("class='plmodes'"), 1)
        self.assertEqual(HTML.count("class='list'"), 1)                 # une seule liste de lecture dans la page
        self.assertLess(HTML.index("class='plmodes'"), HTML.index("class='list'"))
        for kind in ("auto", "shuffle", "repeat"):
            self.assertEqual(HTML.count(f"data-pl='{kind}'"), 1)

    def test_meme_etat_pour_la_barre_le_menu_et_le_clavier(self):
        player = JS.split("class VideoPlayer {")[1]
        bar = player.split("#bindPlaylistBar() {")[1].split("\n  }\n")[0]
        self.assertIn("this.setAutoNext(!this.#autoNext)", bar)
        self.assertIn("this.setShuffle(!this.#shuffle)", bar)
        self.assertIn("this.cycleRepeat()", bar)
        self.assertIn("s: () => this.setShuffle(!this.#shuffle)", player)  # le clavier passe par les mêmes méthodes
        self.assertIn("r: () => this.cycleRepeat()", player)

    def test_chaque_changement_met_a_jour_la_barre_et_le_menu(self):
        player = JS.split("class VideoPlayer {")[1]
        auto = player.split("setAutoNext(on) {")[1].split("\n  }\n")[0]
        self.assertIn("this.#syncPlaylistUi();", auto)
        self.assertIn("this.#ui.refreshMenu();", auto)
        modes = player.split("#renderModes() {")[1].split("\n  }\n")[0]
        self.assertIn("this.#ui.renderModes(", modes)                    # rafraîchit le menu ouvert
        self.assertIn("this.#syncPlaylistUi();", modes)                  # et la barre de la liste

    def test_repere_a_suivre_dans_la_liste(self):
        sync = JS.split("#syncPlaylistUi() {")[1].split("\n  }\n")[0]
        self.assertIn("row.classList.toggle('upnext', same)", sync)
        self.assertIn("aria-pressed", sync)
        load = JS.split("async #loadInPlace(target) {")[1].split("\n  }\n")[0]
        self.assertLess(load.index("this.#order.restore(this.#shuffle)"), load.index("this.#syncPlaylistUi()"))   # repère calculé sur le nouvel ordre
        self.assertIn("<div class='rnext'>À suivre</div>", (assets.FRONTEND_DIR / "templates/components/video_row.html").read_text(encoding="utf-8"))

    def test_css_de_la_barre_et_du_repere(self):
        self.assertIn(".plbtn[aria-pressed='true']{", assets.CSS)
        self.assertIn(".row.upnext:not(.cur) .rnext{display:block}", assets.CSS)


if __name__ == "__main__":
    unittest.main()
