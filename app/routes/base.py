"""Socle du gestionnaire HTTP : envoi des réponses, cookies, session."""

import json
import os
import re
from http.cookies import SimpleCookie
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlsplit

from app import config
from app.devices import ActivityHistory, monitor
from app.filesystem import CATEGORIES
from app.views.layout import error_page, message_page


class BaseHandler(BaseHTTPRequestHandler):
    server_version = "Biblio/1.0"

    _entry = None      # action d'historique de la requête en cours (voir parse_request)

    def send_bytes(self, content, ctype, status=200, extra=None):
        self.send_response(status)
        self.send_bytes_body(content, ctype, extra)

    # Ressources chargées par la page elle-même (vignettes, sous-titres, scripts…) : erreur brute, sans page HTML.
    _PLAIN_ERROR_PREFIXES = ("/thumb", "/cover", "/meta", "/variants", "/playable", "/sub", "/progress", "/static/", "/docs/", "/legacy/",
                             "/build/", "/web/", "/dashboard/", "/index/", "/s/")

    def send_error(self, code, message=None, explain=None):
        """Réponse d'erreur : page HTML aux couleurs de l'application pour une navigation (GET),
        réponse HTTP standard pour le reste (POST, HEAD, ressources internes, codes sans corps)."""
        path = unquote(urlsplit(getattr(self, "path", "") or "").path)
        if (self.command != "GET" or code < 400 or path.startswith(self._PLAIN_ERROR_PREFIXES)):
            return super().send_error(code, message, explain)
        self.log_error("code %d, message %s", code, message)
        where = path if len(path) <= 200 else path[:197] + "…"
        self.close_connection = True
        try:
            body = error_page(code, message or "", where)
        except Exception:                       # jamais d'échec dans la page d'erreur elle-même
            return super().send_error(code, message, explain)
        reason = HTTPStatus(code).phrase if code in HTTPStatus._value2member_map_ else "Erreur"
        self.send_response(code, reason)
        self.send_bytes_body(body.encode("utf-8"), "text/html; charset=utf-8",
                             {"Cache-Control": "no-store", "Connection": "close"})

    def send_bytes_body(self, content, ctype, extra=None):
        """Fin d'une réponse dont send_response() a déjà été appelé."""
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")      # la page d'origine (avec son dossier d'entrée `r`) accompagne chaque requête
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(content)
        monitor.history.add_bytes(self._entry, len(content))

    def send_html(self, html, status=200):
        self.send_bytes(html.encode("utf-8"), "text/html; charset=utf-8", status,
                        {"Cache-Control": "no-store"})

    def send_json(self, obj, status=200, extra=None):
        self.send_bytes(json.dumps(obj).encode(), "application/json", status,
                        {"Cache-Control": "no-store", **(extra or {})})

    def send_file(self, path, ctype, disposition=None, extra=None):
        """Envoie un fichier (avec plages d'octets). Il est ouvert AVANT d'annoncer la réponse : un fichier supprimé ou illisible donne une vraie erreur
        (404, 403) au lieu d'une réponse 200 aussitôt interrompue, que le lecteur vidéo prendrait pour une panne de réseau."""
        try:
            f = open(path, "rb")
        except PermissionError:
            self.send_error(403, "Fichier illisible")
            return
        except OSError:
            self.send_error(404)
            return
        with f:
            self._send_opened(f, ctype, disposition, extra)

    def _send_opened(self, f, ctype, disposition, extra):
        try:
            size = os.fstat(f.fileno()).st_size
        except OSError:
            self.send_error(404)
            return
        start, end, status = 0, size - 1, 200
        header = self.headers.get("Range")
        if header:
            m = re.match(r"bytes=(\d*)-(\d*)$", header.strip())
            if m and (m.group(1) or m.group(2)):
                s, e = m.groups()
                if s == "":
                    start = max(size - int(e), 0)
                else:
                    start = int(s)
                    if e:
                        end = min(int(e), size - 1)
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = 206
        length = max(end - start + 1, 0)
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if disposition:
            self.send_header("Content-Disposition", disposition)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(256 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                monitor.history.add_bytes(self._entry, len(chunk))
                remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def parse_request(self):
        if not super().parse_request():
            return False
        ip = self.client_address[0]
        if monitor.blocklist.is_blocked(ip):
            self.close_connection = True
            self.send_html(message_page("Accès bloqué", "Cet appareil a été bloqué par l'administrateur."), 403)
            return False
        req = urlsplit(self.path)
        authed = self.has_cookie()
        monitor.track(ip, self.headers.get("User-Agent", ""), authed, hit=not req.path.startswith(("/dashboard/", "/progress")))
        self._entry = None
        mount, problem = config.library.pick(self._explicit_root(req), self._referer_root(req.path), self.root_cookie())
        config.library.use(mount)                       # dossier d'entrée de CETTE requête (avant tout calcul de chemin)
        # La page d'une catégorie (« /browse?cat=… ») parcourt tous les dossiers d'entrée : un seul disque débranché ne doit pas la refuser.
        by_category = req.path == "/browse" and parse_qs(req.query).get("cat", [""])[0] in CATEGORIES
        if authed and self._depends_on_root(req.path) and not by_category and self._reject_root(mount, problem):
            return False
        if not req.path.startswith("/dashboard"):
            if req.path.startswith("/s/"):     # les aperçus web s'authentifient par le jeton dans l'URL
                parts = req.path.split("/", 3)
                authed = authed or (len(parts) > 2 and config.token_ok(unquote(parts[2]).partition("~")[0]))
            if authed:
                action = ActivityHistory.classify(req.path, parse_qs(req.query))
                if action:
                    self._entry = monitor.history.record(ip, *action, root=config.library.root_id)
        return True

    # Adresses qui n'ont pas besoin d'un dossier d'entrée (accueil, tableau de bord, ressources du programme).
    _ROOT_FREE = ("/", "/open", "/dashboard", "/lock-state", "/lock", "/unlock", "/index", "/static/", "/legacy/", "/build/", "/web/", "/docs/")

    @classmethod
    def _depends_on_root(cls, path):
        return not (path == "/" or path.startswith(cls._ROOT_FREE[1:]))

    @staticmethod
    def _explicit_root(req):
        """Dossier d'entrée écrit dans l'adresse : `?r=<id>`, ou `/s/<jeton>~<id>/…` pour les aperçus web."""
        if req.path.startswith("/s/"):
            return unquote(req.path.split("/", 3)[2]).partition("~")[2] if req.path.count("/") >= 2 else ""
        return parse_qs(req.query).get("r", [""])[0]

    def _referer_root(self, path):
        """Dossier d'entrée de la page d'où vient la requête (ses vignettes, sous-titres, fetch, clics sur un lien) : l'onglet reste cohérent
        même si un autre onglet a changé le cookie. Ignoré pour l'accueil, qui reflète le dernier choix du navigateur."""
        if path == "/" or path.startswith("/open"):
            return ""
        referer = self.headers.get("Referer", "")
        if not referer:
            return ""
        try:
            parts = urlsplit(referer)
        except ValueError:
            return ""
        host = self.headers.get("Host", "")
        if host and parts.netloc != host:          # une autre origine n'a rien à dire sur nos dossiers
            return ""
        if parts.path.startswith("/s/"):
            return unquote(parts.path.split("/", 3)[2]).partition("~")[2] if parts.path.count("/") >= 2 else ""
        return parse_qs(parts.query).get("r", [""])[0]

    def _reject_root(self, mount, problem):
        """Refuse clairement une requête dont le dossier d'entrée est inconnu ou inaccessible, au lieu de chercher le chemin dans un autre
        arbre (les fichiers « disparaissaient » alors qu'ils étaient bien sur le disque). Vrai si la réponse est envoyée."""
        if problem == "unknown":
            title, text, status = "Dossier d'entrée inconnu", "Ce lien désigne un dossier d'entrée qui n'existe plus dans la configuration.", 404
        elif problem == "stale":
            title, text, status = ("Dossier d'entrée introuvable",
                                   "Le dossier d'entrée mémorisé par ce navigateur n'existe plus (configuration ou dossier courant modifiés). "
                                   "Choisis-en un sur la page d'accueil.", 404)
        elif not mount.available:
            title, text, status = (f"« {mount.name} » est inaccessible",
                                   f"Le dossier {mount.shown} ne répond pas : disque débranché, démonté ou en veille ? "
                                   "Les fichiers n'ont pas été perdus ; réessaie dans un instant.", 503)
        else:
            return False
        self.close_connection = True
        if self.command == "GET" and not unquote(urlsplit(self.path).path).startswith(self._PLAIN_ERROR_PREFIXES):
            home = "<a class='pill primary' href='/'>Retour à l'accueil</a>"
            body = message_page(title, text, home).encode("utf-8")
            self.send_response(status)
            extra = {"Cache-Control": "no-store", "Connection": "close"}
            if problem == "stale":
                extra["Set-Cookie"] = f"{config.ROOT_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
            self.send_bytes_body(body, "text/html; charset=utf-8", extra)
        elif self.command == "POST":
            self.send_json({"ok": False, "error": text}, status)
        else:
            super().send_error(status, title)
        return True

    def root_cookie(self):
        """Identifiant du dossier d'entrée choisi sur la page d'accueil (vide : celui par défaut)."""
        c = SimpleCookie()
        try:
            c.load(self.headers.get("Cookie", ""))
        except Exception:
            return ""
        m = c.get(config.ROOT_COOKIE)
        return m.value if m else ""

    def has_cookie(self):
        c = SimpleCookie()
        try:
            c.load(self.headers.get("Cookie", ""))
        except Exception:
            return False
        m = c.get(config.AUTH_COOKIE)
        return bool(m) and config.token_ok(m.value)

    def page_locked(self):
        html = message_page(
            "Accès protégé",
            "Ouvre le lien complet affiché dans le terminal au démarrage de biblio "
            "(il se termine par ?token=…).")
        self.send_html(html, 401)

    def files_locked(self):
        """Vrai si un mot de passe est configuré et que cette session n'est pas déverrouillée."""
        return bool(config.PASSWORD) and "files" not in config.sessions.scopes(self.dash_session_id())

    def dash_session_id(self):
        c = SimpleCookie()
        try:
            c.load(self.headers.get("Cookie", ""))
        except Exception:
            return ""
        m = c.get(config.UNLOCK_COOKIE)
        return m.value if m else ""
