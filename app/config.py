"""Configuration et sécurité de biblio : tout est centralisé ici.

Ce module regroupe :
  - les emplacements, réglages et limites du serveur ;
  - la lecture du fichier .env (jeton d'accès, mots de passe) et le chargement de la configuration au démarrage ;
  - la sécurité : jeton d'accès, mots de passe (anti force brute), jetons d'envoi, sessions déverrouillées,
    et le contrôle d'accès aux fichiers (chemins sûrs, .env et programme protégés, noms valides).

Les autres modules font simplement `from app import config` puis utilisent `config.X` (jamais
`from app.config import X` pour une valeur modifiable à l'exécution : cela figerait sa valeur au chargement).
`config.load()` renseigne les valeurs au démarrage. Les comportements sont portés par des classes, chacune
avec une instance prête à l'emploi : `env` (EnvFile), `passwords` (PasswordGuard), `tickets` (TicketStore),
`sessions` (SessionStore) et `paths` (PathGuard). Ce module n'importe que `app.utils` (sans dépendance).
"""

import hashlib
import hmac
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from app.utils import atomic_write

# =====================================================================================================
# Emplacements
# =====================================================================================================
HERE = Path(__file__).resolve().parent.parent   # racine du projet (dossier de server.py)
BUNDLE = HERE / "editor.bundle.js"              # éditeur de texte (bundle JavaScript)
VENDOR_DIR = HERE / "vendor"                    # bibliothèques tierces du lecteur Markdown (Mermaid, highlight.js), servies sur /static/vendor/
VENDOR_FILES = ("mermaid.min.js", "highlight.min.js")
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "biblio"   # miniatures, tags audio
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "biblio"
BLOCKLIST_PATH = CONFIG_DIR / "blocked_devices.json"   # appareils bloqués (tableau de bord)
HISTORY_PATH = CONFIG_DIR / "history.json"             # historique d'activité (tableau de bord)
PLAYBACK_PATH = CONFIG_DIR / "playback.json"           # dernière position de lecture de chaque appareil
INDEX_PATH = CONFIG_DIR / "index.json"                 # index des fichiers détectés dans les dossiers d'entrée (voir app/catalog.py)

# =====================================================================================================
# Renseignés au démarrage par load()
# =====================================================================================================
# Dossier d'entrée par défaut (voir `library`, plus bas : le dossier réellement servi dépend du navigateur).
ROOT = Path.cwd().resolve()
ROOT_ID = ""
PORT = int(os.environ.get("BIBLIO_PORT", "8088"))
READONLY = False
TOKEN = ""
PASSWORD = ""        # BIBLIO_PASSWORD (.env) : vide = suppression, renommage et envoi désactivés (aucun déverrouillage possible)
DASH_PASSWORD = ""   # BIBLIO_DASHBOARD_PASSWORD (.env), à défaut BIBLIO_PASSWORD : vide = tableau de bord désactivé
ENV_PATH = None      # fichier .env (jeton, mot de passe)
PDFJS_DIR = None     # dossier contenant legacy/web/viewer.html (pdf.js), s'il est trouvé
TRASH = True         # BIBLIO_TRASH (.env) : « 1 » (défaut) = la suppression déplace vers la corbeille ; « 0 » = suppression définitive
TRASH_DAYS = 0       # BIBLIO_TRASH_DAYS (.env) : jours de conservation avant vidage automatique (0 = jamais)
DEFAULT_INDEX_DEPTH = 3
INDEX_DEPTH = DEFAULT_INDEX_DEPTH   # BIBLIO_INDEX_DEPTH (.env) : niveaux de sous-dossiers parcourus par la mise à jour des fichiers (0 = la racine seule)
TRASH_DIR = ".corbeille"   # dossier caché, à la racine de chaque dossier d'entrée, qui contient la corbeille de ce dossier
UPLOAD_ALLOWED = ""      # BIBLIO_UPLOAD_ALLOWED (.env) : types acceptés (catégories ou extensions) ; vide = tous, sauf ceux refusés
UPLOAD_BLOCKED = None    # BIBLIO_UPLOAD_BLOCKED (.env) : types refusés ; None = liste par défaut (voir app/uploads.py), « none » = aucun
DISKS = []           # BIBLIO_DISKS=chemin=Nom;chemin=Nom (au moins un chemin, ou un dossier passé en argument)

