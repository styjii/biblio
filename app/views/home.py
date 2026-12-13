"""Page d'accueil : bannière, emplacements, fichiers récents, dossiers populaires, favoris, lecteur multimédia local."""

import time
from html import escape
from urllib.parse import quote

from app import config
from app.assets import HOME_CSS, HOME_JS, PROGRESS_JS, SLEEP_JS, THEME_JS, WATCH_JS
from app.devices import monitor
from app.icons import icon
from app.playable import is_playable
from app.templating import render
from app.utils import js_json
from app.views.cards import folder_count, tone_of
from app.views.layout import doc_close, doc_open, hero, hero_button, lock_script, shell_close, shell_open
from app.views.player import player_icons, shortcuts_hint, video_box

RECENT_LIMIT = 8
FOLDERS_LIMIT = 4

# catégorie d'historique -> (page qui ouvre le fichier, icône, couleur d'icône)
FREQUENT_OPEN = {
    "video": ("/watch", "film", "video"),
    "audio": ("/listen", "music", "audio"),
    "pdf": ("/pdf", "file", "pdf"),
    "text": ("/view", "file", "text"),
    "web": ("/view", "globe", "web"),
    "image": ("/image", "image", "image"),
}


def open_url(mount_id, target):
    """Lien qui active un dossier d'entrée (cookie) puis redirige vers `target` (chemin local du serveur)."""
    return f"/open?root={quote(mount_id, safe='')}&to={quote(target, safe='')}"


def ago(seconds):
    """« À l'instant », « Il y a 5 min », « Il y a 2 h », « Il y a 3 jours » (seconds : âge en secondes)."""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return "À l'instant"
    if seconds < 3600:
        return f"Il y a {seconds // 60} min"
    if seconds < 86400:
        return f"Il y a {seconds // 3600} h"
    days = seconds // 86400
    return f"Il y a {days} jour{'s' if days > 1 else ''}"


def _roots():
    active = config.library.current
    tones = iter(["violet", "green", "cyan"] * 4)
    items = []
    for m in config.library.mounts:
        tags = ""
        if m.launch:
            tags += "<span class='rtag cur'>Dossier courant</span>"
        if m.id == active.id and m.available:
            tags += "<span class='rtag on'>Actif</span>"
        name, path = escape(m.name), escape(m.shown, quote=True)
        tone = "blue" if m.launch else next(tones)
        key = escape(f"{m.name} {m.shown}".casefold(), quote=True)
        if m.available:
            items.append(render("home/root_item", id=quote(m.id, safe=""), tone=tone,
                                cls=" active" if m.id == active.id else "", key=key,
                                icon_svg=icon("folder" if m.launch else "drive", 26), name=name, path=path, tags=tags))
        else:
            items.append(render("home/root_item_off", tone=tone, key=key, name=name, path=path, tags=tags))
    return "".join(items)


def _recent(ip):
    """Les derniers fichiers ouverts par cet appareil qui existent encore, avec leur dossier d'entrée."""
    cards = []
    legacy = config.library.default.id
    now = time.time()
    for entry in monitor.history.recent(ip, limit=40, legacy_root=legacy):
        mount = config.library.get(entry["root"])
        if mount is None or not mount.available:
            continue
        p = config.paths.resolve(entry["file"], mount)
        if p is None or not p.is_file():
            continue
        if entry["cat"] == "video" and not is_playable(p):      # une vidéo supprimée, vidée ou devenue illisible n'est pas proposée à la reprise
            continue
        page, ic, cls = FREQUENT_OPEN[entry["cat"]]
        parent = entry["file"].rpartition("/")[0]
        href = escape(open_url(mount.id, f"{page}?f={quote(entry['file'], safe='')}"), quote=True)
        where = f"{mount.name}/{parent}" if parent else mount.name
        cards.append(render("home/recent_card", href=href, title=escape(f"{entry['file']} ({where})", quote=True),
                            key=escape(p.name.casefold(), quote=True), name_attr=escape(p.name, quote=True),
                            cls=cls, icon_svg=icon(ic, 26), badge=escape((p.suffix[1:] or "fichier").upper()[:4]),
                            name=escape(p.name), when=ago(now - entry["t"])))
        if len(cards) == RECENT_LIMIT:
            break
    if not cards:
        return render("home/empty", icon_svg=icon("clock", 26),
                      text="Aucun fichier ouvert pour l'instant sur cet appareil : les derniers apparaîtront ici."), 0
    return render("home/card_grid", cls="recent", items="".join(cards)), len(cards)


