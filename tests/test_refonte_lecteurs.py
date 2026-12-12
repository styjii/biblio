"""Refonte des lecteurs audio et vidéo : disposition, commandes, listes, vidéos verticales (sans toucher aux fonctionnalités)."""
import re
import unittest

from app import assets
from lecteur import watch_html

LISTEN_HTML = (assets.FRONTEND_DIR / "templates/player/listen.html").read_text(encoding="utf-8")


class AudioDispositionTests(unittest.TestCase):
    css = assets.LISTEN_CSS

    def test_deux_colonnes_sur_grand_ecran(self):
        self.assertIn("@media(min-width:1000px) and (min-height:521px){", self.css)
        block = self.css.split("@media(min-width:1000px) and (min-height:521px){")[1].split("\n}\n")[0]
        self.assertIn('grid-template-areas:"player queue" "player about"', block)
        self.assertRegex(block, r"\.lplayer\{[^}]*position:sticky")                       # la carte reste visible pendant qu'on parcourt la playlist
        self.assertIn("max-height:calc(100dvh - var(--tb) - 32px)", block)               # et ne dépasse jamais la hauteur de l'écran

    def test_toutes_les_commandes_sont_conservees(self):
        for ident in ("b-shuffle", "b-prev", "b-back", "b-play", "b-fwd", "b-next", "b-repeat", "b-rate", "b-sleep", "l-dl", "b-mute",
                      "l-vol", "b-full", "l-seek", "l-open", "b-more", "l-fav", "l-collapse", "l-list"):
            self.assertEqual(LISTEN_HTML.count(f"id='{ident}'"), 1, ident)

    def test_transport_complet_sur_une_seule_rangee(self):
        ctrls = LISTEN_HTML.split("<div class='ctrls'>")[1].split("</div>")[0]
        order = re.findall(r"id='(b-[a-z]+)'", ctrls)
        self.assertEqual(order, ["b-shuffle", "b-prev", "b-back", "b-play", "b-fwd", "b-next", "b-repeat"])
        tools = LISTEN_HTML.split("<div class='ltools'>")[1].split("<div id='l-msg'")[0]
        self.assertNotIn("b-back", tools)                                                  # ±10 s n'est plus dans la rangée des outils

    def test_ligne_de_piste_sans_chevauchement(self):
        self.assertIn(".lrow{position:relative; display:grid; grid-template-columns:minmax(0,1fr) auto;", self.css)
        self.assertNotIn("position:absolute; top:50%; right:12px", self.css)               # le bouton « … » est dans la ligne, plus posé par-dessus
        self.assertNotIn("padding:10px 58px 10px 12px", self.css)

    def test_liste_compacte_telephone_et_paysage_bas(self):
        compact = self.css.split("@media(max-width:639px),(max-height:520px){")[1].split("\n}\n")[0]
        self.assertIn(".ltrack .td{grid-area:1 / 2;", compact)                              # durée en badge sur la pochette
        self.assertIn(".tpill{display:none!important}", compact)
        self.assertIn(".lopen .lbl{display:none}", compact)

    def test_a_propos_en_tuiles_alignees(self):
        self.assertIn(".lfacts{grid-column:1 / -1; display:grid;", self.css)
        self.assertNotIn(".lfact + .lfact{border-left", self.css)
        self.assertIn("aria-label='Ouvrir dans un nouvel onglet'", LISTEN_HTML)            # reste nommé quand son libellé est masqué
        self.assertIn("@media(min-width:800px) and (max-width:999px),(min-width:1600px){.lfacts{", self.css)

    def test_curseur_de_volume_plus_discret(self):
        self.assertIn(".vol .rng::-webkit-slider-thumb{width:14px;", self.css)


class VideoRefonteTests(unittest.TestCase):
    css = assets.CSS
    js = assets.WATCH_JS

    def test_le_script_signale_les_videos_verticales(self):
        fit = self.js.split("#fit() {")[1].split("\n  }\n")[0]
        self.assertIn("this.#box.classList.toggle('tall', !!(w && h && h > w * 1.05));", fit)

    def test_lecteur_adapte_a_une_video_verticale(self):
        self.assertIn("@media screen and (min-width:1000px){.player.tall{aspect-ratio:4/3}}", self.css)
        self.assertIn(".dock .player.tall{aspect-ratio:1/1; max-height:44vh; max-height:44dvh}", self.css)

    def test_pastilles_du_mobile_sans_coupure(self):
        self.assertIn(".dock .chips [data-meta-wrap='dur'],.dock .chips .chip:first-child{display:none}", self.css)

    def test_bureau_peu_haut_sans_fil_d_ariane(self):
        block = self.css.split("@media screen and (min-width:1000px) and (max-height:700px){")[1].split("\n}\n")[0]
        self.assertIn(".wcrumb{display:none}", block)
        self.assertIn("height:calc(100dvh - var(--tb) - 24px)", block)

    def test_lignes_de_liste_modernisees(self):
        for part in (".rnow::before{content:''", ".row.cur .rnow{display:inline-flex}", ".rthumb{width:136px;"):
            self.assertIn(part, self.css)
        self.assertIn(".watch:not([data-lv='grid']) .list{display:grid; grid-template-columns:repeat(2,minmax(0,1fr))", self.css)

    def test_gabarit_video_inchange(self):
        html = watch_html()
        for part in ("class='dock'", "class='vtitle'", "class='wtabs'", "class='next'", "data-lv='list'", "data-lv='grid'", "id='list-pos'"):
            self.assertIn(part, html)


class CssEquilibreTests(unittest.TestCase):
    def test_accolades_equilibrees(self):
        for css in (assets.CSS, assets.LISTEN_CSS):
            self.assertEqual(css.count("{"), css.count("}"))


if __name__ == "__main__":
    unittest.main()