# =====================================================================================================
# Limites
# =====================================================================================================
MAX_TEXT = 2 * 1024 * 1024        # lecture / édition
MAX_SAVE = 5 * 1024 * 1024        # enregistrement
MAX_UPLOAD = 4096 * 1024 * 1024   # taille max d'un fichier envoyé (BIBLIO_MAX_UPLOAD_MB, 0 = illimité)
UPLOAD_CHUNK = 1024 * 1024
UPLOAD_MIN_FREE = 64 * 1024 * 1024    # espace disque à toujours laisser libre (marge minimale)
UPLOAD_FREE_RATIO = 0.02              # marge de sécurité proportionnelle à la taille du fichier (la plus grande des deux est retenue)
UPLOAD_IDLE_TIMEOUT = 120             # secondes sans recevoir un octet : l'envoi est abandonné et son temporaire supprimé
UPLOAD_CHECK_MAX_BODY = 1024 * 1024   # corps maximal d'un contrôle préalable (/upload-check)
UPLOAD_CHECK_MAX_FILES = 1000         # fichiers contrôlés par requête
DRAIN_MAX = 512 * 1024 * 1024         # corps d'une requête refusée que l'on accepte de lire et jeter

# Sécurité : essais de mot de passe, durée de validité des jetons d'envoi, cookies
MAX_FAILS = 5          # essais de mot de passe avant verrouillage
LOCK_SECONDS = 60
TICKET_TTL = 15 * 60   # durée de validité d'un jeton d'envoi (fenêtre glissante)
AUTH_COOKIE = "fl_auth"        # cookie d'accès (contient le jeton)
UNLOCK_COOKIE = "fl_unlock"    # cookie de session déverrouillée
ROOT_COOKIE = "fl_root"        # cookie du dossier d'entrée choisi sur la page d'accueil (identifiant d'un `Mount`)

# =====================================================================================================
# Outils externes
# =====================================================================================================
# Options de sous-processus : sous Windows, pas de fenêtre de console qui clignote à chaque appel de ffmpeg / ffprobe.
SUBPROCESS_FLAGS = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}


def _tool_dirs(windows=None):
    """Dossiers où chercher ffmpeg / ffprobe quand ils ne sont pas dans le PATH (installations courantes par système)."""
    dirs = [HERE / "ffmpeg" / "bin", HERE / "ffmpeg", HERE / "bin"]               # version « portable » posée à côté de server.py
    env_ = os.environ
    home = Path.home()
    if os.name == "nt" if windows is None else windows:
        local = Path(env_.get("LOCALAPPDATA") or home / "AppData" / "Local")
        dirs += [local / "Microsoft" / "WinGet" / "Links",                       # winget install Gyan.FFmpeg
                 Path(env_.get("ProgramData", r"C:\ProgramData")) / "chocolatey" / "bin",   # choco install ffmpeg
                 home / "scoop" / "shims", home / "scoop" / "apps" / "ffmpeg" / "current" / "bin",   # scoop install ffmpeg
                 Path(r"C:\ffmpeg\bin"), Path(env_.get("ProgramFiles", r"C:\Program Files")) / "ffmpeg" / "bin"]
        packages = local / "Microsoft" / "WinGet" / "Packages"
        try:
            dirs += sorted(packages.glob("*FFmpeg*/**/bin"))
        except OSError:
            pass
    else:
        dirs += [Path("/opt/homebrew/bin"), Path("/usr/local/bin"), Path("/usr/bin"), Path("/snap/bin")]
    return dirs


