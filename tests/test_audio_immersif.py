"""Lecteur audio immersif (inspiration Spotify) : couleur de la pochette, animations, barre fluide, grand lecteur du téléphone, performances."""
import re
import unittest

from app import assets

JS = assets.LISTEN_JS
CSS = assets.LISTEN_CSS
HTML = (assets.FRONTEND_DIR / "templates/player/listen.html").read_text(encoding="utf-8")


def block(source, start, end="\n  }\n"):
    return source.split(start)[1].split(end)[0]


class CouleurDeLaPochetteTests(unittest.TestCase):
    def test_palette_echantillon_leger_et_repli(self):
        self.assertIn("class Palette {", JS)
        self.assertIn("const size = 24;", JS)                                    # 24 × 24 pixels : un calcul négligeable
        self.assertIn("static fromText(text)", JS)                               # sans pochette : couleur stable tirée du titre
        self.assertIn("} catch { return null; }", JS)                            # image illisible : repli, jamais d'erreur

    def test_la_couleur_teinte_la_carte_et_le_spectre(self):
        view = JS.split("class PlayerView {")[1].split("\n}\n")[0]
        self.assertIn("setProperty('--lc', tuned.main)", view)
        self.assertIn("setProperty('--lc2', tuned.alt)", view)
        self.assertIn("this.onPalette?.(tuned)", view)
        self.assertIn("this.#view.onPalette = (color) => this.#spectrum.setColor(color);", JS)
        self.assertIn("Palette.fromImage(this.#image)", view)                    # pochette chargée : sa couleur
        self.assertIn("Palette.fromText(tracks[index].n)", view)                 # sinon : celle du titre

    def test_la_couleur_change_en_douceur(self):
        self.assertIn("transition:background-color .9s ease,border-color .9s ease;", CSS)
        self.assertIn("transition:background-color .9s ease; animation:ldrift", CSS)


class AnimationsTests(unittest.TestCase):
    def test_seules_les_proprietes_peu_couteuses_bougent(self):
        self.assertNotIn("filter:blur", CSS)                                     # pas de flou plein écran
        self.assertNotIn("backdrop-filter:blur(", CSS.split("Habillage « Spotify »")[1])
        self.assertEqual(len(re.findall(r"will-change:", CSS)), 1)               # un seul élément promu : les nappes du halo
        for keyframes in re.findall(r"@keyframes (?:ldrift|lhalo|lin|lcover|limg|lrowin|lpop|lsheet|lrise)\{([^@]*?)\}\s*(?=\n|@)", CSS):
            self.assertNotRegex(keyframes, r"\b(width|height|top|left|margin|padding)\s*:")

    def test_animations_continues_seulement_en_lecture(self):
        self.assertIn("animation:ldrift 16s ease-in-out infinite alternate paused", CSS)
        self.assertIn(".lplayer.playing .lglow i{animation-play-state:running}", CSS)
        self.assertIn("animation:lspin 7s linear infinite paused", CSS)           # le disque s'arrête en douceur : rotation suspendue, pas supprimée
        self.assertIn(".lplayer.playing .lart::before{animation:lhalo", CSS)

    def test_pochette_et_changement_de_piste(self):
        self.assertIn(".lplayer.playing .cover{transform:none;", CSS)
        self.assertIn(".lplayer.lswap .ltitle h1{animation:lin", CSS)
        view = JS.split("class PlayerView {")[1].split("\n}\n")[0]
        self.assertIn("if (!info) this.#swap();", view)                           # une seule animation par piste, pas une de plus à l'arrivée des informations
        self.assertIn("void this.#card.offsetWidth;", view)                       # relance l'animation

    def test_moins_d_animations_les_supprime(self):
        reduced = CSS.split("@media(prefers-reduced-motion:reduce){\n  .lplayer,")[1].split("\n}\n")[0]
        for selector in (".lglow i", ".lart::before", ".vinyl::before", ".lplayer.xl", ".lrow"):
            self.assertIn(selector, reduced)
        self.assertIn("animation:none!important", reduced)
        self.assertIn("matchMedia('(prefers-reduced-motion: reduce)').matches", JS.split("class Spectrum {")[1])

    def test_liste_en_cascade_limitee(self):
        self.assertIn("wrap.style.setProperty('--i', Math.min(i, 12));", JS)
        self.assertIn("animation-delay:calc(var(--i,0) * 35ms)", CSS)


