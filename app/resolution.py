"""Résolutions vidéo : classement en paliers (144p à 2160p) et recherche des versions d'un même fichier dans son dossier.

Une version n'est proposée que si elle existe réellement : même titre (une fois retirées les mentions de résolution du nom : « (360P) », « _720p »,
« 4K »…), même durée, et une résolution mesurée dans le fichier lui-même (ffprobe), jamais déduite du seul nom."""

import math
import re

# (hauteur, libellé) : les paliers proposés par les lecteurs en ligne
TIERS = ((144, "144p"), (240, "240p"), (360, "360p"), (480, "480p"), (720, "720p (HD)"),
         (1080, "1080p (Full HD)"), (1440, "1440p (2K)"), (2160, "2160p (4K)"))
TIER_TOLERANCE = 1.07           # une vidéo de 1088 lignes est du 1080p ; 608 lignes n'est aucun palier : son libellé reste « 608p »
MAX_VARIANTS = 12
DURATION_TOLERANCE = (2.0, 0.01)    # secondes, ou 1 % de la durée : deux versions du même film ne diffèrent pas davantage

_TOKEN = r"(?<![A-Za-z0-9])(?:\d{3,4}p|[24]k)(?![A-Za-z0-9])"
_BRACKETED = re.compile(r"[\[(]\s*" + _TOKEN + r"\s*[\])]", re.IGNORECASE)
_BARE = re.compile(_TOKEN, re.IGNORECASE)
_SEPARATORS = re.compile(r"[^0-9a-zà-ÿ]+")


def base_key(stem):
    """Titre d'un fichier sans ses mentions de résolution, en minuscules et sans ponctuation : deux versions d'une même vidéo ont la même clé.
    « Film (360P) », « film_720p » et « Film » -> « film »."""
    text = _BARE.sub(" ", _BRACKETED.sub(" ", stem))
    return _SEPARATORS.sub(" ", text.lower()).strip()


def effective_height(width, height):
    """Hauteur servant au classement : la petite dimension, ou la largeur ramenée au 16:9 si elle est plus grande (un film large de 1920×800
    est du 1080p ; une vidéo verticale de 1080×1920 aussi)."""
    short, long = sorted((int(width), int(height)))
    return max(short, round(long * 9 / 16))


def tier_of(width, height):
    """(hauteur du palier ou None, libellé) d'après les dimensions mesurées."""
    effective = effective_height(width, height)
    if effective <= 0:
        return None, ""
    best = min(TIERS, key=lambda tier: abs(math.log(effective / tier[0])))
    if 1 / TIER_TOLERANCE <= effective / best[0] <= TIER_TOLERANCE:
        return best
    return None, f"{effective}p"


def find_variants(current, siblings, probe):
    """Versions du fichier `current` parmi `siblings` (fichiers vidéo du même dossier), de la plus haute à la plus basse résolution.
    `probe(chemin)` -> {"w", "h", "duration"} ou None. Liste vide s'il n'y a pas au moins deux versions réelles.
    -> [{"path", "w", "h", "tier", "label", "current"}]"""
    key = base_key(current.stem)
    base = probe(current)
    if not key or not base or not base.get("duration") or not base.get("w") or not base.get("h"):
        return []
    tolerance = max(DURATION_TOLERANCE[0], base["duration"] * DURATION_TOLERANCE[1])
    found = [(current, base)]
    for path in siblings:
        if path == current or base_key(path.stem) != key:
            continue
        info = probe(path)
        if info and info.get("w") and info.get("h") and info.get("duration") and abs(info["duration"] - base["duration"]) <= tolerance:
            found.append((path, info))
        if len(found) >= MAX_VARIANTS:
            break
    if len(found) < 2:
        return []
    variants = []
    for path, info in found:
        tier, label = tier_of(info["w"], info["h"])
        variants.append({"path": path, "w": info["w"], "h": info["h"], "tier": tier, "label": label, "current": path == current})
    variants.sort(key=lambda v: (effective_height(v["w"], v["h"]), v["w"] * v["h"]), reverse=True)
    for label in {v["label"] for v in variants}:       # deux fichiers du même palier : on les distingue par leur format
        same = [v for v in variants if v["label"] == label]
        if len(same) > 1:
            for v in same:
                v["label"] = f"{label} · {v['path'].suffix[1:].upper()}"
    return variants