def find_tool(name, override=""):
    """Chemin de l'exécutable `name` (ffmpeg, ffprobe) ou None : réglage explicite (fichier ou dossier), PATH, puis dossiers usuels.
    ffprobe est aussi cherché à côté de ffmpeg (les deux sont livrés ensemble)."""
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_dir():
            candidate = candidate / name
        found = shutil.which(str(candidate)) or (str(candidate) if candidate.is_file() else None)
        if found:
            return found
    found = shutil.which(name)
    if found:
        return found
    exe = name + (".exe" if os.name == "nt" else "")
    for folder in _tool_dirs():
        try:
            if (folder / exe).is_file():
                return str(folder / exe)
        except OSError:
            continue
    return None


FFMPEG = find_tool("ffmpeg")
FFPROBE = find_tool("ffprobe")


# =====================================================================================================
# Fichier .env
# =====================================================================================================
class EnvFile:
    """Fichier .env (CLE=valeur) : jeton d'accès et mots de passe. Une variable d'environnement de même nom l'emporte."""

    def __init__(self, path=None):
        self.path = path            # Path, ou None tant que load() n'a pas été appelé
        self.values = {}

    def load(self, path):
        self.path = path
        self.values = self.read(path)

    @staticmethod
    def read(path):
        """Lit un fichier .env (CLE=valeur, # commentaires, « export », guillemets facultatifs)."""
        values = {}
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError:
            return values
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            if key:
                values[key] = val
        return values

    def get(self, key):
        """Variable d'environnement si définie, sinon valeur du .env, sinon chaîne vide."""
        return os.environ.get(key) or self.values.get(key) or ""

    def set(self, key, value):
        """Ajoute ou remplace CLE=valeur dans le fichier (écriture atomique, droits 0600)."""
        if self.path is None:
            raise OSError("aucun fichier .env défini")
        try:
            lines = self.path.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            lines = []
        pattern = re.compile(rf"\s*(export\s+)?{re.escape(key)}\s*=")
        for i, line in enumerate(lines):
            if pattern.match(line):
                lines[i] = f"{key}={value}"
                break
        else:
            lines.append(f"{key}={value}")
        atomic_write(self.path, "\n".join(lines) + "\n")
        self.values[key] = value

    def permissions_warning(self):
        """Message d'avertissement si le fichier est lisible par d'autres utilisateurs, sinon chaîne vide."""
        if self.path is None or os.name == "nt":              # Windows : pas de bits de droits Unix (les ACL gèrent l'accès), l'avertissement serait toujours faux
            return ""
        try:
            if self.path.stat().st_mode & 0o077:
                return f"Attention : {self.path.name} est lisible par d'autres utilisateurs (chmod 600 recommandé)."
        except OSError:
            pass
        return ""


env = EnvFile()


def _load_token():
    """Jeton d'accès : BIBLIO_TOKEN (environnement ou .env). Absent, il est créé et écrit dans le .env."""
    value = env.get("BIBLIO_TOKEN")
    if value:
        return value
    try:        # migration : ancien emplacement ~/.config/biblio/token
        value = (CONFIG_DIR / "token").read_text().strip()
    except (OSError, RuntimeError):
        value = ""
    value = value or secrets.token_urlsafe(12)
    try:
        env.set("BIBLIO_TOKEN", value)
    except OSError as e:
        print(f"Attention : impossible d'écrire {env.path} ({e.strerror}) : le jeton ne sera pas conservé.")
    return value


# =====================================================================================================
# Dossiers d'entrée : dossier courant (s'il est précisé) et chemins du .env
# =====================================================================================================
class ConfigError(ValueError):
    """Configuration invalide ou incomplète : le message est destiné à l'utilisateur."""


def parse_disks(text):
    """« /mnt/a=Disque A;/mnt/b=Disque B » -> [(chemin, nom), …]. Chaque chemin doit avoir un nom explicite."""
    disks = []
    for item in (text or "").split(";"):
        if not item.strip():
            continue
        path, sep, label = item.partition("=")
        path, label = path.strip(), label.strip()
        if not path or not sep or not label:
            raise ConfigError(f"BIBLIO_DISKS : « {item.strip()} » doit s'écrire chemin=Nom (par exemple /mnt/ext0=Disque externe).")
        disks.append((path, label))
    return disks


