"""Lecteur vidéo : le même composant (gabarit, icônes, script) sert la page de lecture et le lecteur local de l'accueil."""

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


def similar_videos(p, skip, limit=6):
    """Vidéos de la bibliothèque proches de `p` (mots communs du titre, puis même dossier parent), hors `skip` (déjà listées dans le dossier).
    Lues dans l'index des fichiers : liste vide tant qu'il n'est pas créé."""
    skip = set(skip) | {p}
    mine = _words(p)
    scored = []
    for v in file_index.scan(config.library.current).files.get("videos", []):
        if v in skip:
            continue
        try:
            v.relative_to(config.library.root)                 # seules les vidéos du dossier d'entrée actif ont une page de lecture ici
        except ValueError:
            continue
        scored.append((-len(mine & _words(v)), v.parent != p.parent.parent, str(v).casefold(), v))
    scored.sort(key=lambda row: row[:3])
    found = []
    for row in scored:                                         # l'index peut dater : on ne garde que les vidéos qui existent et se lisent encore
        if is_playable(row[3]):
            found.append(row[3])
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
