"""Lecteur vidéo : pendant la lecture, les commandes se masquent après un moment d'inactivité et reviennent au moindre mouvement ;
en pause, elles restent affichées (seul un geste explicite les masque : tape sur l'écran, double tape). Vidéo terminée : toujours affichées.
Le comportement est vérifié en conditions réelles (minuteries simulées) par tests/js/local_player_harness.js (voir test_watch_guard.py)."""
import re
import unittest

from app import assets


class CommandesEnPauseTests(unittest.TestCase):
    js = assets.WATCH_JS

    def _method(self, signature):
        return self.js.split(signature)[1].split("\n")[0]

    def test_le_delai_d_inactivite_ne_court_qu_en_lecture(self):
        schedule = self.js.split("#schedule(delay = PlayerUI.HIDE_AFTER) {")[1].split("\n  }\n")[0]
        self.assertIn("video.paused", schedule)                # en pause : aucun délai de masquage
        self.assertIn("video.ended", schedule)                 # vidéo terminée : idem (Revoir, suivante)

    def test_un_geste_peut_toujours_masquer_les_commandes(self):
        hide = self._method("#hideUI() {")
        self.assertNotIn("video.paused", hide)                 # tape sur l'écran, double tape : masquage possible aussi en pause
        self.assertIn("!video.ended", hide)

    def test_la_pause_affiche_les_commandes(self):
        self.assertIn("pause: [() => this.#renderPlay(), () => this.#pokeUnlessQuiet()],", self.js)
        self.assertIn("#pokeUnlessQuiet() { if (Date.now() < this.#quietUntil) this.#quiet(); else this.#poke(); }", self.js)
        self.assertIn("ended: [() => this.#renderPlay(), () => this.#showUI()],", self.js)

    def test_la_fin_d_un_glissement_relance_le_delai(self):
        finish = self.js.split("const finish = (e, commit) => {")[1].split("\n    };")[0]
        self.assertIn("this.#schedule();", finish)

    def test_le_masquage_ne_touche_pas_a_la_video(self):
        for name in ("#hideUI() {", "#schedule(delay = PlayerUI.HIDE_AFTER) {"):
            body = self.js.split(name)[1].split("\n  }\n")[0]
            self.assertIsNone(re.search(r"video\.(pause|play)\(|currentTime|\bplay\(\)", body))

    def test_reaffichage_au_mouvement_inchange(self):
        auto = self.js.split("#bindAutoHide() {")[1].split("\n  }\n")[0]
        self.assertIn("box.addEventListener('pointermove', (e) => { if (e.pointerType === 'mouse') this.#poke(); });", auto)
        self.assertIn("this.#ui.addEventListener('pointerdown', () => this.#poke());", auto)
        self.assertIn("this.#on(document, 'keydown', () => this.#poke());", auto)


if __name__ == "__main__":
    unittest.main()