@dataclass(frozen=True)
class Mount:
    """Un dossier d'entrée de la bibliothèque : un chemin du .env, ou le dossier passé au lancement."""
    id: str            # identifiant stable (hachage du chemin) : cookie, clés de reprise de lecture
    name: str          # nom explicite affiché (« Disque externe »)
    path: Path         # chemin résolu
    shown: str         # chemin tel qu'il a été écrit dans le .env (affichage)
    launch: bool = False   # vrai pour le dossier courant (précisé au lancement)
    configured: bool = True    # faux pour le dossier courant qui ne figure pas dans BIBLIO_DISKS

    @property
    def available(self):
        return self.path.is_dir()


class Library:
    """Dossiers d'entrée disponibles et celui qui est actif pour la requête en cours (un par navigateur, via cookie).

    La sélection est propre à chaque fil d'exécution : chaque requête HTTP appelle `select()` en arrivant, puis tout le
    code qui parle de « la racine » lit `library.root` / `library.root_id`."""

    def __init__(self):
        self.mounts = []
        here = Path.cwd()
        self._default = Mount("", "Dossier courant", here, str(here))     # remplacé par build() au démarrage
        self._local = threading.local()

    @staticmethod
    def mount_id(path):
        return hashlib.sha1(str(path).encode()).hexdigest()[:8]

    def build(self, launch, disks):
        """Construit la liste : dossier courant (si précisé) puis chemins du .env. Plus d'un chemin identique ou nom en double : erreur."""
        mounts, seen_paths, seen_names = [], {}, {}
        launch_path = Path(launch).expanduser().resolve() if launch else None
        for raw, name in disks:
            path = Path(raw).expanduser().resolve()
            if path in seen_paths:
                raise ConfigError(f"BIBLIO_DISKS : « {raw} » et « {seen_paths[path]} » désignent le même dossier.")
            if name.casefold() in seen_names:
                raise ConfigError(f"BIBLIO_DISKS : le nom « {name} » est utilisé deux fois.")
            seen_paths[path], seen_names[name.casefold()] = raw, name
            mounts.append(Mount(self.mount_id(path), name, path, raw, launch=path == launch_path))
        if launch_path is not None and not any(m.launch for m in mounts):
            mounts.insert(0, Mount(self.mount_id(launch_path), "Dossier courant", launch_path, str(launch_path),
                                  launch=True, configured=False))
        if not mounts:
            raise ConfigError("Aucun dossier configuré : définis BIBLIO_DISKS dans le .env (chemin=Nom;chemin=Nom) "
                              "ou passe un dossier en argument.")
        self.mounts = mounts
        self._default = next((m for m in mounts if m.launch), mounts[0])

    @property
    def default(self):
        return self._default

    @property
    def launch(self):
        """Le dossier courant, s'il a été précisé au lancement (sinon None)."""
        return next((m for m in self.mounts if m.launch), None)

    def get(self, mount_id):
        return next((m for m in self.mounts if m.id == mount_id), None)

    def select(self, mount_id):
        """Active un dossier d'entrée pour le fil d'exécution courant (identifiant inconnu : celui par défaut)."""
        self._local.mount = self.get(mount_id) or self._default

    def use(self, mount):
        """Active un dossier d'entrée déjà choisi (objet `Mount`) pour le fil d'exécution courant."""
        self._local.mount = mount or self._default

    def pick(self, explicit="", referer="", cookie=""):
        """Dossier d'entrée d'une requête -> (Mount, problème).

        Ordre de priorité : paramètre `r` de l'adresse (explicite, propre à l'onglet) > `r` de la page d'origine (Referer : vignettes,
        sous-titres, appels fetch…) > cookie (dernier choix du navigateur, valable pour une adresse sans `r`) > dossier par défaut.
        Problème : None | "unknown" (`r` explicite inconnu) | "stale" (le cookie désigne un dossier qui n'existe plus : on ne retombe
        PAS en silence sur un autre arbre, dont les chemins relatifs ne correspondraient à rien)."""
        if explicit:
            mount = self.get(explicit)
            return (mount, None) if mount else (self._default, "unknown")
        if referer and self.get(referer):
            return self.get(referer), None
        if cookie:
            mount = self.get(cookie)
            return (mount, None) if mount else (self._default, "stale")
        return self._default, None

    @property
    def current(self):
        return getattr(self._local, "mount", None) or self._default

    @property
    def root(self):
        return self.current.path

    @property
    def root_id(self):
        return self.current.id

    def containing(self, path):
        """Dossier d'entrée le plus précis qui contient `path` (liens résolus), ou None."""
        target = os.path.realpath(path)
        best = None
        for m in self.mounts:
            base = os.path.realpath(m.path)
            try:
                inside = os.path.commonpath([target, base]) == base
            except ValueError:
                inside = False
            if inside and (best is None or len(str(m.path)) > len(str(best.path))):
                best = m
        return best


