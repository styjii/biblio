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
            rows.append(render("trash/item", id=e["id"], key=escape(e["name"].casefold(), quote=True),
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
                      empty_button=render("trash/empty_button", icon_svg=icon("trash", 16)) if found else "",
                      content=content)
        cfg = {"readonly": config.READONLY, "canAct": bool(config.PASSWORD) and not config.READONLY}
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
        item_id = q.get("id", [""])[0]
        try:
            if path == "/trash/empty":
                self.send_json({"ok": True, "count": trash.empty()})
            elif path == "/trash/purge":
                if not trash.purge(item_id):
                    self.send_json({"ok": False, "error": "Élément introuvable dans la corbeille"}, 404)
                    return
                self.send_json({"ok": True})
            elif path == "/trash/restore":
                restored = trash.restore(item_id)
                if restored is None:
                    self.send_json({"ok": False, "error": "Élément introuvable dans la corbeille"}, 404)
                    return
                self.send_json({"ok": True, "path": restored})
            else:
                self.send_error(404)
        except OSError as e:
            self.send_json({"ok": False, "error": e.strerror or "Opération impossible"}, 500)
