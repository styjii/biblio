"""Corbeille : page de la corbeille du dossier d'entrée actif, restauration, suppression définitive, vidage (accès déverrouillé requis)."""

import time
from html import escape

from app import config, trash
from app.assets import THEME_JS, TRASH_JS
from app.icons import icon
from app.routes.base import BaseHandler
from app.templating import render
from app.utils import fmt_size, js_json
from app.views.home import ago
from app.views.layout import doc_close, doc_open, hero, lock_script, shell_close, shell_open


class TrashRoutes(BaseHandler):
    def page_trash(self):
        if not trash.visible():
            self.send_error(404, "La corbeille est désactivée")
            return
        mount = config.library.current
        trash.purge_expired(mount)
        found = trash.entries(mount)
        now = time.time()
        rows = []
        for e in found:
            where = e["path"].rpartition("/")[0]
            size = "" if e["dir"] or e["size"] is None else f", {fmt_size(e['size'])}"
            rows.append(render("trash/item", id=e["id"], kind="folder" if e["dir"] else "file", key=escape(e["name"].casefold(), quote=True),
                               cls="folder t0" if e["dir"] else "text", icon_svg=icon("folder_fill" if e["dir"] else "file", 26),
                               name=escape(e["name"]), title=escape(e["path"], quote=True),
                               when=escape(ago(now - e["at"]).replace("Il y a", "Supprimé il y a", 1) if e["at"] else "Supprimé"),
                               where=escape("/" + where if where else "À la racine") + escape(size),
                               restore_icon=icon("restore", 16), purge_icon=icon("trash", 16)))
        notes = []
        if not config.TRASH:
            notes.append("La corbeille est désactivée (BIBLIO_TRASH=0) : les nouvelles suppressions sont définitives. Les éléments ci-dessous peuvent encore être restaurés.")
        elif config.TRASH_DAYS:
            notes.append(f"Les éléments sont supprimés définitivement après {config.TRASH_DAYS} jour{'s' if config.TRASH_DAYS > 1 else ''}.")
        if config.PASSWORD and "files" not in config.sessions.scopes(self.dash_session_id()):
            notes.append("Accès verrouillé : déverrouille-le (cadenas en haut de la page) pour restaurer ou supprimer.")
        if found:
            content = render("trash/list", items="".join(rows))
        else:
            content = render("home/empty", icon_svg=icon("trash", 26), text="La corbeille est vide.")
        body = render("trash/body",
                      hero=hero("Corbeille", f"Éléments supprimés de « {mount.name} » : restaure-les ou supprime-les pour de bon.", "trash", compact=True),
                      notice="".join(render("trash/notice", text=escape(t)) for t in notes),
                      empty_button=render("trash/empty_button", icon_svg=icon("trash", 16), restore_icon=icon("restore", 16),
                                          count=len(found), plural="s" if len(found) > 1 else "") if found else "",
                      content=content)
        unlocked = not config.PASSWORD or "files" in config.sessions.scopes(self.dash_session_id())
        cfg = {"readonly": config.READONLY, "canAct": bool(config.PASSWORD) and not config.READONLY, "unlocked": unlocked}
        self.send_html(doc_open("Corbeille — Ma bibliothèque") + shell_open("trash", back="/") + body + shell_close()
                       + doc_close(f"window.TRCFG = {js_json(cfg)}; {THEME_JS}{TRASH_JS}", after=lock_script(), shell=True))

    def route_trash(self, path, q):
        """POST /trash/restore?id=… | /trash/purge?id=… | /trash/empty : l'accès doit être déverrouillé (cadenas), comme la suppression."""
        if config.READONLY:
            self.send_json({"ok": False, "error": "Mode lecture seule"}, 403)
            return
        if not config.PASSWORD:
            self.send_json({"ok": False, "error": "Corbeille en écriture désactivée : BIBLIO_PASSWORD absent du .env"}, 403)
            return
        if "files" not in config.sessions.scopes(self.dash_session_id()):
            self.send_json({"ok": False, "error": "Accès verrouillé", "locked": True}, 403)
            return
        ids = [i for i in q.get("id", []) if i]              # un ou plusieurs « id » : action individuelle ou en groupe
        try:
            if path == "/trash/empty":
                done, failed = trash.empty()
                self.send_json({"ok": not failed, "count": done, "failed": failed,
                                **({"error": f"{failed} élément{'s' if failed > 1 else ''} n'a pas pu être supprimé"} if failed else {})},
                               500 if failed and not done else 200)
            elif path in ("/trash/purge", "/trash/restore"):
                if not ids:
                    self.send_json({"ok": False, "error": "Élément introuvable dans la corbeille"}, 404)
                    return
                if path == "/trash/purge":
                    done, missing, failed = trash.purge_many(ids)
                    paths = None
                else:
                    paths, missing, failed = trash.restore_many(ids)
                    done = list(paths)
                if not done and not failed:
                    self.send_json({"ok": False, "error": "Élément introuvable dans la corbeille"}, 404)
                    return
                answer = {"ok": not failed and not missing, "count": len(done), "missing": len(missing), "failed": len(failed)}
                if paths is not None:
                    answer["paths"] = paths
                    if len(ids) == 1 and done:
                        answer["path"] = paths[done[0]]           # compatibilité : action individuelle
                if failed or missing:
                    answer["error"] = ("Opération impossible pour " if failed else "Introuvable dans la corbeille : ") \
                        + f"{len(failed) or len(missing)} élément{'s' if (len(failed) or len(missing)) > 1 else ''}"
                self.send_json(answer, 500 if failed and not done else 200)
            else:
                self.send_error(404)
        except OSError as e:
            self.send_json({"ok": False, "error": e.strerror or "Opération impossible"}, 500)