library = Library()


def find_pdfjs(cli=None):
    """Dossier contenant legacy/web/viewer.html (pdf.js) : option -j, BIBLIO_PDFJS, puis emplacements usuels."""
    candidates = [cli] if cli else []
    if os.environ.get("BIBLIO_PDFJS"):
        candidates.append(os.environ["BIBLIO_PDFJS"])
    candidates += [str(HERE), "/opt/pdf-library"]
    for c in candidates:
        d = Path(c).expanduser().resolve()
        if (d / "legacy" / "web" / "viewer.html").is_file():
            return d
    return None


def parse_flag(raw, default, name="option"):
    """Interrupteur du .env : 1 / true / oui / on / activé  ->  True ; 0 / false / non / off / désactivé  ->  False ; vide  ->  `default`."""
    value = (raw or "").strip().casefold()
    if not value:
        return default
    if value in ("1", "true", "yes", "oui", "on", "activé", "active", "activée"):
        return True
    if value in ("0", "false", "no", "non", "off", "désactivé", "desactive", "désactivée"):
        return False
    print(f"Attention : {name} = « {raw} » n'est pas reconnu (1 ou 0), valeur par défaut utilisée.")
    return default


def load(root, port, readonly=False, env_file=None, pdfjs=None):
    """Renseigne toute la configuration : dossier courant (ou None), port, .env, chemins, mots de passe, jeton, limites, pdf.js."""
    global ROOT, ROOT_ID, PORT, READONLY, TOKEN, PASSWORD, DASH_PASSWORD, ENV_PATH, PDFJS_DIR, DISKS, MAX_UPLOAD, TRASH, TRASH_DAYS, FFMPEG, FFPROBE, INDEX_DEPTH
    global UPLOAD_ALLOWED, UPLOAD_BLOCKED
    PORT = port
    READONLY = bool(readonly)
    ENV_PATH = Path(env_file or os.environ.get("BIBLIO_ENV") or HERE / ".env").expanduser().resolve()
    env.load(ENV_PATH)
    PASSWORD = env.get("BIBLIO_PASSWORD")
    DASH_PASSWORD = env.get("BIBLIO_DASHBOARD_PASSWORD") or PASSWORD
    DISKS = parse_disks(env.get("BIBLIO_DISKS"))
    library.build(root, DISKS)
    ROOT, ROOT_ID = library.default.path, library.default.id
    TOKEN = _load_token()
    try:
        MAX_UPLOAD = max(0, int(env.get("BIBLIO_MAX_UPLOAD_MB") or 4096)) * 1024 * 1024
    except ValueError:
        print("Attention : BIBLIO_MAX_UPLOAD_MB invalide, valeur par défaut (4096 Mo) utilisée.")
    UPLOAD_ALLOWED = env.get("BIBLIO_UPLOAD_ALLOWED").strip()
    UPLOAD_BLOCKED = env.get("BIBLIO_UPLOAD_BLOCKED").strip() or None
    TRASH = parse_flag(env.get("BIBLIO_TRASH"), True, "BIBLIO_TRASH")
    try:
        TRASH_DAYS = max(0, int(env.get("BIBLIO_TRASH_DAYS") or 0))
    except ValueError:
        TRASH_DAYS = 0
        print("Attention : BIBLIO_TRASH_DAYS invalide, la corbeille ne sera pas vidée automatiquement.")
    try:
        INDEX_DEPTH = max(0, int(env.get("BIBLIO_INDEX_DEPTH") or DEFAULT_INDEX_DEPTH))
    except ValueError:
        INDEX_DEPTH = DEFAULT_INDEX_DEPTH
        print(f"Attention : BIBLIO_INDEX_DEPTH invalide (nombre entier attendu), valeur par défaut ({DEFAULT_INDEX_DEPTH}) utilisée.")
    PDFJS_DIR = find_pdfjs(pdfjs)
    FFMPEG = find_tool("ffmpeg", env.get("BIBLIO_FFMPEG"))
    FFPROBE = find_tool("ffprobe", env.get("BIBLIO_FFPROBE") or (str(Path(FFMPEG).parent) if FFMPEG else ""))
    media_module = sys.modules.get("app.media")           # la bibliothèque de médias est créée à l'import : on lui donne les outils trouvés
    if media_module is not None:
        media_module.media.ffmpeg, media_module.media.ffprobe = FFMPEG, FFPROBE


