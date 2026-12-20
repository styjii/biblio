"""Lecteur audio sur PC : le volume (tout en bas de la carte) ne doit pas être coupé quand l'écran est peu haut.

Sur un portable ou une fenêtre réduite, la carte du lecteur est limitée à la hauteur de l'écran et défile en interne (barre masquée) : le volume sortait
de la zone visible sans aucun indice. Le correctif resserre la carte d'après la hauteur disponible, uniquement pour les appareils à souris : le téléphone,
la tablette tactile et le plein écran gardent leur mise en page.
"""
import re
import unittest

from app import assets


class VolumeAudioSurPcTests(unittest.TestCase):
    css = assets.LISTEN_CSS
    PC = "(hover:hover) and (pointer:fine)"

    def bloc(self):
        debut = self.css.index("/* PC peu haut")
        return self.css[debut:self.css.index("/* téléphone en portrait", debut)]

    def test_toutes_les_regles_sont_reservees_aux_appareils_a_souris(self):
        requetes = re.findall(r"@media\([^{]*\)\{", self.bloc())
        self.assertGreaterEqual(len(requetes), 5)
        for requete in requetes:
            self.assertIn(self.PC, requete)                                # jamais de règle pour le tactile : mobile et tablette inchangés
            self.assertIn("(min-width:1000px) and (min-height:521px)", requete)   # même domaine que la disposition en deux colonnes

    def test_la_pochette_retrecit_en_continu_avec_la_hauteur(self):
        self.assertIn(".lart{--cv:max(64px,min(26dvh,66cqw,calc(100dvh - 540px)))}", self.bloc())

    def test_titre_et_artiste_ne_repoussent_pas_le_volume(self):
        bloc = self.bloc()
        self.assertIn("-webkit-line-clamp:3", bloc)                        # grand écran : trois lignes au plus
        self.assertIn("(max-height:860px)", bloc)                          # écran bas : deux lignes
        self.assertIn("white-space:nowrap", bloc)                          # artiste sur une ligne
        for regle in re.findall(r"[^{}]*\.ltitle h1\{[^}]*line-clamp[^}]*\}", bloc):
            self.assertIn(".lplayer:not(:fullscreen)", regle)              # le plein écran garde son titre complet

    def test_le_spectre_masque_ne_reserve_plus_de_place(self):
        self.assertIn('.lhead{grid-template-areas:"art" "info"}', self.bloc())

    def test_le_volume_reste_dans_la_carte_et_apres_les_commandes(self):
        """Le gabarit n'est pas modifié : le volume reste sur la rangée du bas, avec le muet et le plein écran."""
        html = (assets.FRONTEND_DIR / "templates/player/listen.html").read_text(encoding="utf-8")
        outils = html.split("<div class='ltools'>")[1].split("<div id='l-msg'")[0]
        for ident in ("b-mute", "l-vol", "b-full"):
            self.assertEqual(outils.count(f"id='{ident}'"), 1, ident)
        self.assertLess(outils.index("id='b-mute'"), outils.index("id='l-vol'"))
        self.assertLess(outils.index("id='l-vol'"), outils.index("id='b-full'"))


if __name__ == "__main__":
    unittest.main()
