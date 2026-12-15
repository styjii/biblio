"""Bouton « Retour » : historique du navigateur d'abord (même dossier, même défilement, même filtre), dossier parent seulement en repli.
Dossier précédent disparu : on ouvre le dossier existant le plus proche."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import assets, config
from app.routes.browse import BrowseRoutes
from app.views.layout import doc_close, sidebar
from app.templating import render

ROOT = Path(__file__).resolve().parent.parent

HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const code = fs.readFileSync(process.argv[1], 'utf8');
const run = (opts) => {
  const calls = {back: 0, href: null, scrolls: [], replaced: []};
  const listeners = {doc: {}, win: {}};
  const history = {length: opts.length ?? 3, state: opts.state ?? null, scrollRestoration: 'auto',
    back() { calls.back++; }, replaceState(s) { this.state = s; calls.replaced.push(s); }};
  const win = {
    scrollY: opts.scrollY ?? 0, location: {origin: 'http://h', search: '', href: 'http://h/browse', pathname: '/browse', set href(v) { calls.href = v; }, get href() { return calls.href ?? opts.url ?? null; }},
    addEventListener: (t, f) => { (listeners.win[t] ??= []).push(f); },
    scrollTo: (x, y) => { win.scrollY = y; calls.scrolls.push(y); }, setTimeout: (f) => { f(); return 1; }, clearTimeout() {},
    requestAnimationFrame: (f) => f(),
  };
  const store = {...(opts.session ?? {})};
  const document = {referrer: opts.referrer ?? '', hidden: false, querySelector: () => null,
    querySelectorAll: () => opts.items ?? [],
    addEventListener: (t, f) => { (listeners.doc[t] ??= []).push(f); }};
  const ctx = {window: win, document, history, location: win.location, URL, URLSearchParams, Number, Math, setTimeout: win.setTimeout, clearTimeout() {},
    requestAnimationFrame: win.requestAnimationFrame, addEventListener: win.addEventListener, scrollTo: win.scrollTo, JSON, Object,
    innerHeight: 800, sessionStorage: {getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; }, removeItem: (k) => { delete store[k]; }}};
  Object.defineProperty(ctx, 'scrollY', {get: () => win.scrollY});
  vm.createContext(ctx); vm.runInContext(code, ctx);
  return {nav: ctx.window.BiblioNav, calls, listeners, history, session: store};
};
const out = {};
const APP = 'http://h/browse?folder=a';
{ const r = run({referrer: APP}); r.nav.back('/browse?folder=parent'); out.appPrecedente = {back: r.calls.back, href: r.calls.href}; }
{ const r = run({referrer: ''}); r.nav.back('/browse?folder=parent'); out.sansReferent = {back: r.calls.back, href: r.calls.href}; }
{ const r = run({referrer: 'http://autre/page'}); r.nav.back('/browse?folder=parent'); out.autreSite = {back: r.calls.back, href: r.calls.href}; }
{ const r = run({referrer: APP, length: 1}); r.nav.back('/browse?folder=parent'); out.nouvelOnglet = {back: r.calls.back, href: r.calls.href}; }
{ const r = run({}); r.nav.save({g: 'pdf', q: 'abc'}); r.nav.save({y: 640});
  out.etat = r.history.state; out.relu = r.nav.saved(); }
{ const r = run({state: {autre: 1}}); r.nav.save({g: 'x'}); out.fusion = r.history.state; }
{ const r = run({state: {nav: {y: 700}}}); r.nav.track(); r.nav.restore(); out.restore = {scrolls: r.calls.scrolls, manual: r.history.scrollRestoration}; }
{ const r = run({state: {nav: {}}}); r.nav.restore(); out.sansPosition = r.calls.scrolls; }
const item = (f, top) => ({dataset: {f}, offsetParent: {}, getBoundingClientRect: () => ({top, height: 100})});
{ const r = run({state: {nav: {y: 700, open: 'a.mp4'}}, session: {'fl:last': 'b.mp4'}, items: [item('a.mp4', 100), item('b.mp4%26x', 2000), item('b.mp4', 2000)]});
  r.nav.restore(); out.suitLeDernier = {scrolls: r.calls.scrolls, open: r.history.state.nav.open}; }
{ const r = run({state: {nav: {y: 700, open: 'a.mp4'}}, session: {'fl:last': 'a.mp4'}, items: [item('a.mp4', 100)]});
  r.nav.restore(); out.memeElement = r.calls.scrolls; }
{ const r = run({state: {nav: {y: 700, open: 'a.mp4'}}, session: {'fl:last': 'zz.mp4'}, items: [item('a.mp4', 100)]});
  r.nav.restore(); out.elementAbsent = r.calls.scrolls; }
{ const r = run({state: {nav: {y: 700}}, session: {'fl:last': 'b.mp4'}, items: [item('b.mp4', 2000)]});
  r.nav.restore(); out.rechargement = r.calls.scrolls; }
{ const r = run({state: {}, session: {'fl:last': 'b.mp4', 'fl:reveal': '1'}, items: [item('b.mp4', 2000)]});
  r.nav.restore(); out.ouvrirLeDossier = {scrolls: r.calls.scrolls, flag: r.session['fl:reveal'] ?? null}; }
{ const r = run({state: {}, session: {'fl:last': 'b.mp4'}, items: [item('b.mp4', 2000)]});
  r.nav.restore(); out.lienSimple = r.calls.scrolls; }
{ const r = run({state: {nav: {y: 700}}}); r.nav.restore(); r.listeners.win.wheel[0](); r.calls.scrolls.length = 0; r.listeners.win.load[0]();
  out.utilisateurReprendLaMain = r.calls.scrolls; }
{ const r = run({referrer: APP});
  const link = {getAttribute: () => '/browse?folder=parent'}; let prevented = false;
  r.listeners.doc.click[0]({target: {closest: (s) => (s === '[data-back]' ? link : null)}, preventDefault() { prevented = true; }, button: 0});
  out.clic = {prevented, back: r.calls.back};
  const plain = run({referrer: APP}); let p2 = false;
  plain.listeners.doc.click[0]({target: {closest: () => link}, ctrlKey: true, preventDefault() { p2 = true; }, button: 0});
  out.ctrlClic = {prevented: p2, back: plain.calls.back}; }
// ----- Retour d'une page de dossier : toujours le dossier parent -----
const PARENT = '/browse?folder=parent';
const HERE = 'http://h/browse?folder=parent%2Fchild&r=ID';
{ const r = run({referrer: 'http://h/browse?folder=parent&r=ID', url: HERE}); r.nav.back(PARENT, true);
  out.parentPrecedent = {back: r.calls.back, href: r.calls.href}; }
{ const r = run({referrer: 'http://h/view?f=parent%2Fchild%2Fa.txt&r=ID', url: HERE}); r.nav.back(PARENT, true);
  out.apresUnFichier = {back: r.calls.back, href: r.calls.href, flag: r.session['fl:parent']}; }
{ const r = run({referrer: 'http://h/browse?folder=autre&r=ID', url: HERE}); r.nav.back(PARENT, true);
  out.apresUnAutreDossier = {back: r.calls.back, href: r.calls.href}; }
{ const r = run({referrer: 'http://h/browse?folder=parent&r=AUTRE', url: HERE}); r.nav.back(PARENT, true);
  out.autreDossierDEntree = {back: r.calls.back, href: r.calls.href}; }
{ const r = run({referrer: 'http://h/browse?cat=docs', url: 'http://h/browse?folder=top'}); r.nav.back('/browse', true);
  out.racineApresCategorie = {back: r.calls.back, href: r.calls.href}; }
{ const r = run({referrer: '', url: HERE}); r.nav.back(PARENT, true);
  out.parentSansReferent = {back: r.calls.back, href: r.calls.href}; }
{ const r = run({referrer: 'http://h/view?f=x', url: HERE}); const link = {dataset: {back: 'parent'}, getAttribute: () => PARENT}; let prevented = false;
  r.listeners.doc.click[0]({target: {closest: (q) => (q === '[data-back]' ? link : null)}, preventDefault() { prevented = true; }, button: 0});
  out.clicParent = {prevented, back: r.calls.back, href: r.calls.href}; }
const MIRROR = JSON.stringify({y: 900, g: 'pdf', q: 'x'});
{ const r = run({url: 'http://h/browse?folder=parent&r=ID', session: {'fl:parent': 'fl:pos:/browse?folder=parent', 'fl:pos:/browse?folder=parent': MIRROR}});
  r.nav.track(); r.nav.restore(); out.parentRetrouve = {saved: r.nav.saved(), scrolls: r.calls.scrolls, flag: r.session['fl:parent'] ?? null}; }
{ const r = run({url: 'http://h/browse?folder=parent&r=ID', session: {'fl:parent': 'fl:pos:/browse?folder=autre', 'fl:pos:/browse?folder=parent': MIRROR}});
  out.autreParent = r.nav.saved(); }
{ const r = run({url: 'http://h/browse?folder=parent&r=ID', session: {'fl:pos:/browse?folder=parent': MIRROR}}); out.lienSimpleSansEtat = r.nav.saved(); }
console.log(JSON.stringify(out));
"""


class NavJsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", "-e", HARNESS, str(ROOT / "frontend/js/nav.js")], capture_output=True, text=True, timeout=30)
        assert out.returncode == 0, out.stderr
        cls.r = json.loads(out.stdout)

    def test_page_precedente_de_l_application_retour_navigateur(self):
        self.assertEqual(self.r["appPrecedente"], {"back": 1, "href": None})        # history.back() : même état qu'au départ

    def test_sans_page_precedente_de_l_application_repli_sur_le_lien(self):
        for case in ("sansReferent", "autreSite", "nouvelOnglet"):
            with self.subTest(case=case):
                self.assertEqual(self.r[case], {"back": 0, "href": "/browse?folder=parent"})

    def test_l_etat_de_la_liste_est_fusionne_dans_l_entree_d_historique(self):
        self.assertEqual(self.r["etat"], {"nav": {"g": "pdf", "q": "abc", "y": 640}})
        self.assertEqual(self.r["relu"], {"g": "pdf", "q": "abc", "y": 640})
        self.assertEqual(self.r["fusion"], {"autre": 1, "nav": {"g": "x"}})          # l'état d'autres modules est conservé

    def test_defilement_restaure_une_fois_la_liste_prete(self):
        self.assertEqual(self.r["restore"]["manual"], "manual")                      # le navigateur ne restaure pas trop tôt
        self.assertIn(700, self.r["restore"]["scrolls"])
        self.assertEqual(self.r["sansPosition"], [])                                 # rien à restaurer : pas de défilement parasite

    def test_retour_sur_la_liste_suit_le_dernier_element_ouvert(self):
        suit = self.r["suitLeDernier"]
        self.assertEqual(suit["scrolls"][0], 1650)                                   # la vidéo où la lecture s'est arrêtée, centrée dans l'écran (2000 - (800 - 100) / 2)
        self.assertEqual(suit["open"], "")                                           # un rechargement ultérieur reprend la position, pas cet élément
        self.assertEqual(self.r["memeElement"], [700])                               # même élément qu'au départ : position exacte d'avant
        self.assertEqual(self.r["elementAbsent"], [700])                             # dernier élément filtré ou absent : position mémorisée
        self.assertEqual(self.r["rechargement"], [700])                              # sans élément cliqué sur cette entrée : position mémorisée
        self.assertEqual(self.r["ouvrirLeDossier"]["scrolls"][0], 1650)              # « Ouvrir le dossier » : la liste s'ouvre sur l'élément en cours
        self.assertIsNone(self.r["ouvrirLeDossier"]["flag"])                         # le drapeau ne sert qu'une fois
        self.assertEqual(self.r["lienSimple"], [])                                   # simple lien vers la liste : début de liste, comme avant

    def test_ne_lutte_pas_contre_l_utilisateur(self):
        self.assertEqual(self.r["utilisateurReprendLaMain"], [])

    def test_retour_d_un_dossier_revient_au_parent_precedent_par_l_historique(self):
        self.assertEqual(self.r["parentPrecedent"], {"back": 1, "href": None})       # le parent est l'entrée précédente : il revient tel quel, sans entrée en plus

    def test_retour_d_un_dossier_ne_revient_pas_a_l_action_precedente(self):
        for case in ("apresUnFichier", "apresUnAutreDossier", "autreDossierDEntree", "racineApresCategorie", "parentSansReferent"):
            with self.subTest(case=case):
                self.assertEqual(self.r[case]["back"], 0)                           # jamais history.back() vers autre chose que le parent
        self.assertEqual(self.r["apresUnFichier"]["href"], "/browse?folder=parent")
        self.assertEqual(self.r["apresUnFichier"]["flag"], "fl:pos:/browse?folder=parent")   # la position du parent sera remise
        self.assertEqual(self.r["racineApresCategorie"]["href"], "/browse")
        self.assertEqual(self.r["clicParent"], {"prevented": True, "back": 0, "href": "/browse?folder=parent"})

    def test_le_parent_retrouve_sa_position_son_filtre_et_sa_recherche(self):
        found = self.r["parentRetrouve"]
        self.assertEqual(found["saved"], {"y": 900, "g": "pdf", "q": "x"})
        self.assertIn(900, found["scrolls"])
        self.assertIsNone(found["flag"])                                            # le drapeau ne sert qu'une fois
        self.assertEqual(self.r["autreParent"], {})                                 # drapeau d'un autre dossier : rien n'est repris
        self.assertEqual(self.r["lienSimpleSansEtat"], {})                          # simple lien vers un dossier : début de liste, comme avant

    def test_clic_sur_un_retour(self):
        self.assertEqual(self.r["clic"], {"prevented": True, "back": 1})
        self.assertEqual(self.r["ctrlClic"], {"prevented": False, "back": 0})        # ctrl+clic : nouvel onglet, lien d'origine


