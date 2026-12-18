"""Ligne de commande : lecture des options, configuration, démarrage du serveur HTTP."""

import argparse
import os
import signal
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

from app import config
from app.catalog import index
from app.devices import monitor
from app.handler import FileHandler
from app.playback import playback
from app import uploads
from app.utils import fmt_size, lan_ips


def ffmpeg_hint():
    """Commande d'installation de ffmpeg adaptée au système, et réglage du .env si l'outil est déjà installé ailleurs."""
    if os.name == "nt":
        how = "winget install Gyan.FFmpeg, puis relancer le terminal"
    elif sys.platform == "darwin":
        how = "brew install ffmpeg"
    elif os.environ.get("TERMUX_VERSION"):
        how = "pkg install ffmpeg"
    else:
        how = "sudo apt install ffmpeg"
    return f"{how} ; ou BIBLIO_FFMPEG=chemin dans le .env"


class BiblioServer(ThreadingHTTPServer):
    """Serveur HTTP : un fil par connexion, avec une file d'attente d'acceptation réaliste.

    `request_queue_size` vaut 5 par défaut : dès que plus de 6 connexions arrivent ensemble (une page de vignettes, plusieurs appareils), le noyau
    en jette et le client attend la retransmission du SYN, 1 s plus tard (puis 3 s). Sur un WLAN, c'est un « chargement » interminable."""
    request_queue_size = 256
    daemon_threads = True


class Application:
    """Une exécution de biblio : options -> configuration -> surveillance des appareils -> serveur HTTP."""

    def __init__(self):
        self.args = None
        self.server = None

    # --- options ---
    @staticmethod
    def build_parser():
        parser = argparse.ArgumentParser(description="Bibliothèque : documents, vidéos, texte et code")
        parser.add_argument("dossier", nargs="?", default=os.environ.get("BIBLIO_DOCS") or None,
                            help="dossier courant à proposer sur la page d'accueil, en plus des chemins BIBLIO_DISKS du .env")
        parser.add_argument("-p", "--port", type=int, default=config.PORT)
        parser.add_argument("-r", "--readonly", action="store_true", help="désactive l'édition")
        parser.add_argument("-e", "--env", help="fichier .env : BIBLIO_TOKEN, BIBLIO_PASSWORD (défaut : .env à côté de server.py)")
        parser.add_argument("-j", "--pdfjs", help="dossier contenant legacy/web/viewer.html (pdf.js)")
        parser.add_argument("--reset-index", action="store_true", help="supprime le fichier d'index des catégories : il est recréé au démarrage")
        return parser

    def configure(self):
        parser = self.build_parser()
        self.args = parser.parse_args()
        root = None
        if self.args.dossier:
            root = Path(self.args.dossier).expanduser().resolve()
            if not root.is_dir():
                parser.error(f"dossier introuvable : {root}")
        try:
            config.load(root, self.args.port, self.args.readonly, self.args.env, self.args.pdfjs)
        except config.ConfigError as e:
            parser.error(str(e))

    # --- messages de démarrage ---
    @staticmethod
    def print_status():
        print("Bibliothèque" + (" (lecture seule)" if config.READONLY else "") + " : dossiers d'entrée proposés sur la page d'accueil")
        for m in config.library.mounts:
            flags = (" [dossier courant]" if m.launch else "") + ("" if m.available else " [introuvable]")
            print(f"  - {m.name} : {m.path}{flags}")
        print(f"Configuration : {config.ENV_PATH}")
        if config.READONLY:
            pass
        elif config.PASSWORD:
            print("Suppression et envoi de fichiers : activés (mot de passe du .env).")
            print("Taille maximale par fichier envoyé : " + (fmt_size(config.MAX_UPLOAD) if config.MAX_UPLOAD else "illimitée") + ".")
            rules = uploads.describe_policy()
            if rules:
                print("Envoi de fichiers — " + rules + ".")
            for warning in uploads.policy_warnings():
                print(warning)
        else:
            print("Suppression et envoi de fichiers : désactivés (définis BIBLIO_PASSWORD dans le .env).")
        if config.DASH_PASSWORD:
            print(f"Tableau de bord : activé (/dashboard), {len(monitor.blocklist)} appareil(s) bloqué(s).")
        else:
            print("Tableau de bord : désactivé (définis BIBLIO_DASHBOARD_PASSWORD ou BIBLIO_PASSWORD dans le .env).")
        warning = config.env.permissions_warning()
        if warning:
            print(warning)
        if not config.BUNDLE.is_file():
            print(f"Attention : {config.BUNDLE.name} introuvable à côté de server.py, la lecture et l'édition de texte ne fonctionneront pas.")
        missing = [name for name in config.VENDOR_FILES if not (config.VENDOR_DIR / name).is_file()]
        if missing:
            print(f"Attention : {', '.join(missing)} introuvable dans vendor/ : "
                  "les diagrammes Mermaid et la coloration du code de l'aperçu Markdown ne seront pas disponibles (voir vendor/README.md).")
        if not config.FFMPEG:
            print(f"ffmpeg introuvable : pas de miniatures ni de durées pour les vidéos ({ffmpeg_hint()}).")
        elif not config.FFPROBE:
            print("ffprobe introuvable (livré avec ffmpeg) : pas de durées pour les vidéos. Réglage possible : BIBLIO_FFPROBE dans le .env.")
        if config.PDFJS_DIR is None:
            print("pdf.js introuvable : les PDF s'ouvriront avec le lecteur du navigateur (voir l'option --pdfjs).")

    @staticmethod
    def print_links():
        print(f"Local   : http://localhost:{config.PORT}/?token={config.TOKEN}")
        for ip in lan_ips():
            print(f"Réseau  : http://{ip}:{config.PORT}/?token={config.TOKEN}")
        print("Garde ce lien privé : il donne accès aux fichiers" + ("." if config.READONLY else " et permet de les modifier."))
        print("Ctrl+C pour arrêter.")

    # --- exécution ---
    @staticmethod
    def reset_index():
        """Supprime le fichier d'index des catégories (index.json) : `index.start()` le recrée aussitôt par un parcours complet."""
        try:
            config.INDEX_PATH.unlink(missing_ok=True)
            print(f"Index des catégories réinitialisé : {config.INDEX_PATH} sera recréé.")
        except OSError as e:
            print(f"Attention : index des catégories non supprimé ({e}).")

    @staticmethod
    def _on_sigterm(signum, frame):
        raise SystemExit(0)     # kill / arrêt du système : passe par le « finally » qui enregistre l'historique

    def run(self):
        self.configure()
        monitor.start()
        playback.start()
        if self.args.reset_index:
            self.reset_index()
        index.start()                    # charge l'index JSON des fichiers ; le crée (en arrière-plan) seulement s'il n'existe pas encore
        signal.signal(signal.SIGTERM, self._on_sigterm)
        self.print_status()
        leftovers = uploads.sweep_orphans()      # temporaires d'un envoi interrompu par un arrêt brutal
        if leftovers:
            print(f"Nettoyage : {leftovers} fichier(s) temporaire(s) d'envois interrompus supprimé(s).")
        self.server = BiblioServer(("0.0.0.0", config.PORT), FileHandler)
        self.print_links()
        try:
            self.server.serve_forever()
        except KeyboardInterrupt:
            print("\nArrêt.")
        finally:
            monitor.stop()
            playback.stop()


def main():
    Application().run()
