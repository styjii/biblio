"""Cartes et lignes des listes de fichiers / vidéos."""

import os
import zlib
from html import escape
from urllib.parse import quote

from app.filesystem import rel_of
from app.filetypes import CODE_EXT, MD_EXT
from app.icons import icon
from app.media import media
from app.templating import render
from app.utils import fmt_size


def icon_for(p, kind):
    """-> (nom d'icône, classe de couleur)"""
    if kind == "web":
        return "globe", "web"
    if kind == "image":
        return "image", "image"
    if kind == "video":
        return "film", "video"
    if kind == "audio":
        return "music", "audio"
    if kind == "pdf":
        return "file", "pdf"
    if kind == "binary":
        return "box", "binary"
    if p.suffix.lower() in MD_EXT:
        return "book", "code"
    if p.suffix.lower() in CODE_EXT:
        return "code", "code"
    return "file", "text"


FOLDER_TONES = 5      # teintes de dossier (bleu, jaune, violet, vert, orange) : t0 à t4, choisie d'après le nom


def tone_of(name):
    """Teinte stable d'un dossier (même nom, même couleur)."""
    return zlib.crc32(name.casefold().encode("utf-8")) % FOLDER_TONES


def folder_count(path, limit=999):
    """« 12 éléments » / « 1 élément » / « Vide » : éléments visibles (hors fichiers cachés) d'un dossier, « 999+ » au-delà de `limit`."""
    n = 0
    try:
        with os.scandir(path) as it:
            for entry in it:
                if entry.name.startswith("."):
                    continue
                n += 1
                if n > limit:
                    return f"{limit}+ éléments"
    except OSError:
        return "Dossier"
    return "Vide" if n == 0 else f"{n} élément{'s' if n > 1 else ''}"


GROUPS = [("video", "Vidéos"), ("pdf", "Documents PDF"), ("text", "Texte et code"),
          ("web", "Pages web"), ("media", "Images et audio"), ("other", "Autres fichiers")]


def group_of(kind):
    return {"video": "video", "pdf": "pdf", "text": "text", "web": "web",
            "image": "media", "audio": "media", "binary": "other"}[kind]


def stat_of(p):
    """-> (taille en octets, date de modification en secondes) ; (0, 0) si illisible."""
    try:
        st = p.stat()
        return st.st_size, int(st.st_mtime)
    except OSError:
        return 0, 0


def _size_of(p):
    try:
        return fmt_size(p.stat().st_size)
    except OSError:
        return ""


def sort_attrs(p, order):
    """Attributs data-* lus par le tri de la liste (frontend/js/browse/00-tri.js) : rang par nom (ordre naturel du serveur),
    octets, date, extension."""
    nbytes, mtime = stat_of(p)
    return f"data-order='{order}' data-bytes='{nbytes}' data-mtime='{mtime}' data-ext='{escape(p.suffix[1:].casefold(), quote=True)}'"


def columns(size, kind_label):
    """Colonnes du mode « Détails » (date remplie par le navigateur d'après data-mtime, taille, type) ; masquées dans les autres modes."""
    return render("components/cols", size=size, type=escape(kind_label))


def card_ref(p, mount=None):
    """-> (q, attribut data-root, lieu). `q` s'insère dans `?f=<q>` (liens, vignettes, actions du menu).
    Vue d'un seul dossier (mount=None) : le chemin relatif au dossier d'entrée actif. Vue par catégorie (`mount` donné) : le chemin
    relatif à CE dossier d'entrée, suivi de `&r=<id>` : chaque requête de la carte retrouve son dossier, quel que soit celui de la page.
    `lieu` : dossier du fichier sous le dossier d'entrée (« Cours/2024 »), vide à la racine ou hors vue par catégorie."""
    if mount is None:
        return quote(rel_of(p), safe=""), "", ""
    rel = p.relative_to(mount.path)
    parent = rel.parent.as_posix()
    return (f"{quote(rel.as_posix(), safe='')}&r={quote(mount.id, safe='')}", f" data-root='{escape(mount.id, quote=True)}'",
            "" if parent == "." else f" · {escape(parent)}")


def file_card(p, kind, order=0, mount=None, group=None):
    ic, cls = icon_for(p, kind)
    if kind == "pdf":
        cls = "pdf"
    q, root, where = card_ref(p, mount)
    size = _size_of(p)
    href = {"text": f"/view?f={q}", "web": f"/view?f={q}", "pdf": f"/pdf?f={q}",
            "image": f"/image?f={q}", "audio": f"/listen?f={q}", "binary": f"/raw?dl=1&f={q}"}[kind]
    direct = kind in ("pdf", "image", "audio")
    ext = p.suffix[1:].upper() if p.suffix else "FICHIER"
    has_menu = kind in ("pdf", "image", "audio", "binary")
    return render("components/file_card",
                  dot=" dot" if p.name.startswith(".") else "",
                  href=href, q=q, kind=kind,
                  md=" data-md='1'" if p.suffix.lower() in MD_EXT else "",
                  direct=1 if direct else 0, ic=ic, cls=cls, group=group or group_of(kind), sort=sort_attrs(p, order),
                  root=root, where=where,
                  title=escape(p.name, quote=True), size=size, ext=ext,
                  name_key=escape(p.name.casefold(), quote=True),
                  icon_svg=icon(ic, 22), name=escape(p.name),
                  thumb=render("components/file_thumb", q=q) if kind == "image" else "",
                  cols=columns(size, ext),
                  right=render("components/more_button" if has_menu else "components/go_chevron"))


def video_card(p, order=0, mount=None, group=None):
    q, root, where = card_ref(p, mount)
    return render("components/video_card",
                  dot=" dot" if p.name.startswith(".") else "",
                  root=root, where=where, group=group or "video",
                  q=q, key=media.key(p, mount), title=escape(p.name, quote=True), sort=sort_attrs(p, order),
                  size=_size_of(p), ext=p.suffix[1:].upper(),
                  name_key=escape(p.name.casefold(), quote=True),
                  cols=columns(_size_of(p), p.suffix[1:].upper()),
                  more_button=render("components/more_button"), name=escape(p.stem))


def video_row(p, current):
    q = quote(rel_of(p), safe="")
    size = _size_of(p)
    return render("components/video_row",
                  cur=" cur" if p == current else "", q=q, key=media.key(p),
                  name=escape(p.stem), sub="En lecture" if p == current else size)
