"""Socle du gestionnaire HTTP : envoi des réponses, cookies, session."""

import gzip
import json
import os
import re
import socket
from email.utils import formatdate
from http.cookies import SimpleCookie
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlsplit

from app import config
from app.devices import ActivityHistory, monitor
from app.filesystem import CATEGORIES
from app.views.layout import error_page, message_page


STREAM_CHUNK = 256 * 1024      # octets lus puis envoyés à la fois pendant le service d'un fichier (RAM constante par lecteur)
STREAM_STALL = 300            # s : un navigateur qui n'avale plus rien (vidéo en pause, onglet en arrière-plan) garde sa lecture 5 min, puis le fil est libéré (il reprendra par une nouvelle plage)
GZIP_MIN = 1400               # en dessous, la compression ne fait gagner aucun paquet
GZIP_LEVEL = 3                # compromis : ~3x plus rapide que le niveau 6 pour un résultat à quelques % près sur du HTML

_RANGE = re.compile(r"bytes=(\d*)-(\d*)$")


class BaseHandler(BaseHTTPRequestHandler):
    server_version = "Biblio/1.0"
    # HTTP/1.1 : la connexion TCP reste ouverte entre deux requêtes. En HTTP/1.0 chaque requête (chaque saut dans la timeline, chaque vignette, chaque
    # appel de /meta…) payait une poignée de main TCP et repartait en « démarrage lent » : sur un WLAN, un aller-retour de plus à chaque fois.
    # Toute réponse porte un Content-Length (ou ferme explicitement la connexion : voir send_error, route_zip, upload).
    protocol_version = "HTTP/1.1"
    timeout = 60              # s : une connexion inactive (ou un client qui n'avale plus rien) libère son fil au lieu de le garder indéfiniment
    wbufsize = 64 * 1024      # en-têtes et petit corps partent dans le MÊME paquet (voir flush_stream pour les flux)

    _entry = None      # action d'historique de la requête en cours (voir parse_request)

    def setup(self):
        super().setup()
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)     # pas d'attente de l'ACK du client (délayed ACK : 40 à 200 ms)
        except OSError:
            pass

    def end_headers(self):
        """Une connexion qui va être fermée le dit au navigateur : il n'ira pas la réutiliser (et ne verra pas de coupure inexpliquée)."""
        if self.close_connection and not any(h[:11].lower() == b"connection:" for h in getattr(self, "_headers_buffer", ())):
            self.send_header("Connection", "close")
        super().end_headers()

    def log_error(self, format, *args):
        if format.startswith("Request timed out"):         # connexion inactive refermée au bout de `timeout` : normal en keep-alive
            return
        super().log_error(format, *args)

    def accepts_gzip(self):
        """Le navigateur accepte-t-il le gzip (« gzip;q=0 » le refuse) ?"""
        for part in self.headers.get("Accept-Encoding", "").split(","):
            name, _, params = part.strip().partition(";")
            if name.strip().lower() in ("gzip", "x-gzip", "*"):
                return params.replace(" ", "").lower() not in ("q=0", "q=0.0", "q=0.00", "q=0.000")
        return False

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
        """Les pages embarquent leur CSS et leur JS (350 à 900 Ko) mais se compressent de 85 à 90 % : sur un WLAN partagé, c'est autant de débit rendu au flux vidéo."""
        body = html.encode("utf-8")
        extra = {"Cache-Control": "no-store", "Vary": "Accept-Encoding"}
        if len(body) >= GZIP_MIN and self.accepts_gzip():
            body = gzip.compress(body, GZIP_LEVEL, mtime=0)
            extra["Content-Encoding"] = "gzip"
        self.send_bytes(body, "text/html; charset=utf-8", status, extra)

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

    @staticmethod
    def _etag_matches(header, etag):
        """If-None-Match / If-Range : l'étiquette du fichier figure-t-elle dans l'en-tête (« * » : n'importe laquelle) ?"""
        return any(tag.strip() in (etag, "W/" + etag, "*") for tag in header.split(","))

    def _send_opened(self, f, ctype, disposition, extra):
        try:
            st = os.fstat(f.fileno())
        except OSError:
            self.send_error(404)
            return
        size = st.st_size
        # Validateurs : un fichier inchangé n'est pas retransféré (images, PDF, scripts), et une plage n'est jamais mélangée à une autre version du fichier.
        etag = f'"{st.st_mtime_ns:x}-{size:x}"'
        modified = formatdate(st.st_mtime, usegmt=True)
        headers = self.headers
        start, end, status = 0, size - 1, 200
        range_header = headers.get("Range")
        if range_header:
            if_range = headers.get("If-Range", "").strip()
            if if_range and if_range != etag and if_range != modified:
                range_header = None                              # le fichier a changé depuis : on renvoie tout, pas un morceau d'une autre version
        else:
            none_match = headers.get("If-None-Match")
            if none_match is not None:
                not_modified = self._etag_matches(none_match, etag)
            else:
                since = headers.get("If-Modified-Since", "")
                not_modified = bool(since) and since.strip() == modified
            if not_modified:
                self.send_response(304)
                self.send_header("ETag", etag)
                self.send_header("Last-Modified", modified)
                self.send_header("Cache-Control", (extra or {}).get("Cache-Control", "private, no-cache"))
                self.end_headers()
                return
        if range_header:
            m = _RANGE.match(range_header.strip())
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
        self.send_header("ETag", etag)
        self.send_header("Last-Modified", modified)
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if disposition:
            self.send_header("Content-Disposition", disposition)
        if "Cache-Control" not in (extra or {}):
            self.send_header("Cache-Control", "private, no-cache")     # toujours revalider (ETag) : un fichier modifié n'est jamais servi périmé
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.flush()                    # le navigateur reçoit les en-têtes sans attendre la première lecture du disque (disque en veille, carte SD lente)
        sent = 0
        self.connection.settimeout(STREAM_STALL)
        pending = 0                           # octets envoyés pas encore comptés dans l'historique (un seul verrou pris par mégaoctet, pas par bloc)
        try:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(STREAM_CHUNK, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                sent += len(chunk)
                pending += len(chunk)
                remaining -= len(chunk)
                if pending >= 1024 * 1024:
                    monitor.history.add_bytes(self._entry, pending)
                    pending = 0
        except (ConnectionError, TimeoutError, OSError):
            self.close_connection = True          # navigateur parti (saut dans la timeline, onglet fermé) ou qui n'avale plus rien : la connexion n'est plus utilisable
        finally:
            monitor.history.add_bytes(self._entry, pending)
            try:
                self.connection.settimeout(self.timeout)
            except OSError:
                pass
        if sent < length:
            self.close_connection = True          # fichier raccourci pendant l'envoi : Content-Length non tenu, la connexion ne doit pas resservir

    def parse_request(self):
        self._entry = None                  # la connexion sert à plusieurs requêtes : rien ne doit rester de la précédente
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
