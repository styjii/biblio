"""Lecteur vidéo : une seule commande par fonction, une seule barre, des écouteurs retirés à la destruction (refonte du lecteur)."""
import re
import unittest

from app import assets
from lecteur import watch_html


def box():
    """Zone du lecteur (de la balise vidéo au cadenas), sans le reste de la page."""
    html = watch_html()
    return html.split("<div class='player' id='vbox'")[1].split("<section class='info'>")[0]


class UneSeuleCommandeTests(unittest.TestCase):
    def test_chaque_action_n_a_qu_un_bouton_dans_la_barre(self):
        bar = box().split("<div class='vp-bar'>")[1].split("<div class='vp-menu'")[0]
        for act in ("prev", "back", "fwd", "next", "mute", "cc", "settings", "theater", "pip", "fs"):
            self.assertEqual(bar.count(f"data-act='{act}'"), 1, act)
        self.assertEqual(bar.count("data-act='play'"), 1)                       # le seul bouton lecture / pause de la barre
        self.assertEqual(bar.count("id='vp-seek'"), 1)                          # une seule barre de position

    def test_aucune_commande_hors_de_la_barre_sauf_retour_et_bouton_central(self):
        zone = box()
        outside = zone.split("<div class='vp-bar'>")[0] + zone.split("<div class='vp-menu'")[1]
        acts = re.findall(r"data-act='(\w+)'", outside)
        self.assertEqual(sorted(acts), ["exit", "play"])                       # retour (barre supérieure) et bouton central éphémère
        big = re.search(r"<button[^>]*vp-big[^>]*>", zone).group(0)
        self.assertIn("aria-hidden='true'", big)                               # le bouton central n'est pas une seconde commande pour les lecteurs d'écran
        self.assertIn("tabindex='-1'", big)

    def test_une_seule_barre_de_volume_un_seul_plein_ecran_un_seul_menu(self):
        zone = box()
        for ident in ("vp-vol", "vp-mute", "vp-fs", "vp-set", "vp-menu", "vp-seek", "vp-lock", "vp-cur", "vp-dur"):
            self.assertEqual(zone.count(f"id='{ident}'"), 1, ident)
        self.assertEqual(zone.count("data-act='settings'"), 1)
        self.assertEqual(zone.count("data-act='fs'"), 1)

    def test_anciens_doublons_supprimes_partout(self):
        for gone in ("vp-mid", "vp-edge", "vp-fs2", "vp-tr", "vp-time", "vp-nx", "vp-skb"):
            word = re.compile(rf"(?<![\w-]){gone}(?![\w-])")                      # « vp-tr » ne doit pas être trouvé dans « --vp-track »
            for where, text in (("gabarit", box()), ("CSS", assets.CSS), ("JS", assets.WATCH_JS)):
                self.assertIsNone(word.search(text), f"{gone} dans {where}")

    def test_le_temps_est_sur_la_ligne_de_la_barre_de_position(self):
        pos = box().split("<div class='vp-pos'>")[1].split("<div class='vp-row'")[0]
        self.assertLess(pos.index("id='vp-cur'"), pos.index("id='vp-seek'"))
        self.assertLess(pos.index("id='vp-seek'"), pos.index("id='vp-dur'"))

    def test_barre_superieure_retour_titre_resolution(self):
        top = box().split("<div class='vp-top'>")[1].split("</div>")[0]
        self.assertLess(top.index("data-act='exit'"), top.index("class='vp-title'"))
        self.assertLess(top.index("class='vp-title'"), top.index("id='vp-q'"))
        self.assertIn("text-overflow:ellipsis", re.search(r"\.vp-title\{[^}]*\}", assets.CSS).group(0))      # titre tronqué proprement

    def test_le_script_ne_pose_les_titres_que_dans_le_titre_de_la_barre(self):
        # écrire dans « .vp-top » effacerait le bouton de retour
        self.assertNotIn(".vp-top').textContent", assets.WATCH_JS)
        self.assertIn(".vp-title').textContent", assets.WATCH_JS)

    def test_menu_sans_resolution_inventee(self):
        js = assets.WATCH_JS
        self.assertIn("if (host.variants.length > 1) {", js)                    # « Qualité » seulement s'il existe d'autres fichiers du même contenu
        self.assertNotRegex(js, r"['\"](1080p|720p|480p|360p|240p)['\"]")      # aucune liste de résolutions écrite en dur
        self.assertIn("if (local || !rel) return;", js)                         # jamais de qualité pour un fichier local


class EcouteursTests(unittest.TestCase):
    js = assets.WATCH_JS

    def test_les_ecouteurs_du_document_et_de_la_fenetre_passent_par_un_signal(self):
        self.assertIn("const alive = new AbortController();", self.js)
        self.assertIn("#on(target, type, handler, options = {}) { target.addEventListener(type, handler, {...options, signal: alive.signal}); }", self.js)
        # tout écouteur du document ou de la fenêtre, dans tous les fichiers du lecteur, porte le signal (ou passe par #on)
        lines = self.js.splitlines()
        for number, line in enumerate(lines, 1):
            code = line.split("//")[0]
            posed = re.search(r"(?<![\w.#])(?:document\.|window\.|win\.)?addEventListener\(", code) and not re.search(r"(video|box|seek|slider|button|menu|\$\([^)]*\)\??|ui|this\.#\w+)\.addEventListener", code)
            if not posed or "target.addEventListener" in code:
                continue
            if "signal: alive.signal" in code:
                continue
            # appel sur plusieurs lignes : le signal est dans la ligne qui le ferme (« }, {capture: true, signal: alive.signal}); »)
            closing = next((l for l in lines[number:number + 60] if re.match(r"^\s*\}, \{[^}]*\}\);", l)), "")
            self.assertIn("signal: alive.signal", closing, f"ligne {number} : écouteur global sans signal : {line.strip()}")
        self.assertNotIn("this.#abort", self.js)

    def test_destruction(self):
        self.assertIn("destroy() {", self.js)
        destroy = self.js.split("  destroy() {")[1].split("\n  }\n")[0]
        for part in ("alive.abort()", "observer.disconnect()", "cancelAnimationFrame", "clearTimeout"):
            self.assertIn(part, destroy)

    def test_un_seul_ecouteur_par_evenement_de_la_video_dans_la_lecture(self):
        playback = self.js.split("#bindPlayback() {")[1].split("\n  }\n")[0]
        types = re.findall(r"^\s{6}(\w+): \[", playback, re.M)
        self.assertEqual(len(types), len(set(types)))                           # chaque événement n'apparaît qu'une fois
        self.assertEqual(playback.count("video.addEventListener("), 1)


if __name__ == "__main__":
    unittest.main()
