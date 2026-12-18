"""Accès au dossier servi : chemins sûrs, listage, lecture de texte, type des fichiers."""

import mimetypes
import os

from app import config
from app.config import MAX_TEXT
from app.filetypes import (AMBIGUOUS_VIDEO_EXT, AUDIO_EXT, BINARY_EXT, CODE_EXT, DOCUMENT_EXT, EXTRA_MIME, IMAGE_EXT, MPEGTS_MIME,
                           TEXT_EXT, TYPESCRIPT_MIME, VIDEO_EXT, WEB_EXT)
from app.utils import natural_key


def rel_of(p):
    """Chemin de `p` relatif au dossier d'entrée actif, avec des « / ». Appelé plusieurs fois par fichier à chaque affichage de liste : un découpage
    de chaîne, 10 fois plus rapide que `Path.relative_to`. Tout cas qui n'est pas le cas simple (autre casse sous Windows, `p` hors du dossier,
    `p` égal au dossier) passe par `relative_to`, qui garde son comportement et ses erreurs."""
    root = str(config.library.root)
    prefix = root if root.endswith(os.sep) else root + os.sep
    s = str(p)
    if s.startswith(prefix) and len(s) > len(prefix):
        rel = s[len(prefix):]
        return rel.replace(os.sep, "/") if os.sep != "/" else rel
    return p.relative_to(config.library.root).as_posix()


def playback_key(p):
    """Clé de la position de lecture d'un fichier : le chemin relatif, préfixé par le dossier d'entrée sauf pour celui par défaut
    (les positions déjà enregistrées, sans préfixe, restent valables). Deux disques ayant un même chemin relatif ne se mélangent plus."""
    rel = rel_of(p)
    return rel if config.library.root_id == config.library.default.id else f"{config.library.root_id}:{rel}"


# MPEG-TS : paquets de 188 octets, chacun commençant par l'octet de synchronisation 0x47. Variantes : 192 octets (M2TS / Blu-ray : 4 octets
# d'horodatage AVANT chaque paquet) et 204 octets (16 octets de correction d'erreurs APRÈS). On exige 0x47 à intervalle régulier sur
# plusieurs paquets consécutifs : un fichier TypeScript (texte) ne l'a pratiquement jamais.
_TS_PACKETS = ((188, 0), (192, 4), (204, 0))      # (taille d'un paquet, position du premier octet de synchronisation)
_TS_CHECKED = 5                                   # paquets vérifiés au plus
_TS_MIN = 3                                       # paquets consécutifs à retrouver au minimum
_TS_HEAD = 4 + _TS_CHECKED * 204                  # octets lus en tête de fichier
_mpegts_cache = {}


def has_mpegts_signature(head):
    """Vrai si ces premiers octets de fichier suivent la structure MPEG-TS (0x47 tous les 188, 192 ou 204 octets)."""
    for size, start in _TS_PACKETS:
        hits = 0
        for k in range(_TS_CHECKED):
            at = start + k * size
            if at >= len(head):
                break
            if head[at] != 0x47:
                hits = 0
                break
            hits += 1
        if hits >= _TS_MIN:
            return True
    return False


def is_mpegts(p):
    """Vrai si le fichier est une vidéo MPEG Transport Stream, d'après son CONTENU (et non son extension « .ts »).
    Résultat mémorisé par (chemin, taille, date de modification) : la lecture ne se refait que si le fichier change."""
    try:
        st = p.stat()
        key = (str(p), st.st_size, st.st_mtime_ns)
        hit = _mpegts_cache.get(key)
        if hit is None:
            with open(p, "rb") as f:
                hit = has_mpegts_signature(f.read(_TS_HEAD))
            if len(_mpegts_cache) > 4096:
                _mpegts_cache.clear()
            _mpegts_cache[key] = hit
        return hit
    except OSError:
        return False


def kind_of(p):
    ext = p.suffix.lower()
    if ext in AMBIGUOUS_VIDEO_EXT:                   # « .ts » : vidéo MPEG-TS ou code TypeScript, le contenu décide
        return "video" if is_mpegts(p) else "text"
    if ext in WEB_EXT:
        return "web"
    if ext in IMAGE_EXT:
        return "image"
    if ext == ".pdf":
        return "pdf"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in BINARY_EXT:
        return "binary"
    return "text"


def card_kind(p):
    """Type pour le menu : un fichier d'extension inconnue est testé (octets nuls)."""
    kind = kind_of(p)
    if kind == "text" and p.suffix.lower() not in CODE_EXT | TEXT_EXT and is_binary_file(p):
        return "binary"
    return kind


# Catégories de la barre latérale (clé -> libellé dans app/views/layout.py). Une seule règle de classement pour toute l'application.
CATEGORIES = ("docs", "images", "videos", "music", "other")


def category_of(p):
    """Catégorie de la barre latérale d'un fichier : « docs », « images », « videos », « music » ou « other ».
    Part de `kind_of` (donc du même verdict que les lecteurs, y compris « .ts » tranché d'après le contenu) ; les formats bureautiques,
    que `kind_of` range avec les binaires ou le texte, sont reconnus par DOCUMENT_EXT. Chaque fichier a exactement une catégorie."""
    kind = kind_of(p)
    ext = p.suffix.lower()
    if kind == "video":
        return "videos"
    if kind == "audio":
        return "music"
    if kind == "image":
        return "images"
    if kind == "web":                                # .svg est une image vectorielle ; .html / .htm / .xhtml, une page à lire
        return "images" if ext == ".svg" else "docs"
    if kind == "pdf" or ext in DOCUMENT_EXT:
        return "docs"
    return "other"


def list_dir(current):
    try:
        entries = sorted(current.iterdir(), key=natural_key)
    except (PermissionError, OSError):
        return None, None
    if current == config.library.current.path:                     # la corbeille du dossier d'entrée n'est pas un dossier comme les autres
        entries = [p for p in entries if p.name != config.TRASH_DIR]
    folders = [p for p in entries if p.is_dir()]  # is_dir() suit les liens symboliques
    files = [p for p in entries if p.is_file() and not config.paths.is_env_file(p)]
    return folders, files


def load_text(p):
    """-> (texte, encodage, crlf, erreur) ; erreur : None | 'big' | 'binary'."""
    try:
        raw = p.read_bytes()
    except OSError:
        return None, "utf-8", False, "io"
    if len(raw) > MAX_TEXT:
        return None, "utf-8", False, "big"
    if b"\x00" in raw[:8192]:
        return None, "utf-8", False, "binary"
    try:
        text = raw.decode("utf-8-sig")
        enc = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
    except UnicodeDecodeError:
        text, enc = raw.decode("latin-1"), "latin-1"
    crlf = "\r\n" in text
    if crlf:
        text = text.replace("\r\n", "\n")
    return text, enc, crlf, None


def is_binary_file(p):
    try:
        with open(p, "rb") as f:
            return b"\x00" in f.read(8192)
    except OSError:
        return True


def guess_mime(p):
    ext = p.suffix.lower()
    if ext in AMBIGUOUS_VIDEO_EXT:
        mime = MPEGTS_MIME if is_mpegts(p) else TYPESCRIPT_MIME
    elif ext in EXTRA_MIME:
        mime = EXTRA_MIME[ext]
    else:
        mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    if mime.startswith("text/") or mime in ("application/json", "application/javascript", "image/svg+xml"):
        if "charset" not in mime:
            mime += "; charset=utf-8" if mime.startswith("text/") or mime == "application/json" else ""
    return mime