# =====================================================================================================
# Sécurité : jeton d'accès, mots de passe, jetons d'envoi, sessions déverrouillées
# =====================================================================================================
def token_ok(given):
    """Vrai si `given` est le jeton d'accès (comparaison en temps constant)."""
    return bool(TOKEN) and bool(given) and hmac.compare_digest(given.encode("utf-8", "replace"), TOKEN.encode())


class PasswordGuard:
    """Vérification des mots de passe, avec verrouillage temporaire par adresse IP (anti force brute)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._fails = {}       # ip -> (essais, verrouillé jusqu'à)

    def check(self, ip, given, expected=None):
        """Vérifie un mot de passe (par défaut celui de BIBLIO_PASSWORD). -> (ok, message)"""
        expected = PASSWORD if expected is None else expected
        candidates = [e for e in ([expected] if isinstance(expected, str) else expected) if e]
        now = time.monotonic()
        with self._lock:
            count, until = self._fails.get(ip, (0, 0.0))
            if until > now:
                return False, f"Trop d'essais, réessaie dans {int(until - now) + 1} s."
            if until:                       # verrou expiré : on repart de zéro
                count = 0
            count += 1                      # l'essai est compté avant la vérification (essais parallèles)
            self._fails[ip] = (count, now + LOCK_SECONDS if count >= MAX_FAILS else 0.0)
        raw = given.encode("utf-8", "replace")
        ok = any([hmac.compare_digest(raw, e.encode("utf-8", "replace")) for e in candidates])
        if ok:
            with self._lock:
                self._fails.pop(ip, None)
            return True, ""
        time.sleep(0.5)                     # ralentit les essais successifs
        return False, "Mot de passe incorrect."

    @staticmethod
    def scopes(given):
        """Parties que ce mot de passe déverrouille : « files » (BIBLIO_PASSWORD) et/ou « dash » (tableau de bord)."""
        raw = given.encode("utf-8", "replace")
        return {scope for scope, pw in (("files", PASSWORD), ("dash", DASH_PASSWORD))
                if pw and hmac.compare_digest(raw, pw.encode("utf-8", "replace"))}


class TicketStore:
    """Jetons d'envoi à usage limité (obtenus avec le mot de passe, valables pour /upload uniquement)."""
    MAX_TICKETS = 50

    def __init__(self):
        self._lock = threading.Lock()
        self._expires = {}              # jeton -> expiration (monotonic)

    def issue(self):
        now = time.monotonic()
        with self._lock:
            for t in [t for t, exp in self._expires.items() if exp < now]:
                del self._expires[t]
            while len(self._expires) >= self.MAX_TICKETS:
                del self._expires[min(self._expires, key=lambda t: self._expires[t])]
            ticket = secrets.token_urlsafe(24)
            self._expires[ticket] = now + TICKET_TTL
        return ticket

    def use(self, ticket):
        """Vrai si le jeton est valide ; sa validité est alors prolongée."""
        now = time.monotonic()
        with self._lock:
            exp = self._expires.get(ticket)
            if exp is None or exp < now:
                self._expires.pop(ticket, None)
                return False
            self._expires[ticket] = now + TICKET_TTL
        return True


