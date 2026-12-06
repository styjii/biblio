"""Chargement des fichiers front-end (CSS, JS, gabarits HTML) et du bundle de l'éditeur.

Convention : un chemin qui désigne un dossier regroupe des fichiers `NN-nom` concaténés dans l'ordre
alphabétique (un script découpé par sections, une feuille de style découpée par thèmes). Chaque bloc est
précédé d'un saut de ligne, puis inséré tel quel dans la page (<style> / <script>) : aucune requête de
plus pour le navigateur. Pour un dossier de scripts (`wrap=True`), le serveur enveloppe l'ensemble dans une
fonction anonyme auto-appelée : les fichiers partagent une même portée sans rien exposer à la page, et chacun
reste un fichier JavaScript valide pris isolément (éditeur, linter).
"""

import gzip
import hashlib

from app import config

FRONTEND_DIR = config.HERE / "frontend"


def asset(rel, wrap=False):
    """Contenu d'un fichier de frontend/ (ou des fichiers d'un dossier, dans l'ordre alphabétique).

    `wrap=True` (scripts d'un dossier) : l'ensemble est placé dans une fonction anonyme auto-appelée.
    Seuls les fichiers .js et .css sont lus (un dossier peut contenir un jsconfig.json pour l'éditeur).
    """
    path = FRONTEND_DIR / rel
    files = sorted(p for p in path.iterdir() if p.is_file() and p.suffix in (".js", ".css")) if path.is_dir() else [path]
    body = "".join(p.read_text(encoding="utf-8") for p in files)
    return f"\n(() => {{\n{body}}})();\n" if wrap else "\n" + body


# Gabarits et scripts communs
THEME_INIT = asset("templates/partials/theme_init.html")
ERROR_BACK_JS = asset("js/error-page.js")
THEME_JS = asset("js/theme.js")
NAV_JS = asset("js/nav.js")
DECORATE_JS = asset("js/decorate.js")
# Aperçu vidéo au survol / à l'appui sur les vignettes (navigation et liste du lecteur vidéo)
HOVER_PREVIEW_JS = asset("js/hover-preview.js")
LOCK_JS = asset("js/lock.js")
# Coque (barre latérale) : tiroir mobile, favoris mémorisés dans le navigateur
SHELL_JS = asset("js/shell.js")
TRASH_JS = asset("js/trash.js")

# Feuille de style commune
CSS = asset("css/main")

# Envois de fichiers : le moteur (aussi servi seul, en repli), le SharedWorker (moteur + glue) et le panneau commun
TRANSFER_ENGINE_JS = asset("js/transfers/engine.js")
TRANSFER_WORKER_JS = TRANSFER_ENGINE_JS + asset("js/transfers/worker.js")
TRANSFER_UI_JS = asset("js/transfers/ui.js")
TRANSFER_VERSION = hashlib.sha1(TRANSFER_WORKER_JS.encode("utf-8")).hexdigest()[:10]   # change avec le code : un worker périmé n'est pas réutilisé

# Mémoire de la position de lecture (serveur, par appareil), partagée par les lecteurs audio et vidéo
PROGRESS_JS = asset("js/progress.js")

# Minuterie d'arrêt (désactivée, 15 à 60 minutes, fin du média), partagée par les lecteurs audio et vidéo
SLEEP_JS = asset("js/sleep-timer.js")

# Pages
BROWSE_JS = asset("js/browse", wrap=True)
VIEWER_JS = asset("js/viewer.js")
PREVIEW_JS = asset("js/preview.js")
WATCH_JS = asset("js/watch", wrap=True)
MD_CSS = asset("css/markdown.css")
MD_JS = asset("js/markdown", wrap=True)
DASH_CSS = asset("css/dashboard.css")
DASH_JS = asset("js/dashboard", wrap=True)
HOME_CSS = asset("css/home.css")
IMAGE_CSS = asset("css/image.css")
IMAGE_JS = asset("js/image", wrap=True)
HOME_JS = asset("js/home", wrap=True)
LISTEN_CSS = asset("css/listen.css")
LISTEN_JS = asset("js/listen", wrap=True)


class EditorBundle:
    """Bundle JavaScript de l'éditeur (editor.bundle.js) : contenu, version gzip et version (mtime), rechargé si modifié."""

    def __init__(self, path):
        self.path = path
        self._key = None
        self._data = {}

    def get(self):
        key = self.path.stat().st_mtime_ns
        if self._key != key:
            raw = self.path.read_bytes()
            self._data = {"raw": raw, "gz": gzip.compress(raw, 6), "v": str(key)}
            self._key = key
        return self._data

    @property
    def available(self):
        return self.path.is_file()


editor_bundle = EditorBundle(config.BUNDLE)
# Bibliothèques tierces du lecteur Markdown (dossier vendor/) : mêmes règles que l'éditeur (gzip en mémoire, version = date de modification).
vendor_bundles = {name: EditorBundle(config.VENDOR_DIR / name) for name in config.VENDOR_FILES}


def vendor_url(name):
    """Adresse versionnée d'une bibliothèque de vendor/ (chaîne vide si le fichier est absent : la page s'en passe)."""
    bundle = vendor_bundles.get(name)
    return f"/static/vendor/{name}?v={bundle.get()['v']}" if bundle and bundle.available else ""
