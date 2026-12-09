"""Glisser-déposer dans la feuille d'envoi, dans un vrai navigateur (Chromium via Playwright ; ignoré s'il est absent).

Vérifie : les trois options côte à côte, la sélection affichée avant l'envoi, les contrôles préalables par fichier, le retrait,
le dépôt d'un dossier, le clavier, le mobile tactile, et que les deux options d'origine envoient toujours immédiatement."""
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

try:
    from playwright.sync_api import sync_playwright
except ImportError:                                           # pragma: no cover
    sync_playwright = None

from test_upload_prevalidation import Server  # noqa: E402

DROP_JS = """(names) => {
  const dt = new DataTransfer();
  for (const [name, size, text] of names) dt.items.add(new File([text ?? new Uint8Array(size)], name));
  document.getElementById('up-drop').dispatchEvent(new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: dt}));
}"""
ROWS = "[...document.querySelectorAll('#up-stage-list .stg')].map(r => [r.querySelector('.n').textContent, r.className.replace('stg ', '')])"
SETTLED = "document.querySelectorAll('#up-stage-list .stg').length === {n} && !document.querySelector('#up-stage-list .stg.check')"


@unittest.skipIf(sync_playwright is None, "Playwright absent")
class DropZoneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Server(18798, "BIBLIO_MAX_UPLOAD_MB=1\n")
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception as error:                            # navigateur non installé
            cls.pw.stop()
            cls.s.stop()
            raise unittest.SkipTest(f"Chromium indisponible : {str(error)[:80]}")
        base = f"http://127.0.0.1:{cls.s.port}"
        cls.cookies = [{"name": c.split("=", 1)[0].strip(), "value": c.split("=", 1)[1].strip(), "url": base} for c in cls.s.cookie.split(";")]
        cls.base = base

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.s.stop()

    def page(self, cookies=None, **options):
        ctx = self.browser.new_context(**{"viewport": {"width": 1100, "height": 800}, **options})
        ctx.add_cookies(self.cookies if cookies is None else cookies)
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(self.base + "/browse")
        page.click("#uploadbtn")
        return page

    def tearDown(self):
        self.assertEqual(getattr(self, "errors", []), [], "erreur JavaScript dans la page")

    def test_trois_options_visibles_et_selection_masquee(self):
        page = self.page()
        for selector in ("#up-pick-files", "#up-pick-dir", "#up-drop"):
            self.assertTrue(page.is_visible(selector), selector)
        self.assertFalse(page.is_visible("#up-stage"))

    def test_selection_controlee_retrait_remplacement_et_envoi(self):
        (self.s.lib / "present1.txt").write_text("ORIGINAL", encoding="utf-8")
        page = self.page()
        page.evaluate(DROP_JS, [["nouveau1.txt", 0, "bonjour"], ["present1.txt", 0, "x"], ["virus1.exe", 2, None], ["gros1.bin", 1024 * 1024 + 5, None]])
        page.wait_for_function(SETTLED.format(n=4), timeout=8000)
        self.assertEqual(page.evaluate(ROWS), [["nouveau1.txt", "ok"], ["present1.txt", "skip"], ["virus1.exe", "bad"], ["gros1.bin", "bad"]])
        messages = page.evaluate("[...document.querySelectorAll('#up-stage-list .msg')].map(m => m.textContent)")
        self.assertIn("coche « Remplacer »", messages[1])
        self.assertIn("(.exe)", messages[2])
        self.assertIn("trop volumineux", messages[3])
        self.assertEqual(page.inner_text("#up-stage-go"), "Envoyer 1 fichier")
        self.assertIn("1 prêt · 3 refusés", page.inner_text("#up-stage-sum"))
        # retirer un fichier de la sélection avant l'envoi
        page.click("#up-stage-list .stg:nth-child(3) .rm")
        page.wait_for_function(SETTLED.format(n=3), timeout=8000)
        self.assertEqual([r[0] for r in page.evaluate(ROWS)], ["nouveau1.txt", "present1.txt", "gros1.bin"])
        # « Remplacer » : le fichier déjà présent devient envoyable
        page.click("label.switch:has(#upover)")
        page.wait_for_function(SETTLED.format(n=3), timeout=8000)
        self.assertEqual(page.evaluate(ROWS), [["nouveau1.txt", "ok"], ["present1.txt", "ok"], ["gros1.bin", "bad"]])
        page.click("#up-stage-go")
        page.wait_for_function("(document.querySelector('#tr-panel')?.innerText || '').includes('2 fichiers envoyés')", timeout=10000)
        self.assertTrue(page.evaluate("document.getElementById('sheet').hidden"))
        self.assertEqual((self.s.lib / "nouveau1.txt").read_text(), "bonjour")
        self.assertEqual((self.s.lib / "present1.txt").read_text(), "x")
        self.assertFalse((self.s.lib / "virus1.exe").exists())
        self.assertFalse((self.s.lib / "gros1.bin").exists())
        self.assertEqual(self.s.temporaires(), [])

    def test_depot_d_un_dossier_avec_sous_dossiers_sans_doublon(self):
        src = Path(self.s.tmp.name) / "projet2"
        (src / "sous" / "profond").mkdir(parents=True)
        (src / "a.txt").write_text("A")
        (src / "sous" / "b.md").write_text("B")
        (src / "sous" / "profond" / "c.txt").write_text("C")
        page = self.page()
        cdp = page.context.new_cdp_session(page)
        data = {"items": [], "files": [str(src)], "dragOperationsMask": 1}

        def drop():
            for kind in ("dragEnter", "dragOver", "drop"):
                cdp.send("Input.dispatchDragEvent", {"type": kind, "x": 150, "y": 400, "data": data})   # à côté de la zone : accepté quand même

        drop()
        page.wait_for_function(SETTLED.format(n=3), timeout=8000)
        self.assertEqual(page.evaluate(ROWS), [["projet2/a.txt", "ok"], ["projet2/sous/b.md", "ok"], ["projet2/sous/profond/c.txt", "ok"]])
        drop()                                                                                    # le même dossier une 2e fois
        page.wait_for_function("document.getElementById('up-stage-sum').textContent.includes('déjà dans la sélection')", timeout=5000)
        self.assertEqual(len(page.query_selector_all("#up-stage-list .stg")), 3)
        page.click("#up-stage-go")
        page.wait_for_function("(document.querySelector('#tr-panel')?.innerText || '').includes('3 fichiers envoyés')", timeout=10000)
        self.assertEqual((self.s.lib / "projet2" / "sous" / "profond" / "c.txt").read_text(), "C")
        self.assertEqual(self.s.temporaires(), [])

    def test_clavier_ouvre_le_selecteur_et_tout_retirer(self):
        page = self.page()
        # Entrée et Espace sur la zone ouvrent le sélecteur : on observe l'appel à input.click() (l'ouverture réelle de la boîte de
        # dialogue du système dépend du navigateur de test, qui ne l'accorde pas toujours à une touche simulée)
        page.evaluate("() => { window.__clics = []; HTMLInputElement.prototype.click = function () { window.__clics.push(this.id); }; }")
        page.focus("#up-drop")
        page.keyboard.press("Enter")
        page.keyboard.press("Space")
        self.assertEqual(page.evaluate("window.__clics"), ["up-in-drop", "up-in-drop"])
        self.assertTrue(page.evaluate("document.getElementById('up-in-drop').multiple"))
        page.set_input_files("#up-in-drop", [{"name": "clavier1.txt", "mimeType": "text/plain", "buffer": b"salut"}])
        page.wait_for_function(SETTLED.format(n=1), timeout=8000)
        self.assertEqual(page.evaluate(ROWS), [["clavier1.txt", "ok"]])
        page.click("#up-stage-clear")
        self.assertFalse(page.is_visible("#up-stage"))
        self.assertFalse((self.s.lib / "clavier1.txt").exists())         # rien n'est envoyé tant qu'on n'a pas cliqué sur « Envoyer »

    def test_la_selection_n_est_pas_reprise_a_la_reouverture(self):
        page = self.page()
        page.evaluate(DROP_JS, [["reste1.txt", 0, "z"]])
        page.wait_for_selector("#up-stage-list .stg")
        page.keyboard.press("Escape")
        page.click("#uploadbtn")
        self.assertFalse(page.is_visible("#up-stage"))

    def test_fichier_depose_hors_de_la_feuille_garde_son_comportement(self):
        page = self.page()
        page.keyboard.press("Escape")                                    # feuille fermée : la page ne détourne aucun dépôt
        prevented = page.evaluate("""() => {
          const dt = new DataTransfer(); dt.items.add(new File(['x'], 'x.txt'));
          return !document.body.dispatchEvent(new DragEvent('dragover', {bubbles: true, cancelable: true, dataTransfer: dt}));
        }""")
        self.assertFalse(prevented)

    def test_mobile_tactile(self):
        page = self.page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        self.assertIn("Touche pour choisir", page.inner_text("#up-drop-hint"))
        page.evaluate(DROP_JS, [["m1.txt", 0, "a"], ["m2.txt", 0, "b"], ["m3.txt", 0, "c"]])
        page.wait_for_function(SETTLED.format(n=3), timeout=8000)
        self.assertFalse(page.evaluate("document.documentElement.scrollWidth > window.innerWidth"))
        size = page.evaluate("(() => { const r = document.querySelector('.stg .rm').getBoundingClientRect(); return [r.width, r.height]; })()")
        self.assertGreaterEqual(min(size), 40)                           # cible tactile confortable
        page.tap("#up-stage-list .stg:nth-child(2) .rm")
        page.wait_for_function(SETTLED.format(n=2), timeout=5000)
        self.assertEqual([r[0] for r in page.evaluate(ROWS)], ["m1.txt", "m3.txt"])

    def test_options_existantes_envoient_toujours_immediatement(self):
        page = self.page()
        with page.expect_file_chooser(timeout=3000) as chooser:
            page.click("#up-pick-files")
        chooser.value.set_files([{"name": "direct1.txt", "mimeType": "text/plain", "buffer": b"direct"}])
        page.wait_for_function("(document.querySelector('#tr-panel')?.innerText || '').includes('1 fichier envoyé')", timeout=10000)
        self.assertEqual((self.s.lib / "direct1.txt").read_text(), "direct")
        self.assertFalse(page.is_visible("#up-stage"))                   # pas de sélection intermédiaire pour ces deux options

    def test_acces_verrouille_pas_de_zone_de_depot(self):
        locked = [c for c in self.cookies if not c["name"].startswith("fl_unlock") and "unlock" not in c["name"].lower()]
        page = self.page(cookies=locked)
        self.assertFalse(page.is_visible("#up-drop"))
        self.assertIn("verrouillé", page.inner_text("#uperr"))


if __name__ == "__main__":
    unittest.main()