class SessionStore:
    """Sessions déverrouillées : identifiant -> parties déverrouillées. En mémoire : tout est verrouillé au redémarrage."""
    MAX_SESSIONS = 50

    def __init__(self):
        self._lock = threading.Lock()
        self._scopes = {}

    def scopes(self, sid):
        """Parties déverrouillées de cette session : "files" (renommage, suppression, envoi) et/ou "dash"."""
        if not sid:
            return set()
        with self._lock:
            return set(self._scopes.get(sid, ()))

    def has(self, sid, scope):
        return scope in self.scopes(sid)

    def grant(self, sid, scopes):
        """Ajoute des parties à la session (nouvelle session si `sid` est inconnu) -> identifiant de session."""
        with self._lock:
            if sid not in self._scopes:
                while len(self._scopes) >= self.MAX_SESSIONS:
                    del self._scopes[next(iter(self._scopes))]
                sid = secrets.token_urlsafe(24)
                self._scopes[sid] = set()
            self._scopes[sid] |= set(scopes)
        return sid

    def drop(self, sid):
        with self._lock:
            self._scopes.pop(sid, None)


# =====================================================================================================
# Sécurité : contrôle d'accès aux fichiers
# =====================================================================================================
class PathGuard:
    """Ce qu'on a le droit de lire, modifier ou nommer : chemins sous le dossier servi, .env et programme protégés."""

    @staticmethod
    def is_env_file(p):
        """Vrai si p est le .env (ou un lien vers lui) : il contient le jeton et le mot de passe."""
        if ENV_PATH is None:
            return False
        try:
            return p.samefile(ENV_PATH)
        except OSError:
            return False

    @staticmethod
    def is_env_path(p):
        """Vrai si p désigne l'emplacement du .env (comparaison sur le nom, même si le fichier n'existe pas)."""
        return ENV_PATH is not None and os.path.normcase(str(p)) == os.path.normcase(str(ENV_PATH))

    def resolve(self, rel, mount=None):
        """Chemin *logique* sous la racine du dossier d'entrée actif (ou de `mount`) : les liens symboliques ne sont pas résolus, de sorte
        qu'un raccourci vers un dossier se comporte comme un vrai dossier (même hors de ROOT).
        Seuls les « .. » et les chemins absolus sont neutralisés, de façon purement lexicale. None si interdit."""
        if "\x00" in rel:
            return None
        root = (mount or library.current).path
        p = Path(os.path.normpath(root / rel))
        try:
            p.relative_to(root)
        except ValueError:
            return None
        if self.is_env_file(p):
            return None
        if p.relative_to(root).parts[:1] == (TRASH_DIR,):      # la corbeille se lit et se vide par ses propres routes (app/trash.py)
            return None
        return p

    @staticmethod
    def holds_protected(folder):
        """Vrai si le dossier contient le .env ou le programme biblio lui-même (à ne jamais supprimer ni déplacer)."""
        try:
            f = os.path.realpath(folder)
            for target in (ENV_PATH, HERE):
                if target is not None and os.path.commonpath([f, os.path.realpath(target)]) == f:
                    return True
        except (ValueError, OSError):
            return True
        return False

    @staticmethod
    def valid_name(new):
        """Nom de fichier ou de dossier simple (sans chemin) et de longueur raisonnable."""
        return not (not new or new in (".", "..") or "/" in new or "\\" in new or "\x00" in new
                    or len(new.encode("utf-8")) > 255)

    @staticmethod
    def clean_upload_name(name):
        """Nom relatif envoyé par le navigateur (« dossier/sous/fichier.ext ») -> composants sûrs, ou None."""
        if not name or len(name) > 1024 or name.startswith("/"):
            return None
        parts = name.split("/")
        for c in parts:
            if c in ("", ".", "..") or "\\" in c or len(c.encode("utf-8", "replace")) > 200:
                return None
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in c):
                return None
        return parts


passwords = PasswordGuard()
tickets = TicketStore()
sessions = SessionStore()
paths = PathGuard()
