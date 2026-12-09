"""Prévalidation des envois : toutes les vérifications se font AVANT le transfert, côté serveur.

Deux routes s'appuient sur ce module (app/routes/upload.py) :
  - `/upload-check` : contrôle préalable d'un lot de fichiers (nom, type, taille, doublons, droits, espace disque, envois simultanés).
    Aucun octet du fichier n'a encore quitté le navigateur ;
  - `/upload` : refait exactement les mêmes contrôles (le dossier a pu changer entre-temps, et un client n'est jamais cru sur parole)
    avant de lire le moindre octet du corps de la requête.

Rien n'est publié tant que le fichier n'est pas entièrement reçu et vérifié : l'écriture se fait dans un fichier temporaire voisin, remplacé
d'un coup (jamais de fichier partiel visible). Les temporaires sont suivis dans un petit journal pour être retrouvés et supprimés après
un arrêt brutal du serveur (voir `sweep_orphans`).
"""

import errno
import json
import os
import re
import secrets
import shutil
import stat
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from app import config
from app.filetypes import (AMBIGUOUS_VIDEO_EXT, AUDIO_EXT, CODE_EXT, DOCUMENT_EXT, IMAGE_EXT, TEXT_EXT, VIDEO_EXT, WEB_EXT)
from app.utils import fmt_size

TMP_PREFIX = ".up-"
TMP_SUFFIX = ".fl-tmp"
_TMP_NAME = re.compile(r"^\.up-[0-9a-f]{12}\.fl-tmp$")

# Catégories utilisables dans BIBLIO_UPLOAD_ALLOWED / BIBLIO_UPLOAD_BLOCKED (en plus des extensions : « .pdf »).
ARCHIVE_EXT = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar"}
CATEGORIES = {
    "image": IMAGE_EXT, "video": VIDEO_EXT | AMBIGUOUS_VIDEO_EXT, "audio": AUDIO_EXT, "document": DOCUMENT_EXT,
    "text": TEXT_EXT, "code": CODE_EXT, "web": WEB_EXT, "archive": ARCHIVE_EXT,
}
NO_EXTENSION = "sans-extension"      # jeton : autorise (ou bloque) les fichiers sans extension (Makefile, LICENSE…)

# Fichiers qui se lancent d'un double-clic sous Windows : refusés par défaut (BIBLIO_UPLOAD_BLOCKED remplace cette liste ; « none » = aucune).
DEFAULT_BLOCKED = {".exe", ".com", ".scr", ".pif", ".bat", ".cmd", ".msi", ".msp", ".vbs", ".vbe", ".wsf", ".wsh", ".hta", ".cpl",
                   ".lnk", ".reg", ".ps1"}

_WIN_BAD_CHARS = set('<>:"|?*')
_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


@dataclass(frozen=True)
class Refusal:
    """Une vérification a échoué : message précis pour l'utilisateur, code HTTP et code interne."""
    message: str
    status: int = 400
    code: str = ""


@dataclass
class Plan:
    """Résultat d'une prévalidation réussie."""
    final: Path          # chemin logique du fichier
    dest: Path           # où écrire réellement (la cible, si `final` est un lien symbolique)
    exists: bool         # un fichier du même nom est déjà là (et l'envoi a l'autorisation de le remplacer)
    probe: Path          # plus proche dossier existant (sert au contrôle de l'espace disque)
    device: object       # identifiant du volume de `probe`
    missing: list        # dossiers à créer (du plus proche de la racine au plus profond)


# =====================================================================================================
# Types de fichiers
# =====================================================================================================
def _split_tokens(text):
    return [t.strip().casefold() for t in re.split(r"[,; \n]+", text or "") if t.strip()]


def parse_types(text):
    """« video, .pdf, sans-extension » -> (extensions, sans_extension, jetons inconnus)."""
    exts, noext, unknown = set(), False, []
    for token in _split_tokens(text):
        if token == NO_EXTENSION:
            noext = True
        elif token in CATEGORIES:
            exts |= CATEGORIES[token]
        elif re.fullmatch(r"\.[a-z0-9][a-z0-9_+-]*", token):       # une extension s'écrit avec son point : « videos » est une faute de frappe, pas « .videos »
            exts.add(token)
        else:
            unknown.append(token)
    return exts, noext, unknown


def policy():
    """Règles de type en vigueur -> (autorisées | None, sans_ext_autorisé, bloquées, sans_ext_bloqué). `None` : pas de liste blanche."""
    allowed_text = getattr(config, "UPLOAD_ALLOWED", "")
    blocked_text = getattr(config, "UPLOAD_BLOCKED", None)
    allowed, allowed_noext, _ = parse_types(allowed_text)
    allowed = allowed if (allowed or allowed_noext) else None
    if blocked_text is None:
        blocked, blocked_noext = set(DEFAULT_BLOCKED), False
    else:
        blocked, blocked_noext, _ = parse_types("" if blocked_text.strip().casefold() == "none" else blocked_text)
    return allowed, allowed_noext, blocked, blocked_noext


