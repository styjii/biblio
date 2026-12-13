"""Lecteurs vidéo et audio, miniatures, pochettes, métadonnées et sous-titres."""

import time
from html import escape
from urllib.parse import quote

from app import config
from app.assets import DECORATE_JS, HOVER_PREVIEW_JS, LISTEN_CSS, LISTEN_JS, PROGRESS_JS, SLEEP_JS, THEME_JS, WATCH_JS
from app.filesystem import guess_mime, kind_of, list_dir, playback_key, rel_of
from app.icons import icon
from app.media import MediaLibrary, media
from app.playable import MISSING, PROBLEMS, playable_videos, video_problem
from app.playback import playback
from app.resolution import find_variants
from app.templating import render
from app.utils import fmt_size, js_json
from app.views.cards import video_row
from app.views.home import open_url
from app.views.layout import EDIT_LOCKED_HINT, doc_close, doc_open, folder_url, shell_close, shell_open
from app.views.player import player_icons, shortcuts_hint, similar_blocks, similar_videos, video_box
from app.routes.base import BaseHandler


class PlayerRoutes(BaseHandler):
    def page_watch(self, rel):
        p = config.paths.resolve(rel)
        if p is None or not p.is_file() or kind_of(p) != "video":
            self.send_error(404, "Vidéo introuvable")
            return
        problem = video_problem(p)                                   # existe, accessible, non vide, vraiment une vidéo : sinon pas de lecteur
        if problem:
            self.send_error(404, "Vidéo indisponible : " + PROBLEMS[problem])
            return
        _, files = list_dir(p.parent)
        siblings = playable_videos(files or []) or [p]               # la liste ne contient que des vidéos lisibles
        try:
            idx = siblings.index(p)
        except ValueError:
            siblings.insert(0, p)
            idx = 0

        def watch_url(x):
            return "/watch?f=" + quote(rel_of(x), safe="")

        q = quote(rel_of(p), safe="")
        try:
            size = fmt_size(p.stat().st_size)
        except OSError:
            size = ""
        folder_rel = p.parent.relative_to(config.library.root)
        folder_name = folder_rel.name if folder_rel.parts else (config.library.current.name)

        tracks, sub_chips, sub_names = "", "", []
        for f, tag in media.find_subtitles(p):
            code = tag.lower()
            label = MediaLibrary.LANGS.get(code, tag or "Sous-titres")
            lang = code if code.isalpha() and 2 <= len(code) <= 3 else "fr"
            sub_names.append(label)
            fq = quote(rel_of(f), safe="")
            tracks += render("player/track", q=fq, lang=lang, label=escape(label, quote=True))
            if not config.READONLY:
                if self.files_locked():
                    sub_chips += render("player/subtitle_chip_locked", label=escape(label),
                                        hint=escape(EDIT_LOCKED_HINT, quote=True))
                else:
                    sub_chips += render("player/subtitle_chip", q=fq, label=escape(label))

        title = escape(p.stem)
        box = video_box(f" src='/raw?f={q}'", tracks, title)
        try:
            modified = time.strftime("%d/%m/%Y à %H:%M", time.localtime(p.stat().st_mtime))
        except OSError:
            modified = "—"
        ext = p.suffix[1:].upper()
        desc = f"Fichier {ext} du dossier « {folder_name} », modifié le {modified}."
        if sub_names:
            desc += " Sous-titres : " + ", ".join(sub_names) + "."
        similar_card, similar_pane = similar_blocks(similar_videos(p, siblings))
        page = render("player/watch", box=box, hint=shortcuts_hint(), title=title,
                      folder_href=folder_url(p.parent), folder_name=escape(folder_name),
                      meta_chips=render("player/meta_chips", ext=ext, size=size), sub_chips=sub_chips,
                      actions=render("player/actions", fav_open=escape(open_url(config.library.root_id, f"/watch?f={q}"), quote=True),
                                     fav_name=title, dl=f"/raw?dl=1&f={q}"),
                      details=render("player/details", desc=escape(desc), size=size),
                      activity=render("player/activity", modified=modified, folder=escape(folder_name)),
                      suggestions=similar_pane, similar=similar_card,
                      pos=f"{idx + 1} / {len(siblings)}", rows="".join(video_row(v, p) for v in siblings))
        cfg = {"key": f"{config.library.root_id}:{rel_of(p)}", "folder": f"{config.library.root_id}:{rel_of(p.parent)}",
               "index": idx, "download": f"/raw?dl=1&f={q}",
               "items": [{"f": rel_of(x), "u": watch_url(x)} for x in siblings]}
        wico = player_icons("folder", "external")
        self.send_html(doc_open(f"{p.stem} — Ma bibliothèque") + shell_open("files", search="Rechercher dans ce dossier…", lock=False, back=folder_url(p.parent))
                       + page + shell_close()
                       + doc_close(f"window.WCFG = {js_json(cfg)}; window.WICO = {js_json(wico)}; "
                                   f"{THEME_JS}{DECORATE_JS}{HOVER_PREVIEW_JS}{PROGRESS_JS}{SLEEP_JS}{WATCH_JS}", shell=True))

    def page_listen(self, rel):
        p = config.paths.resolve(rel)
        if p is None or not p.is_file() or kind_of(p) != "audio":
            self.send_error(404, "Fichier audio introuvable")
            return
        _, files = list_dir(p.parent)
        siblings = [f for f in (files or []) if kind_of(f) == "audio"] or [p]
        try:
            start = siblings.index(p)
        except ValueError:
            siblings.insert(0, p)
            start = 0
        folder_rel = p.parent.relative_to(config.library.root)
        folder_name = folder_rel.name if folder_rel.parts else (config.library.current.name)
        tracks = [{"f": rel_of(f), "q": quote(rel_of(f), safe=""), "n": f.stem, "e": f.suffix[1:].upper(),
                   "o": open_url(config.library.root_id, f"/listen?f={quote(rel_of(f), safe='')}")}        # adresse mémorisée par les favoris
                  for f in siblings]
        cfg = {"tracks": tracks, "start": start, "folder": folder_name,
               "back": folder_url(p.parent), "key": config.library.root_id}

        lico = {n: icon(n, 24) for n in ("play", "pause", "repeat", "repeat1", "volume", "mute",
                                         "music", "loader", "eq", "more", "expand", "shrink",
                                         "download", "external", "folder")}
        self.send_html(
            doc_open(f"{p.stem} — Lecteur audio", "", LISTEN_CSS)
            + shell_open("files", search="Filtrer les pistes…", lock=False, cat="music", back=folder_url(p.parent))
            + render("player/listen", folder_name=escape(folder_name))
            + shell_close()
            + doc_close(f"window.LCFG = {js_json(cfg)}; window.LICO = {js_json(lico)}; {THEME_JS}{PROGRESS_JS}{SLEEP_JS}{LISTEN_JS}", shell=True))

    def serve_thumb(self, rel):
        p = config.paths.resolve(rel)
        kind = kind_of(p) if p and p.is_file() else None
        t = media.thumbnail(p) if kind == "video" else media.image_thumbnail(p) if kind == "image" else None
        if t is None:
            self.send_error(404)
            return
        self.send_bytes(t.read_bytes(), "image/jpeg", 200, {"Cache-Control": "private, max-age=86400"})

    def serve_meta(self, rel):
        p = config.paths.resolve(rel)
        kind = kind_of(p) if p is not None and p.is_file() else None
        if kind not in ("video", "audio"):
            self.send_error(404)
            return
        if kind == "audio":
            with media.semaphore:
                info = media.audio_info(p)
            try:
                size = p.stat().st_size
            except OSError:
                size = None
            self.send_json({"duration": info["duration"], "title": info["title"], "artist": info["artist"],
                            "album": info["album"], "cover": media.has_cover(p, info),
                            "bitrate": info.get("bitrate"), "size": size})
            return
        with media.semaphore:
            dur = media.duration(p)
        saved = playback.get(self.client_address[0], playback_key(p))      # où CET appareil en était (barre de reprise des vignettes)
        self.send_json({"duration": dur, "pos": saved["t"] if saved else 0})

    def serve_variants(self, rel):
        """Versions d'une vidéo dans d'autres résolutions (fichiers du même dossier portant le même titre et la même durée), de la plus haute à
        la plus basse. Liste vide s'il n'y en a pas : le lecteur ne propose alors aucun choix de résolution."""
        p = config.paths.resolve(rel)
        if p is None or not p.is_file() or kind_of(p) != "video" or video_problem(p):
            self.send_error(404)
            return
        _, files = list_dir(p.parent)
        siblings = playable_videos(files or [])

        def probe(path):
            with media.semaphore:
                return media.video_info(path)

        variants = find_variants(p, siblings, probe)
        self.send_json({"variants": [
            {"f": rel_of(v["path"]), "q": quote(rel_of(v["path"]), safe=""), "w": v["w"], "h": v["h"], "tier": v["tier"],
             "label": v["label"], "current": v["current"]} for v in variants]})

    def serve_playable(self, files, folder):
        """Disponibilité des vidéos, pour le lecteur (fichier supprimé, disque débranché, droits retirés depuis l'ouverture de la page).
        `f` (répétable, 200 au plus) : ces vidéos ; sinon `d` : toutes les vidéos du dossier. -> {"videos": {chemin: None si lisible, sinon le motif}}.
        Une vidéo absente de la réponse pour `d` n'existe plus. Dossier illisible : 503 (le lecteur ne retire alors rien)."""
        result = {}
        if files:
            for rel in files[:200]:
                p = config.paths.resolve(rel)
                result[rel] = MISSING if p is None else video_problem(p)
        else:
            folder_path = config.paths.resolve(folder)
            listed = list_dir(folder_path)[1] if folder_path is not None and folder_path.is_dir() else None
            if listed is None:
                self.send_error(503, "Dossier inaccessible")
                return
            for f in listed:
                if kind_of(f) == "video":
                    result[rel_of(f)] = video_problem(f)
        self.send_json({"videos": result})

    def serve_cover(self, rel):
        p = config.paths.resolve(rel)
        c = media.cover_for(p) if p is not None and p.is_file() and kind_of(p) == "audio" else None
        if c is None:
            self.send_error(404)
            return
        ctype = "image/jpeg" if c.suffix.lower() in (".jpg", ".jpeg") else guess_mime(c)
        self.send_file(c, ctype, None, {"Cache-Control": "private, max-age=86400"})

    def serve_sub(self, rel):
        p = config.paths.resolve(rel)
        if not p or not p.is_file() or p.suffix.lower() not in MediaLibrary.SUB_TYPES:
            self.send_error(404)
            return
        raw = p.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        self.send_bytes(media.srt_to_vtt(text).encode("utf-8"), "text/vtt; charset=utf-8")
