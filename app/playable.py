"""Une vidéo n'est proposée au lecteur que si elle est réellement lisible : le fichier existe, il est accessible, il n'est pas vide et son contenu
correspond à ce que son extension annonce (un fichier texte renommé en .mp4, un téléchargement abandonné rempli de zéros ou tronqué sont écartés).

Le contrôle est celui de l'ouverture du fichier (quelques octets en tête), pas un décodage : il ne dit pas que le navigateur saura lire le codec,
seulement que ce n'est ni un fichier absent, ni illisible, ni autre chose qu'une vidéo. Il est rapide : l'existence et les droits sont revérifiés à chaque
appel (un disque débranché ou un droit retiré se voit aussitôt), tandis que l'examen du contenu est mémorisé par (chemin, taille, date de modification)."""

import os
import stat

from app.filesystem import _TS_HEAD, has_mpegts_signature, kind_of

MISSING = "missing"          # n'existe plus (supprimé, déplacé, raccourci cassé, disque débranché)
UNREADABLE = "unreadable"    # existe mais ne peut pas être lu (droits, erreur du disque ou du réseau)
EMPTY = "empty"              # taille nulle
INVALID = "invalid"          # n'est pas une vidéo : contenu étranger à l'extension, rempli de zéros, tronqué

PROBLEMS = {
    MISSING: "Le fichier n'existe plus (supprimé, déplacé ou disque débranché).",
    UNREADABLE: "Le fichier est illisible (droits d'accès ou erreur du disque).",
    EMPTY: "Le fichier est vide.",
    INVALID: "Le fichier n'est pas une vidéo valide (contenu étranger ou endommagé).",
}

_MP4_BOXES = {b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"pnot", b"styp", b"sidx", b"junk", b"uuid", b"pdin", b"prfl"}
_MP4_EXT = {".mp4", ".m4v", ".mov", ".3gp", ".3g2", ".f4v"}
_EBML = b"\x1a\x45\xdf\xa3"                                    # Matroska et WebM
_ASF = bytes.fromhex("3026b2758e66cf11")                       # WMV, ASF
_cache = {}                                                    # (chemin, taille, date) -> None | INVALID


def _looks_like_video(ext, head):
    """Le début du fichier est-il compatible avec l'extension ? Extension sans signature connue : oui (on ne rejette que ce qu'on sait reconnaître)."""
    if ext in _MP4_EXT:
        return head[4:8] in _MP4_BOXES
    if ext in (".mkv", ".webm"):
        return head.startswith(_EBML)
    if ext == ".avi":
        return head[:4] == b"RIFF" and head[8:11] == b"AVI"
    if ext == ".divx":                                         # un .divx est le plus souvent un AVI, parfois un autre conteneur
        return (head[:4] == b"RIFF" and head[8:11] == b"AVI") or head.startswith(_EBML) or head[4:8] in _MP4_BOXES
    if ext == ".ogv":
        return head.startswith(b"OggS")
    if ext == ".flv":
        return head.startswith(b"FLV")
    if ext in (".wmv", ".asf"):
        return head.startswith(_ASF)
    if ext in (".mpg", ".mpeg", ".mpe", ".vob"):               # flux de programme MPEG (préfixe 00 00 01 quelque part en tête) ou, plus rarement, MPEG-TS
        return b"\x00\x00\x01" in head[:2048] or has_mpegts_signature(head)
    if ext in (".m2ts", ".ts"):
        return has_mpegts_signature(head)
    return True


def video_problem(path):
    """None si la vidéo est lisible, sinon le motif : MISSING, UNREADABLE, EMPTY ou INVALID."""
    try:
        st = os.stat(path)                                     # suit les liens symboliques : un raccourci cassé est « absent »
    except FileNotFoundError:
        return MISSING
    except NotADirectoryError:
        return MISSING
    except OSError:
        return UNREADABLE
    if not stat.S_ISREG(st.st_mode):
        return INVALID
    if st.st_size == 0:
        return EMPTY
    if not os.access(path, os.R_OK):
        return UNREADABLE
    key = (str(path), st.st_size, st.st_mtime_ns)
    if key in _cache:
        return _cache[key]
    try:
        with open(path, "rb") as f:
            head = f.read(_TS_HEAD)
    except OSError:
        return UNREADABLE                                      # non mémorisé : un droit ou un disque peut revenir
    verdict = None if head and any(head) and _looks_like_video(os.path.splitext(str(path))[1].lower(), head) else INVALID
    if len(_cache) > 8192:
        _cache.clear()
    _cache[key] = verdict
    return verdict


def is_playable(path):
    return video_problem(path) is None


def playable_videos(files):
    """Les fichiers vidéo (au sens de `kind_of`) de `files` qui sont lisibles, dans le même ordre."""
    return [f for f in files if kind_of(f) == "video" and video_problem(f) is None]
