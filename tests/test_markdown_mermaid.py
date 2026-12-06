"""Aperçu Markdown : bibliothèques de vendor/ servies par le serveur, page configurée pour les diagrammes Mermaid et la coloration du code."""
import gzip
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 18766
TOKEN = "test-token"
HARNESS = ROOT / "tests" / "js" / "markdown_highlight_harness.js"
SRC = ROOT / "frontend" / "js" / "markdown"


class MarkdownServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        (tmp / "lib").mkdir()
        (tmp / "lib" / "d.md").write_text("# Titre\n\n```mermaid\nflowchart TD\n  A --> B\n```\n\n```python\nprint(1)\n```\n", encoding="utf-8")
        env = tmp / "test.env"
        env.write_text(f"BIBLIO_TOKEN={TOKEN}\n", encoding="utf-8")
        env.chmod(0o600)
        cls.proc = subprocess.Popen(
            [sys.executable, "server.py", str(tmp / "lib"), "-p", str(PORT), "-e", str(env)], cwd=ROOT,
            env=dict(os.environ, XDG_CACHE_HOME=str(tmp / "cache"), XDG_CONFIG_HOME=str(tmp / "cfg"), HOME=str(tmp)),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                cls.fetch("GET", "/")
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("le serveur ne démarre pas")
        cls.cookie = cls.fetch("GET", f"/?token={TOKEN}")[1].getheader("Set-Cookie", "").split(";")[0]

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=5)
        cls.tmp.cleanup()

    @classmethod
    def fetch(cls, method, path, headers=None, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
        h = dict(headers or {})
        if cookie:
            h["Cookie"] = cookie
        conn.request(method, path, headers=h)
        r = conn.getresponse()
        return r.status, r, r.read()

    def test_bibliotheques_servies_en_gzip_ou_brut(self):
        for name in ("mermaid.min.js", "highlight.min.js"):
            with self.subTest(name=name):
                status, resp, body = self.fetch("GET", f"/static/vendor/{name}", {"Accept-Encoding": "gzip"}, self.cookie)
                self.assertEqual(status, 200)
                self.assertEqual(resp.getheader("Content-Encoding"), "gzip")
                self.assertEqual(gzip.decompress(body), (ROOT / "vendor" / name).read_bytes())
                status, resp, body = self.fetch("GET", f"/static/vendor/{name}", cookie=self.cookie)
                self.assertEqual((status, resp.getheader("Content-Encoding")), (200, None))
                self.assertEqual(body, (ROOT / "vendor" / name).read_bytes())

    def test_liste_fermee_et_acces_protege(self):
        for path in ("/static/vendor/LICENSE-mermaid.txt", "/static/vendor/../server.py", "/static/vendor/%2e%2e/server.py", "/static/vendor/"):
            with self.subTest(path=path):
                self.assertEqual(self.fetch("GET", path, cookie=self.cookie)[0], 404)
        self.assertEqual(self.fetch("GET", "/static/vendor/mermaid.min.js")[0], 401)

    def test_page_apercu_configuree(self):
        status, _, body = self.fetch("GET", "/preview?f=d.md", cookie=self.cookie)
        html = body.decode("utf-8")
        self.assertEqual(status, 200)
        cfg = json.loads(re.search(r"window\.MDCFG = (\{.*?\});\s", html, re.S).group(1))
        self.assertRegex(cfg["mermaid"], r"^/static/vendor/mermaid\.min\.js\?v=\d+$")
        self.assertIn("zoom_in", cfg["dico"])
        # coloration : chargée avant le script de la page ; Mermaid n'est jamais chargé d'avance (seulement si le document a un diagramme)
        self.assertRegex(html, r"<script src='/static/vendor/highlight\.min\.js\?v=\d+'></script>")
        self.assertNotIn("<script src='/static/vendor/mermaid", html)
        self.assertLess(html.index("highlight.min.js"), html.index("window.MDCFG"))


class MarkdownScriptTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js n'est pas installé")
    def test_coloration_et_blocs_mermaid(self):
        result = subprocess.run(["node", str(HARNESS)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[:600])
        out = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertTrue(out)
        for name, value in out.items():
            self.assertTrue(value, name)

    def test_un_seul_systeme_de_coloration(self):
        names = sorted(p.name for p in SRC.glob("*.js"))
        self.assertIn("04-coloration-syntaxique.js", names)
        self.assertNotIn("04-coloration-syntaxique-legere.js", names)
        css = (ROOT / "frontend" / "css" / "markdown.css").read_text(encoding="utf-8")
        self.assertNotIn("pre i.", css)           # ancien style de la coloration maison
        self.assertIn(".hljs-keyword", css)
        self.assertIn("figure.diagram", css)

    def test_diagrammes_dessines_par_mermaid_et_erreurs_isolees(self):
        viewer = (SRC / "12-diagrammes-mermaid.js").read_text(encoding="utf-8")
        self.assertIn("window.mermaid.render(", viewer)
        self.assertIn("securityLevel: 'strict'", viewer)
        self.assertIn("#fail(fig, error)", viewer)


if __name__ == "__main__":
    unittest.main()