def policy_warnings():
    """Jetons inconnus dans le .env (affichés au démarrage : une faute de frappe ne doit pas passer inaperçue)."""
    out = []
    for key, text in (("BIBLIO_UPLOAD_ALLOWED", getattr(config, "UPLOAD_ALLOWED", "")), ("BIBLIO_UPLOAD_BLOCKED", getattr(config, "UPLOAD_BLOCKED", "") or "")):
        if text.strip().casefold() == "none":
            continue
        unknown = parse_types(text)[2]
        if unknown:
            out.append(f"Attention : {key} contient des valeurs inconnues ({', '.join(unknown)}) ; catégories : {', '.join(sorted(CATEGORIES))}, "
                       f"{NO_EXTENSION}, ou extensions comme .pdf.")
    return out


def describe_policy():
    allowed, allowed_noext, blocked, blocked_noext = policy()
    parts = []
    if allowed is not None:
        parts.append("types acceptés : " + ", ".join(sorted(allowed) + ([NO_EXTENSION] if allowed_noext else [])))
    if blocked or blocked_noext:
        parts.append("types refusés : " + ", ".join(sorted(blocked) + ([NO_EXTENSION] if blocked_noext else [])))
    return " ; ".join(parts)


def type_problem(name):
    """Refus (message) si le type du fichier n'est pas autorisé, sinon None. Seule la DERNIÈRE extension compte (« a.pdf.exe » = .exe)."""
    allowed, allowed_noext, blocked, blocked_noext = policy()
    ext = os.path.splitext(name.rstrip(" ."))[1].casefold()
    if not ext:
        if blocked_noext:
            return "Les fichiers sans extension sont refusés"
        if allowed is not None and not allowed_noext:
            return "Les fichiers sans extension ne sont pas acceptés"
        return None
    if ext in blocked:
        return f"Type de fichier refusé ({ext}) : les fichiers de ce type ne peuvent pas être envoyés"
    if allowed is not None and ext not in allowed:
        return f"Type de fichier non autorisé ({ext}) : seuls certains types sont acceptés par ce serveur"
    return None


# =====================================================================================================
# Noms
# =====================================================================================================
def name_problem(name, windows=None):
    """Message précis si le nom relatif (« dossier/fichier.ext ») est refusé, sinon None."""
    if not name:
        return "Nom de fichier vide"
    if len(name) > 1024:
        return "Nom de fichier trop long (1024 caractères maximum pour le chemin)"
    if name.startswith("/"):
        return "Nom de fichier invalide : un chemin absolu n'est pas permis"
    parts = config.paths.clean_upload_name(name)
    if parts is None:
        return "Nom de fichier invalide (composant vide, « . » ou « .. », barre oblique inverse, caractère de contrôle ou nom trop long)"
    if parts[0] == config.TRASH_DIR:
        return "Ce dossier est réservé à la corbeille"
    if any(p.endswith(TMP_SUFFIX) for p in parts):
        return f"L'extension {TMP_SUFFIX} est réservée aux fichiers temporaires du programme"
    if os.name == "nt" if windows is None else windows:
        for p in parts:
            if _WIN_BAD_CHARS & set(p):
                return f"Nom invalide pour Windows : « {p} » contient l'un des caractères < > : \" | ? *"
            if p != p.rstrip(" ."):
                return f"Nom invalide pour Windows : « {p} » ne peut pas se terminer par un point ou une espace"
            if p.split(".")[0].rstrip(" ").upper() in _WIN_RESERVED:
                return f"Nom réservé par Windows : « {p} »"
    return None


# =====================================================================================================
# Espace disque, envois en cours
# =====================================================================================================
def needed_space(size):
    """Octets à trouver libres pour recevoir `size` octets : la taille, plus une marge de sécurité (le plus grand de UPLOAD_MIN_FREE et 2 %)."""
    return size + max(config.UPLOAD_MIN_FREE, int(size * config.UPLOAD_FREE_RATIO))


def _same_fs_key(path):
    s = str(path)
    return os.path.normcase(s).casefold() if (os.name == "nt" or sys.platform == "darwin") else s