def _folders(ip):
    """Dossiers les plus visités par cet appareil, complétés par ceux du premier niveau du dossier d'entrée actif."""
    legacy = config.library.default.id
    found, seen = [], set()
    for entry in monitor.history.frequent_folders(ip, limit=40, legacy_root=legacy):
        mount = config.library.get(entry["root"])
        if mount is None or not mount.available:
            continue
        p = config.paths.resolve(entry["file"], mount)
        if p is None or not p.is_dir():
            continue
        found.append((mount, entry["file"].strip("/"), p))
        seen.add((mount.id, entry["file"].strip("/")))
        if len(found) == FOLDERS_LIMIT:
            break
    if len(found) < FOLDERS_LIMIT:                     # pas encore assez d'historique : premiers dossiers du dossier d'entrée actif
        mount = config.library.current
        try:
            top = sorted((d for d in mount.path.iterdir() if d.is_dir() and not d.name.startswith(".")),
                         key=lambda d: d.name.casefold())
        except OSError:
            top = []
        for d in top:
            if (mount.id, d.name) not in seen:
                found.append((mount, d.name, d))
            if len(found) == FOLDERS_LIMIT:
                break
    if not found:
        return render("home/empty", icon_svg=icon("folder", 26), text="Aucun dossier à afficher."), 0
    cards = []
    for mount, rel, p in found:
        href = escape(open_url(mount.id, f"/browse?folder={quote(rel, safe='')}"), quote=True)
        cards.append(render("home/folder_card", href=href, title=escape(f"{mount.name}/{rel}", quote=True),
                            key=escape(p.name.casefold(), quote=True), name_attr=escape(p.name, quote=True),
                            tone=tone_of(p.name), name=escape(p.name), count=folder_count(p)))
    return render("home/card_grid", cls="folders", items="".join(cards)), len(cards)


def home_page(ip):
    recent, recent_count = _recent(ip)
    folders, folders_count = _folders(ip)
    banner = hero("Bienvenue dans votre bibliothèque !", "Accédez facilement à tous vos fichiers en un seul endroit.", "library",
                  hero_button("/browse", "play", "Explorer maintenant") + hero_button("#lecteur", "film", "Lecteur multimédia", ghost=True))
    player = render("home/player", box=video_box("", "", ""), hint=shortcuts_hint())
    body = render("home/body", hero=banner, roots=_roots(), recent=recent, recent_count=recent_count,
                  folders=folders, folders_count=folders_count, player=player)
    # Même script que la page de lecture vidéo, en mode « local » : la liste est celle des fichiers choisis sur l'appareil
    cfg = {"local": True, "folder": "local", "key": "local", "index": 0, "download": "", "items": []}
    wico = player_icons("film", "music", "close")
    fav_ico = {"folder": icon("folder_fill", 26), "file": icon("file", 26), "star": icon("star", 18), "chevron": icon("chevron", 18)}
    return (doc_open("Accueil — Ma bibliothèque", "", HOME_CSS) + shell_open("home", "Rechercher un fichier, dossier…") + body
            + shell_close()
            + doc_close(f"window.WCFG = {js_json(cfg)}; window.WICO = {js_json(wico)}; window.FAVICO = {js_json(fav_ico)}; {THEME_JS}{PROGRESS_JS}{SLEEP_JS}{WATCH_JS}{HOME_JS}",
                        after=lock_script(), shell=True))