class BarreFluideTests(unittest.TestCase):
    view = JS.split("class PlayerView {")[1].split("\n}\n")[0]

    def test_la_barre_avance_image_par_image_pendant_la_lecture_seulement(self):
        step = block(self.view, "#step = () => {", "\n  };\n")
        self.assertIn("if (!this.#running || document.hidden) return;", step)    # arrêt : pause ou page masquée
        self.assertIn("this.#raf = requestAnimationFrame(this.#step);", step)
        self.assertIn("if (!this.seeking && isReady())", step)                    # jamais pendant que l'utilisateur tient le curseur
        self.assertIn("this.#frames(playing && !this.loading);", self.view)
        self.assertIn("document.addEventListener('visibilitychange', () => this.#frames(this.#running));", self.view)

    def test_une_seule_ecriture_de_style_par_image_et_texte_une_fois_par_seconde(self):
        step = block(self.view, "#step = () => {", "\n  };\n")
        self.assertEqual(step.count("style.setProperty"), 1)
        self.assertIn("if (second !== this.#lastSecond)", step)
        self.assertIn("if (value !== this.#lastValue)", step)

    def test_resolution_du_curseur_assez_fine_pour_les_longs_morceaux(self):
        self.assertIn("min='0' max='10000' value='0' step='1' aria-label='Position'", HTML)
        self.assertIn("audio.currentTime = seek.value / 10000 * audio.duration;", JS)
        self.assertNotIn("/ 1000 *", JS)

    def test_curseur_fin_avec_poignee_au_survol(self):
        self.assertIn(".seek .rng::-webkit-slider-thumb,.vol .rng::-webkit-slider-thumb{width:0;", CSS)
        self.assertIn(".seek .rng:hover::-webkit-slider-thumb", CSS)
        self.assertIn("@media(pointer:coarse){\n  .seek .rng,.vol .rng{height:30px}", CSS)


class SpectreLegerTests(unittest.TestCase):
    spectrum = JS.split("class Spectrum {")[1].split("\n}\n")[0]

    def test_30_images_par_seconde_et_arret_hors_de_vue(self):
        self.assertIn("static FRAME_MS = 33;", self.spectrum)
        for part in ("IntersectionObserver", "document.hidden", "document.addEventListener('visibilitychange'", "!this.#canvas.clientWidth"):
            self.assertIn(part, self.spectrum)

    def test_un_seul_trace_par_image_et_degrade_cree_une_fois(self):
        draw = block(self.spectrum, "  #draw(now) {", "\n  }\n")
        self.assertEqual(draw.count("ctx.fill()"), 1)
        self.assertEqual(draw.count("createLinearGradient"), 1)
        self.assertIn("if (!this.#gradient) {", draw)
        self.assertIn("ctx.roundRect", draw)                                     # capsules, avec repli pour les anciens navigateurs
        self.assertIn("else ctx.rect(", draw)

    def test_pas_d_analyse_audio(self):
        self.assertNotIn("AudioContext", JS)                                      # la chaîne audio reste intacte
        self.assertNotIn("createMediaElementSource", JS)


class GrandLecteurTests(unittest.TestCase):
    def test_bouton_accessible(self):
        self.assertEqual(HTML.count("id='b-expand'"), 1)
        self.assertRegex(HTML, r"id='b-expand'[^>]*aria-expanded='false'[^>]*aria-controls='l-player'")
        self.assertIn("aria-label='Agrandir le lecteur'", HTML)

    def test_ouverture_fermeture(self):
        sheet = block(JS, "#bindSheet() {")
        self.assertIn("matchMedia('(max-width:639px)')", sheet)                   # téléphone en portrait seulement
        self.assertIn("if (e.key === 'Escape') set(false);", sheet)
        self.assertIn("$('l-cover').addEventListener('click'", sheet)
        self.assertIn("phone.addEventListener('change'", sheet)                   # écran élargi ou pivoté : fermeture
        self.assertIn("button.setAttribute('aria-expanded', String(open));", sheet)
        self.assertIn("document.documentElement.classList.toggle('lxl', open);", sheet)
        self.assertIn("style.setProperty('--ph'", sheet)                          # la place de la carte est gardée

    def test_css_du_grand_lecteur(self):
        xl = CSS.split(".lplayer.xl{")[1].split("}")[0]
        for part in ("position:fixed", "inset:0", "z-index:58", "env(safe-area-inset-bottom)", "overscroll-behavior:contain"):
            self.assertIn(part, xl)
        self.assertIn("html.lxl{overflow:hidden}", CSS)
        self.assertIn(".lplayer .lexpand{display:none}", CSS)                    # absent sur tablette et ordinateur (plein écran natif)
        self.assertIn(".lplayer>.lglow{grid-column:auto; grid-row:auto}", CSS)   # le halo couvre toute la carte compacte

    def test_toutes_les_commandes_demeurent(self):
        for ident in ("b-shuffle", "b-prev", "b-back", "b-play", "b-fwd", "b-next", "b-repeat", "b-rate", "b-sleep", "l-dl", "b-mute", "l-vol", "b-full",
                      "l-seek", "l-open", "b-more", "l-fav", "l-collapse", "l-list", "l-viz", "l-cur", "l-dur"):
            self.assertEqual(HTML.count(f"id='{ident}'"), 1, ident)


class EquilibreTests(unittest.TestCase):
    def test_accolades(self):
        self.assertEqual(CSS.count("{"), CSS.count("}"))


if __name__ == "__main__":
    unittest.main()
