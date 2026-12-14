"""Le .env.example livré reste valide : toutes ses clés sont connues, ses valeurs sont lisibles et le serveur démarre avec."""
import http.client
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import EnvFile, parse_disks, parse_flag  # noqa: E402

# clés lues dans le .env (EnvFile.get) ; les autres (PORT, DOCS, ENV, PDFJS) ne viennent que de l'environnement
FILE_KEYS = {"BIBLIO_DISKS", "BIBLIO_TOKEN", "BIBLIO_PASSWORD", "BIBLIO_DASHBOARD_PASSWORD", "BIBLIO_TRASH", "BIBLIO_TRASH_DAYS", "BIBLIO_INDEX_DEPTH",
             "BIBLIO_MAX_UPLOAD_MB", "BIBLIO_UPLOAD_ALLOWED", "BIBLIO_UPLOAD_BLOCKED", "BIBLIO_FFMPEG", "BIBLIO_FFPROBE"}
ENV_ONLY = {"BIBLIO_PORT", "BIBLIO_DOCS", "BIBLIO_ENV", "BIBLIO_PDFJS"}
EXAMPLE = ROOT / ".env.example"


class EnvExampleTests(unittest.TestCase):
    def test_cles_connues_et_valeurs_valides(self):
        text = EXAMPLE.read_text(encoding="utf-8")
        values = EnvFile.read(EXAMPLE)
        self.assertTrue(values, "aucune clé active")
        self.assertLessEqual(set(values), FILE_KEYS)
        # toute clé citée (active ou en commentaire) est une clé que le programme lit vraiment
        mentioned = set(re.findall(r"BIBLIO_[A-Z_]+", text))
        self.assertLessEqual(mentioned, FILE_KEYS | ENV_ONLY)
        # chaque clé lue dans le .env y est documentée
        self.assertTrue(FILE_KEYS <= mentioned, FILE_KEYS - mentioned)
        self.assertEqual(len(parse_disks(values["BIBLIO_DISKS"])), 3)
        self.assertTrue(parse_flag(values["BIBLIO_TRASH"], True))
        self.assertEqual(int(values["BIBLIO_TRASH_DAYS"]), 0)
        self.assertEqual(int(values["BIBLIO_MAX_UPLOAD_MB"]), 4096)

    def test_toutes_les_options_du_projet_sont_documentees(self):
        sources = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "app").rglob("*.py"))
        used = set(re.findall(r"BIBLIO_[A-Z_]+", sources))
        self.assertLessEqual(used, FILE_KEYS | ENV_ONLY | {"BIBLIO_"}, "option absente de l'exemple : " + str(used - FILE_KEYS - ENV_ONLY))

    def test_le_serveur_demarre_avec_l_exemple(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "docs").mkdir()
            (tmp / "docs" / "a.txt").write_text("a", encoding="utf-8")
            text = EXAMPLE.read_text(encoding="utf-8")
            text = text.replace("/home/utilisateur/Documents", str(tmp / "docs")).replace("/mnt/ext0", str(tmp / "ext")).replace("/sdcard", str(tmp / "sd"))
            text = re.sub(r"^BIBLIO_TOKEN=.*$", "BIBLIO_TOKEN=jeton-de-test", text, flags=re.M)
            env = tmp / "test.env"
            env.write_text(text, encoding="utf-8")
            env.chmod(0o600)
            proc = subprocess.Popen([sys.executable, "server.py", "-p", "18775", "-e", str(env)], cwd=ROOT,
                                    env=dict(os.environ, XDG_CACHE_HOME=str(tmp / "c"), XDG_CONFIG_HOME=str(tmp / "g"), HOME=str(tmp)),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(60):
                    try:
                        conn = http.client.HTTPConnection("127.0.0.1", 18775, timeout=1)
                        conn.request("GET", "/?token=jeton-de-test")
                        response = conn.getresponse()
                        body = response.read().decode("utf-8", "replace")
                        break
                    except OSError:
                        time.sleep(0.25)
                else:
                    self.fail("le serveur ne démarre pas avec .env.example")
                self.assertIn(response.status, (200, 302))
                cookie = response.getheader("Set-Cookie", "").split(";")[0]
                conn = http.client.HTTPConnection("127.0.0.1", 18775, timeout=5)
                conn.request("GET", "/", headers={"Cookie": cookie})
                home = conn.getresponse().read().decode("utf-8", "replace")
                for name in ("Documents", "Disque externe", "Disque interne"):
                    self.assertIn(name, home)
            finally:
                proc.terminate()
                proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
