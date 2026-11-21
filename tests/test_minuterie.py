"""Minuterie d'arrêt (lecteurs audio et vidéo) et focus clavier des curseurs : script partagé, intégration, accessibilité."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "Node.js n'est pas installé")
class SleepTimerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", str(ROOT / "tests" / "js" / "sleep_timer_harness.js")], capture_output=True, text=True, timeout=60)
        assert out.returncode == 0, out.stderr
        cls.r = json.loads(out.stdout)

    def test_ordre_des_choix_et_libelles(self):
        self.assertEqual(self.r["cycle"], ["off", 15, 30, 45, 60, "end", "off"])
        self.assertEqual(self.r["libelles"], {"off": "Désactivée", "duree": "15 min", "actuel": "30 min (reste 30 min)", "fin": "Fin de piste",
                                              "court": "30 min", "actif": True, "restantes": 30})
        self.assertEqual(self.r["apres5min"], {"restantes": 25, "court": "25 min"})
        self.assertEqual(self.r["eteinte"]["intervalles"], 0)           # désactivée : plus aucune minuterie en cours

    def test_baisse_du_volume_puis_pause_et_volume_rendu(self):
        r = self.r["echeance"]
        self.assertEqual((r["avant"], r["milieu"]), (0.8, 0.8))          # rien avant les dernières secondes
        self.assertEqual(r["baisse"], 0.4)                              # à 5 s de la fin : volume à moitié
        self.assertEqual((r["pauses"], r["volume"], r["choix"], r["stops"], r["intervalles"]), (1, 0.8, "off", ["time"], 0))

    def test_volume_regle_pendant_la_baisse_est_respecte(self):
        r = self.r["reglageManuel"]
        self.assertEqual((r["apresReglage"], r["volume"], r["pauses"], r["stops"]), (0.3, 0.3, 1, ["time"]))

    def test_annulation_et_page_quittee_rendent_le_volume(self):
        self.assertEqual(self.r["annulation"], {"baisse": True, "volume": 0.8, "pauses": 0})
        self.assertEqual(self.r["pagehide"], {"baisse": True, "volume": 0.8})
        self.assertEqual(self.r["enPause"], {"volume": 0.8})            # lecture en pause : pas de baisse

    def test_fin_du_media(self):
        r = self.r["fin"]
        self.assertFalse(self.r["finInactive"])
        self.assertEqual((r["pauses"], r["actif"], r["consomme"], r["apres"], r["deuxieme"], r["stops"]), (0, True, True, False, False, ["end"]))

    def test_echeance_absolue_meme_si_les_minuteries_sont_ralenties(self):
        self.assertEqual(self.r["retard"], {"pauses": 1, "stops": ["time"], "volume": 0.8})


class IntegrationTests(unittest.TestCase):
    def test_script_partage_charge_par_les_trois_pages_de_lecture(self):
        self.assertIn('SLEEP_JS = asset("js/sleep-timer.js")', read("app/assets.py"))
        player = read("app/routes/player.py")
        self.assertEqual(player.count("{SLEEP_JS}"), 2)                  # page de lecture vidéo et lecteur audio
        self.assertIn("{PROGRESS_JS}{SLEEP_JS}{WATCH_JS}{HOME_JS}", read("app/views/home.py"))   # lecteur local de l'accueil

    def test_audio_bouton_clavier_et_fin_de_piste(self):
        html = read("frontend/templates/player/listen.html")
        self.assertRegex(html, r"id='b-sleep'[^>]*aria-pressed='false'")
        self.assertIn("<kbd>T</kbd> minuterie d'arrêt", html)
        js = read("frontend/js/listen/06-lecteur.js")
        self.assertIn("t: () => this.cycleSleep()", js)
        self.assertRegex(js, r"audio\.addEventListener\('ended', \(\) => \{\s+this\.#position\.finish\(\);\s+if \(this\.#sleep\.consumeEnd\(\)\)")   # pas d'enchaînement
        self.assertIn("Home: () => { audio.currentTime = 0; }", js)

    def test_video_menu_et_fin_de_video(self):
        ui = read("frontend/js/watch/03-interface-du-lecteur.js")
        self.assertIn("row(\"Minuterie d'arrêt\"", ui)
        self.assertIn("this.#panel === 'sleep'", ui)
        self.assertIn("for (const choice of SleepTimer.CHOICES)", ui)
        cmd = read("frontend/js/watch/04-commandes.js")
        self.assertRegex(cmd, r"#onEnded\(\) \{\s+this\.#resume\.finish\(\);\s+if \(this\.#sleep\.consumeEnd\(\)\) return;")
        self.assertIn('"moon"', read("app/views/player.py"))             # icône du menu

    def test_les_curseurs_gardent_le_focus_au_clavier(self):
        """Avant : « blur() » à chaque changement, donc chaque flèche faisait perdre sa place à un utilisateur du clavier."""
        for rel in ("frontend/js/listen/06-lecteur.js", "frontend/js/watch/02-volume-vitesse.js"):
            js = read(rel)
            self.assertNotRegex(js, r"addEventListener\('change', \(\{target\}\) => target\.blur\(\)\)", rel)
            self.assertIn("pointerdown", js)
            self.assertRegex(js, r"keydown', \(\) => \{ byPointer = false; \}")


if __name__ == "__main__":
    unittest.main()