class UploadGuard:
    """Envois en cours : empêche deux envois vers le même fichier et réserve l'espace disque de chacun (concurrence)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._busy = {}          # clé du fichier -> jeton
        self._reserved = {}      # jeton -> (volume, octets)

    def busy(self, final):
        with self._lock:
            return _same_fs_key(final) in self._busy

    def reserved_on(self, device):
        with self._lock:
            return sum(n for dev, n in self._reserved.values() if dev == device)

    def begin(self, final, device, probe, size):
        """Réserve le fichier ET son espace de façon atomique. -> (jeton, None) ou (None, Refusal)."""
        key = _same_fs_key(final)
        need = needed_space(size)
        with self._lock:
            if key in self._busy:
                return None, Refusal("Un envoi vers ce même fichier est déjà en cours", 409, "busy")
            free = _free_space(probe)
            if free is not None:
                free -= sum(n for dev, n in self._reserved.values() if dev == device)
                if need > free:
                    return None, Refusal(_space_message(size, need, max(free, 0)), 507, "space")
            token = secrets.token_hex(8)
            self._busy[key] = token
            self._reserved[token] = (device, size)
            return token, None

    def end(self, final, token):
        with self._lock:
            self._reserved.pop(token, None)
            key = _same_fs_key(final)
            if self._busy.get(key) == token:
                del self._busy[key]


guard = UploadGuard()


def _free_space(path):
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


def _space_message(size, need, free):
    return (f"Espace disque insuffisant : {fmt_size(size)} à envoyer, {fmt_size(need)} nécessaires avec la marge de sécurité, "
            f"{fmt_size(free)} disponibles")


# =====================================================================================================
# Prévalidation
# =====================================================================================================
class Batch:
    """Contexte d'un contrôle préalable portant sur plusieurs fichiers : l'espace et les noms sont comptés pour le lot entier."""

    def __init__(self):
        self.planned = {}        # volume -> octets déjà promis aux fichiers précédents du lot
        self.seen = set()        # fichiers déjà prévus dans le lot
        self.dirs = {}           # dossier -> Refusal | None (droits déjà vérifiés)


def _writable(folder, batch):
    """Droit d'écriture réel sur un dossier existant : drapeaux du système PUIS essai de création (os.access ne dit pas tout, surtout sous Windows)."""
    cache = batch.dirs if batch is not None else {}
    key = str(folder)
    if key in cache:
        return cache[key]
    problem = None
    if not os.access(folder, os.W_OK | os.X_OK):
        problem = Refusal("Écriture refusée dans le dossier de destination (permissions insuffisantes)", 403, "perm")
    else:
        probe = folder / f"{TMP_PREFIX}{secrets.token_hex(6)}{TMP_SUFFIX}"
        try:
            fd = os.open(probe, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
            os.close(fd)
        except OSError as e:
            problem = _os_refusal(e, "Le dossier de destination n'est pas utilisable en écriture")
        finally:
            try:
                os.unlink(probe)
            except OSError:
                pass
    cache[key] = problem
    return problem


def _os_refusal(e, prefix=""):
    """Erreur système -> refus lisible."""
    if e.errno in (errno.EACCES, errno.EPERM):
        text, status = "permissions insuffisantes", 403
    elif e.errno == errno.EROFS:
        text, status = "système de fichiers en lecture seule", 403
    elif e.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
        text, status = "espace disque ou quota insuffisant", 507
    elif e.errno == errno.ENAMETOOLONG:
        text, status = "nom trop long pour ce système de fichiers", 400
    else:
        text, status = e.strerror or "erreur inconnue", 500
    return Refusal(f"{prefix} ({text})" if prefix else text[:1].upper() + text[1:], status, "os")


def inspect(dest_rel, name, size, overwrite, batch=None):
    """Toutes les vérifications d'un fichier, sans rien écrire (hors essai de création supprimé aussitôt). -> (Plan, None) ou (None, Refusal)."""
    # 1. Nom et type
    problem = name_problem(name)
    if problem:
        return None, Refusal(problem, 400, "name")
    parts = config.paths.clean_upload_name(name)
    problem = type_problem(parts[-1])
    if problem:
        return None, Refusal(problem, 415, "type")

    # 2. Taille
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        return None, Refusal("Taille du fichier invalide", 400, "size")
    if config.MAX_UPLOAD and size > config.MAX_UPLOAD:
        shown, limit = fmt_size(size), fmt_size(config.MAX_UPLOAD)
        if shown == limit:                                       # quelques octets de trop : l'arrondi donnerait « 1,0 Mo, maximum 1,0 Mo »
            shown, limit = f"{size} o", f"{config.MAX_UPLOAD} o"
        return None, Refusal(f"Fichier trop volumineux ({shown}, maximum {limit})", 413, "size")

    # 3. Destination
    folder = config.paths.resolve(dest_rel)
    if folder is None:
        return None, Refusal("Dossier non autorisé", 403, "path")
    if not folder.is_dir():
        return None, Refusal("Dossier de destination introuvable", 404, "dest")
    final = Path(os.path.normpath(folder.joinpath(*parts)))
    try:
        final.relative_to(config.library.root)
    except ValueError:
        return None, Refusal("Chemin non autorisé", 403, "path")
    if config.paths.is_env_file(final) or config.paths.is_env_path(final):
        return None, Refusal("Chemin non autorisé", 403, "path")

    # 4. Doublons et écrasement (y compris dans le lot, et dossiers intermédiaires qui seraient en fait des fichiers)
    cursor, missing = folder, []
    for part in parts[:-1]:
        cursor = cursor / part
        if os.path.lexists(cursor):
            if not cursor.is_dir():
                return None, Refusal(f"« {part} » existe déjà et n'est pas un dossier", 409, "exists")
        else:
            missing.append(cursor)
    exists = os.path.lexists(final)
    if exists and final.is_dir():
        return None, Refusal("Un dossier porte déjà ce nom", 409, "exists")
    if exists and not overwrite:
        return None, Refusal("Déjà présent dans la destination (coche « Remplacer » pour l'écraser)", 409, "exists")
    dest = final
    if exists:
        if final.is_symlink():
            if not os.path.exists(final):
                return None, Refusal("Le fichier existant est un lien symbolique cassé : il ne peut pas être remplacé", 409, "exists")
            dest = Path(os.path.realpath(final))
        if not stat.S_ISREG(os.stat(dest).st_mode):
            return None, Refusal("Le fichier existant n'est pas un fichier ordinaire : il ne peut pas être remplacé", 409, "exists")
        if not os.access(dest, os.W_OK):
            return None, Refusal("Le fichier existant est protégé en écriture : il ne peut pas être remplacé", 403, "perm")
    if batch is not None:
        key = _same_fs_key(final)
        if key in batch.seen:
            return None, Refusal("Doublon dans cette série d'envois : un autre fichier a la même destination", 409, "dup")
    if guard.busy(final):
        return None, Refusal("Un envoi vers ce même fichier est déjà en cours", 409, "busy")

    # 5. Accessibilité : plus proche dossier existant de la destination (celui du fichier remplacé, s'il existe)
    probe = dest.parent if exists else (missing[0].parent if missing else folder)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    problem = _writable(probe, batch)
    if problem:
        return None, problem

    # 6. Espace disque : taille + marge, volume partagé avec les envois en cours et les fichiers précédents du lot
    try:
        device = os.stat(probe).st_dev
    except OSError:
        device = None
    free = _free_space(probe)
    if free is not None:
        free -= guard.reserved_on(device) + (batch.planned.get(device, 0) if batch is not None else 0)
        need = needed_space(size)
        if need > free:
            return None, Refusal(_space_message(size, need, max(free, 0)), 507, "space")

    if batch is not None:
        batch.seen.add(_same_fs_key(final))
        batch.planned[device] = batch.planned.get(device, 0) + size
    return Plan(final, dest, exists, probe, device, missing), None


# =====================================================================================================
# Fichiers temporaires : journal des envois en cours, nettoyage après un arrêt brutal
# =====================================================================================================
def journal_dir():
    return config.CONFIG_DIR / "uploads"


def journal_add(tmp):
    """Note le temporaire d'un envoi qui démarre -> chemin du journal (ou None : il est facultatif, l'envoi ne dépend pas de lui)."""
    try:
        folder = journal_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{secrets.token_hex(8)}.json"
        path.write_text(json.dumps({"tmp": str(tmp)}), encoding="utf-8")
        return path
    except OSError:
        return None


def journal_remove(path):
    if path is not None:
        try:
            path.unlink()
        except OSError:
            pass


def sweep_orphans():
    """Au démarrage : supprime les temporaires d'envois interrompus par un arrêt brutal du serveur. -> nombre de fichiers supprimés.
    Seuls les fichiers nommés par le journal ET au nom d'un temporaire de biblio sont touchés."""
    removed = 0
    try:
        entries = list(journal_dir().glob("*.json"))
    except OSError:
        return 0
    for entry in entries:
        try:
            tmp = Path(json.loads(entry.read_text(encoding="utf-8"))["tmp"])
            if _TMP_NAME.match(tmp.name) and tmp.is_file():
                tmp.unlink()
                removed += 1
        except (OSError, ValueError, KeyError, TypeError):
            pass
        journal_remove(entry)
    return removed


def remove_empty_dirs(created):
    """Retire les dossiers créés pour un envoi qui a échoué (du plus profond au plus proche de la racine), seulement s'ils sont vides."""
    for folder in reversed(created):
        try:
            os.rmdir(folder)
        except OSError:
            break