class MarquageTests(unittest.TestCase):
    def test_nav_js_est_charge_sur_toutes_les_pages(self):
        self.assertIn("window.BiblioNav", assets.NAV_JS)
        self.assertTrue(doc_close("").count("BiblioNav") >= 1)
        self.assertTrue(doc_close("", shell=True).count("BiblioNav") >= 1)

    def test_les_boutons_retour_passent_par_l_historique(self):
        self.assertIn("data-back", render("viewer/header", back="/browse", title="t", dirty="", small_attrs="", subtitle="", save_button="", theme_button="", tools=""))
        self.assertIn("data-back", render("components/pill_back", href="/browse"))
        self.assertIn("data-back", render("layout/app_back", href="/browse", mode=""))    # bouton Retour de l'en-tête de la coque

    def test_le_retour_des_pages_de_dossier_est_marque_parent(self):
        from app.views.layout import shell_open
        self.assertIn("data-back='parent'", shell_open("files", back="/browse", back_to_parent=True))
        self.assertNotIn("data-back='parent'", shell_open("files", back="/"))            # catégories, lecteurs : historique d'abord
        source = (ROOT / "app/routes/browse.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("back_to_parent=True"), 1)                         # page de dossier seulement, pas la catégorie

    def test_les_liens_vers_un_dossier_ne_sont_pas_des_retours(self):
        self.assertNotIn("data-back", sidebar("files"))

    def test_les_pages_de_lecture_utilisent_nav_js(self):
        for rel in ("frontend/js/viewer.js", "frontend/js/image/02-visionneuse.js"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("BiblioNav.back", text, rel)
            self.assertNotIn("location.href = C.back", text)
            self.assertNotIn("location.href = cfg.back", text)

    def test_le_lecteur_video_n_empile_pas_d_entrees_d_historique(self):
        text = (ROOT / "frontend/js/watch/04-commandes.js").read_text(encoding="utf-8")
        self.assertNotIn("pushState", text)
        self.assertIn("replaceState", text)
        self.assertIn("{replace: true}", text)

    def test_filtre_et_recherche_suivent_l_entree_d_historique(self):
        text = "".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "frontend/js/browse").glob("*.js")))
        for part in ("BiblioNav?.saved()", "BiblioNav?.save({g:"):
            self.assertIn(part, text)
        self.assertNotIn("BiblioNav.restore()", text)                                  # branché une seule fois, par nav.js (toutes les listes)
        self.assertIn("isList()", assets.NAV_JS)


class DossierDisparuTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name).resolve()
        (self.t / "a" / "b").mkdir(parents=True)
        self.lib = config.Library()
        self.lib.build(str(self.t), [])
        self.patch = mock.patch.object(config, "library", self.lib)
        self.patch.start()
        self.sent = []
        self.handler = BrowseRoutes.__new__(BrowseRoutes)
        self.handler.send_response = lambda code: self.sent.append(("status", code))
        self.handler.send_header = lambda k, v: self.sent.append((k, v))
        self.handler.end_headers = lambda: None

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def location(self):
        return dict(self.sent[1:])["Location"]

    def test_redirige_vers_le_parent_existant_le_plus_proche(self):
        self.handler._redirect_to_nearest_folder(self.t / "a" / "b" / "supprime" / "profond")
        self.assertEqual(self.sent[0], ("status", 302))
        self.assertTrue(self.location().startswith("/browse?folder=a%2Fb&gone=supprime&r="), self.location())   # nomme le premier dossier absent

    def test_remonte_jusqu_a_la_racine(self):
        self.handler._redirect_to_nearest_folder(self.t / "disparu")
        self.assertTrue(self.location().startswith("/browse?folder=&gone=disparu&r="), self.location())

    def test_dossier_deplace(self):
        shutil.move(str(self.t / "a" / "b"), str(self.t / "b2"))
        self.handler._redirect_to_nearest_folder(self.t / "a" / "b")
        self.assertTrue(self.location().startswith("/browse?folder=a&gone=b&r="), self.location())


if __name__ == "__main__":
    unittest.main()
