"""Gestionnaire HTTP : assemble les routes et répartit les requêtes GET / POST."""

from urllib.parse import parse_qs, urlencode, urlsplit

from app import config
from app.assets import TRANSFER_ENGINE_JS, TRANSFER_WORKER_JS
from app.routes.auth import AuthRoutes
from app.routes.browse import BrowseRoutes
from app.routes.dashboard import DashboardRoutes
from app.routes.edit import EditRoutes
from app.routes.gallery import GalleryRoutes
from app.routes.home import HomeRoutes
from app.routes.index import IndexRoutes
from app.routes.player import PlayerRoutes
from app.routes.progress import ProgressRoutes
from app.routes.serve import ServeRoutes
from app.routes.trash import TrashRoutes
from app.routes.upload import UploadRoutes
from app.routes.viewer import ViewerRoutes

POSTS = ("/index/refresh", "/save", "/delete", "/rename", "/mkdir", "/progress", "/upload-auth", "/upload-check", "/upload", "/unlock", "/lock",
         "/trash/restore", "/trash/purge", "/trash/empty")
DASH_POSTS = ("/dashboard/block", "/dashboard/unblock")


class FileHandler(HomeRoutes, GalleryRoutes, BrowseRoutes, ViewerRoutes, PlayerRoutes, ProgressRoutes, ServeRoutes, EditRoutes, TrashRoutes, UploadRoutes,
                  AuthRoutes, DashboardRoutes, IndexRoutes):
    """Un gestionnaire = une famille de routes par module de `app/routes/`. Chacune hérite du socle HTTP
    `BaseHandler` (send_html, send_json…), ce qui permet à l'éditeur de connaître ces méthodes."""

    def do_GET(self):
        req = urlsplit(self.path)
        q = parse_qs(req.query)
        path = req.path

        def arg(name):
            return q.get(name, [""])[0]

        try:
            if path.startswith("/s/"):
                return self.route_site(path)

            tok = arg("token")
            if config.token_ok(tok):
                rest = {k: v for k, v in q.items() if k != "token"}
                loc = "/" + path.lstrip("/") + ("?" + urlencode(rest, doseq=True) if rest else "")
                self.send_response(302)
                self.send_header("Location", loc)
                self.send_header("Set-Cookie",
                                 f"{config.AUTH_COOKIE}={config.TOKEN}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if not self.has_cookie():
                return self.page_locked()

            if path == "/":
                if arg("folder"):          # ancienne adresse de la liste de fichiers
                    self.send_response(302)
                    self.send_header("Location", "/browse?" + urlencode({"folder": arg("folder")}))
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    self.page_home()
            elif path == "/image":
                self.page_image(arg("f"))
            elif path == "/browse":
                self.page_browse(arg("folder"), arg("cat"), arg("gone"))
            elif path == "/open":
                self.route_open(arg("root"), arg("to"))
            elif path == "/view":
                self.page_text(arg("f"), edit=False)
            elif path == "/edit":
                self.page_text(arg("f"), edit=True, new=arg("new") == "1")
            elif path == "/preview":
                self.page_preview(arg("f"))
            elif path == "/raw":
                self.route_raw(arg("f"), arg("dl") == "1")
            elif path == "/static/editor.js":
                self.route_bundle()
            elif path.startswith("/static/vendor/"):
                self.route_vendor(path)
            elif path == "/static/upload-worker.js":
                self.route_script(TRANSFER_WORKER_JS)
            elif path == "/static/transfer-engine.js":
                self.route_script(TRANSFER_ENGINE_JS)
            elif path == "/lock-state":
                self.route_lock_state()
            elif path == "/watch":
                self.page_watch(arg("f"))
            elif path == "/listen":
                self.page_listen(arg("f"))
            elif path == "/thumb":
                self.serve_thumb(arg("f"))
            elif path == "/meta":
                self.serve_meta(arg("f"))
            elif path == "/variants":
                self.serve_variants(arg("f"))
            elif path == "/playable":
                self.serve_playable(q.get("f", []), arg("d"))
            elif path == "/cover":
                self.serve_cover(arg("f"))
            elif path == "/sub":
                self.serve_sub(arg("f"))
            elif path == "/progress":
                self.route_progress_get(arg("f"))
            elif path == "/pdf":
                self.route_pdf(arg("f"))
            elif path == "/zip":
                self.route_zip(arg("f"))
            elif path == "/index/status":
                self.route_index_status()
            elif path == "/trash":
                self.page_trash()
            elif path == "/dashboard":
                self.page_dashboard()
            elif path == "/dashboard/data":
                self.route_dash_data()
            elif path == "/dashboard/history":
                self.route_dash_history(q)
            elif path.startswith("/docs/"):
                self.route_docs(path)
            elif path.startswith(("/legacy/", "/build/", "/web/")):
                self.route_pdfjs(path)
            else:
                self.send_error(404, "Page introuvable")
        except (ConnectionError, TimeoutError):
            self.close_connection = True        # client parti ou muet : plus rien à envoyer, la connexion n'est pas réutilisable

    def do_POST(self):
        req = urlsplit(self.path)
        q = parse_qs(req.query)
        if self.headers.get("Content-Length", "0").strip() not in ("", "0"):
            self.close_connection = True        # annoncé AVANT la réponse (« Connection: close ») : un corps a pu rester non lu (refus avant lecture) et fausserait la requête suivante
        try:
            if req.path not in POSTS + DASH_POSTS:
                self.send_error(404)
                return
            if not self.has_cookie() or self.headers.get("X-Requested-With") != "biblio":
                self.send_json({"ok": False, "error": "Non autorisé"}, 403)
                return
            if req.path in DASH_POSTS:
                self.route_dash_post(req.path, q)
            elif req.path == "/unlock":
                self.route_unlock()
            elif req.path == "/lock":
                self.route_lock()
            elif req.path == "/index/refresh":
                self.route_index_refresh()
            elif req.path == "/delete":
                self.route_delete(q)
            elif req.path == "/rename":
                self.route_rename(q)
            elif req.path.startswith("/trash/"):
                self.route_trash(req.path, q)
            elif req.path == "/progress":
                self.route_progress_save(q)
            elif req.path == "/mkdir":
                self.route_mkdir(q)
            elif req.path == "/upload-auth":
                self.route_upload_auth()
            elif req.path == "/upload-check":
                self.route_upload_check(q)
            elif req.path == "/upload":
                self.route_upload(q)
            else:
                self.route_save(q)
        except (ConnectionError, TimeoutError):
            self.close_connection = True

