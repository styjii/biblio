"""Lecteur vidéo : le même composant (gabarit, icônes, script) sert la page de lecture et le lecteur local de l'accueil."""

import os
import re
from html import escape
from urllib.parse import quote

from app import config
from app.catalog import index as file_index
from app.filesystem import rel_of
from app.icons import icon
from app.media import media
from app.playable import is_playable
from app.templating import render
from app.views.cards import video_row

# Icônes dessinées par le script du lecteur (window.WICO)
PLAYER_ICONS = ("repeat", "repeat1", "volume", "mute", "play", "pause", "replay", "expand", "shrink", "chevron_left", "check",
                "queue", "shuffle", "gauge", "captions", "download", "orientation", "moon", "film", "lock", "unlock", "prev", "next", "theater", "pip")


def player_icons(*extra):
    """Icônes du script du lecteur ; `extra` : icônes supplémentaires (la liste d'attente de l'accueil en a besoin)."""
    return {n: icon(n, 24) for n in PLAYER_ICONS + extra}


def video_box(src_attr, tracks, title):
    """Zone du lecteur (image, commandes, menu des paramètres, verrouillage). `src_attr` : « src='…' », ou vide."""
    return render("player/video_box", src_attr=src_attr, tracks=tracks, title=title)


def shortcuts_hint():
    return render("player/hint")

def _words(p):
    return {w for w in re.split(r"\W+", p.stem.casefold()) if len(w) > 2}


class _SimilarIndex:
    """Les vidéos d'un dossier d'entrée préparées pour la recherche de « vidéos similaires » : mots du titre -> vidéos, vidéos par dossier, ordre alphabétique.
    Construit UNE fois par version de l'index des fichiers (il est remplacé en bloc à chaque mise à jour) et rangé sur lui, au lieu de redécouper les titres
    de toutes les vidéos à chaque ouverture d'une page de lecture (345 ms de CPU pour 10 000 vidéos, pendant lesquelles les autres lectures n'avançaient plus)."""

    def __init__(self, videos):
        self.videos = videos
        self.folded = [str(v).casefold() for v in videos]
        self.by_word = {}
        self.by_parent = {}
        for i, v in enumerate(videos):
            for w in _words(v):
                self.by_word.setdefault(w, []).append(i)
            self.by_parent.setdefault(os.path.dirname(str(v)), []).append(i)
        for members in self.by_parent.values():
            members.sort(key=lambda i: (self.folded[i], i))
        self.alphabetical = sorted(range(len(videos)), key=self.folded.__getitem__)

    @classmethod
    def of(cls, scan):
        """L'index de recherche attaché à ce parcours de l'index des fichiers (recréé si la liste de vidéos a été remplacée)."""
        videos = scan.files.get("videos", [])
        cached = getattr(scan, "_similar", None)
        if cached is None or cached.videos is not videos or len(cached.folded) != len(videos):
            cached = scan._similar = cls(videos)
        return cached

    def ranked(self, p):
        """Indices des vidéos, de la plus proche de `p` à la moins proche : plus de mots communs d'abord, puis même dossier parent que `p.parent`
        (frère du dossier), puis ordre alphabétique du chemin. Paresseux : l'appelant s'arrête dès qu'il a assez de résultats."""
        grand = os.path.dirname(os.path.dirname(str(p)))
        scores = {}
        for w in _words(p):
            for i in self.by_word.get(w, ()):
                scores[i] = scores.get(i, 0) + 1
        yield from sorted(scores, key=lambda i: (-scores[i], os.path.dirname(str(self.videos[i])) != grand, self.folded[i], i))
        yield from (i for i in self.by_parent.get(grand, ()) if i not in scores)          # même dossier que le parent : trié par chemin à la construction
        for i in self.alphabetical:
            if i not in scores and os.path.dirname(str(self.videos[i])) != grand:
                yield i


def similar_videos(p, skip, limit=6):
    """Vidéos de la bibliothèque proches de `p` (mots communs du titre, puis même dossier parent), hors `skip` (déjà listées dans le dossier).
    Lues dans l'index des fichiers : liste vide tant qu'il n'est pas créé."""
    skip = set(skip) | {p}
    found = []
    index = _SimilarIndex.of(file_index.scan(config.library.current))
    for i in index.ranked(p):
        v = index.videos[i]
        if v in skip:
            continue
        try:
            v.relative_to(config.library.root)                 # seules les vidéos du dossier d'entrée actif ont une page de lecture ici
        except ValueError:
            continue
        if is_playable(v):                                     # l'index peut dater : on ne garde que les vidéos qui existent et se lisent encore
            found.append(v)
            if len(found) == limit:
                break
    return found


def similar_blocks(videos):
    """-> (carte « Vidéos similaires » de la colonne de droite, contenu de l'onglet « Suggestions »)."""
    if not videos:
        return "", "<p class='wempty'>Aucune suggestion pour le moment.</p>"
    items = "".join(render("player/sim_item", q=quote(rel_of(v), safe=""), key=media.key(v), title=escape(v.stem, quote=True),
                           name=escape(v.stem)) for v in videos[:3])
    return (render("player/similar", items=items),
            "<div class='wsimlist'>" + "".join(video_row(v, None) for v in videos) + "</div>")
