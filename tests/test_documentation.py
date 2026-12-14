"""La documentation d'architecture reste vraie : la carte du frontend est celle du code, et les fichiers cités dans docs/architecture.md existent."""
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
FILE_TOKEN = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|js|css|html|md))`")


class CarteDuFrontendTests(unittest.TestCase):
    def test_carte_a_jour(self):
        result = subprocess.run([sys.executable, "tools/carte_frontend.py", "--check"], cwd=ROOT)
        self.assertEqual(result.returncode, 0, "docs/carte-frontend.md n'est plus à jour : lancer « python3 tools/carte_frontend.py » puis la versionner")

    def test_chaque_dossier_de_scripts_est_dans_la_carte(self):
        carte = (ROOT / "docs" / "carte-frontend.md").read_text(encoding="utf-8")
        for folder in sorted(p.name for p in (ROOT / "frontend" / "js").iterdir() if p.is_dir()):
            self.assertIn(f"## `js/{folder}/`", carte, folder)

    def test_chaque_fichier_de_script_est_dans_la_carte(self):
        carte = (ROOT / "docs" / "carte-frontend.md").read_text(encoding="utf-8")
        for path in sorted((ROOT / "frontend" / "js").rglob("*.js")):
            if path.parent.name != "transfers":                                       # moteur partagé avec un worker : hors carte
                self.assertIn(f"`{path.name}`", carte, str(path.relative_to(ROOT)))


class FichiersCitesTests(unittest.TestCase):
    def test_les_fichiers_cites_existent(self):
        known = {p.name for base in ("app", "frontend", "tests", "tools", "docs") for p in (ROOT / base).rglob("*") if p.is_file()}
        missing = []
        for token in sorted(set(FILE_TOKEN.findall(DOC))):
            if "*" in token or token.startswith("/"):                                  # motifs (NN-*.css) et adresses du serveur (/static/editor.js)
                continue
            if not (ROOT / token).exists() and Path(token).name not in known:
                missing.append(token)
        self.assertEqual(missing, [], "fichiers cités dans docs/architecture.md qui n'existent plus")

    def test_ordre_des_blocs_decrit_comme_dans_le_code(self):
        from app import assets
        watch_order = ["NAV_JS", "TRANSFER_UI_JS", "SHELL_JS", "THEME_JS", "DECORATE_JS", "HOVER_PREVIEW_JS", "PROGRESS_JS", "SLEEP_JS", "WATCH_JS"]
        row = next(line for line in DOC.splitlines() if line.startswith("| **Vidéo `/watch`**"))
        positions = [row.index(name) for name in watch_order]
        self.assertEqual(positions, sorted(positions))                                 # le tableau suit l'ordre annoncé
        self.assertTrue(hasattr(assets, "WATCH_JS") and hasattr(assets, "LISTEN_JS"))


if __name__ == "__main__":
    unittest.main()
