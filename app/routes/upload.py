"""Envoi de fichiers : ticket d'envoi, contrôle préalable du lot, puis un POST par fichier, en flux.

Ordre voulu : TOUT est vérifié avant le transfert (voir app/uploads.py). `/upload-check` contrôle un lot entier avant qu'un seul octet ne
soit envoyé ; `/upload` refait les mêmes contrôles avant de lire le corps de la requête, puis n'écrit que dans un temporaire,
vérifié (taille, somme de contrôle si fournie) avant d'être publié d'un coup. Un échec ne laisse ni fichier partiel, ni temporaire,
ni dossier créé pour rien.
"""

import errno
import hashlib
import json
import os
import re
import stat

from app import config, uploads
from app.config import DRAIN_MAX, UPLOAD_CHUNK
from app.routes.base import BaseHandler

_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")


class UploadRoutes(BaseHandler):
    def drain(self, length):
        """Lit et jette le corps restant : sans cela le navigateur perd la réponse d'erreur."""
        if length < 0 or length > DRAIN_MAX:
            self.close_connection = True
            return
        left = length
        while left > 0:
            chunk = self.rfile.read(min(UPLOAD_CHUNK, left))
            if not chunk:
                break
            left -= len(chunk)

    def upload_error(self, length, msg, status, code=""):
        self.drain(length)
        self.send_json({"ok": False, "error": msg, "code": code}, status)

    def upload_gate(self):
        """Autorisations communes au contrôle préalable et à l'envoi -> None si tout est bon, sinon (message, statut, code)."""
        if config.READONLY:
            return "Mode lecture seule", 403, ""
        if not config.PASSWORD:
            return "Envoi désactivé : BIBLIO_PASSWORD absent du .env", 403, ""
        if "files" not in config.sessions.scopes(self.dash_session_id()):
            return "Accès verrouillé", 403, "locked"
        if not config.tickets.use(self.headers.get("X-Upload-Ticket", "")):
            return "Session d'envoi expirée : rouvre « Envoyer »", 403, "ticket"
        return None

    def route_upload_auth(self):
        """POST /upload-auth ; l'accès doit être déverrouillé -> jeton d'envoi."""
        if config.READONLY:
            self.send_json({"ok": False, "error": "Mode lecture seule"}, 403)
            return
        if not config.PASSWORD:
            self.send_json({"ok": False, "error": "Envoi désactivé : BIBLIO_PASSWORD absent du .env"}, 403)
            return
        if "files" not in config.sessions.scopes(self.dash_session_id()):
            self.send_json({"ok": False, "error": "Accès verrouillé", "locked": True}, 403)
            return
        self.send_json({"ok": True, "ticket": config.tickets.issue(), "ttl": config.TICKET_TTL})

    def route_upload_check(self, q):
        """POST /upload-check?d=<dossier>[&o=1] ; corps JSON {"files": [{"n": chemin relatif, "s": taille}, …]}.
        Contrôle préalable d'un lot : rien n'est écrit, aucun octet de fichier n'est encore parti. Réponse : un verdict par fichier."""
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        if length < 0:
            self.close_connection = True
            self.send_json({"ok": False, "error": "Content-Length requis"}, 411)
            return
        if length > config.UPLOAD_CHECK_MAX_BODY:
            self.close_connection = True
            self.send_json({"ok": False, "error": "Liste de fichiers trop volumineuse : envoie-la en plusieurs lots"}, 413)
            return
        raw = b""
        while len(raw) < length:
            chunk = self.rfile.read(length - len(raw))
            if not chunk:
                break
            raw += chunk
        gate = self.upload_gate()
        if gate:
            self.send_json({"ok": False, "error": gate[0], "code": gate[2]}, gate[1])
            return
        try:
            files = json.loads(raw.decode("utf-8"))["files"]
            if not isinstance(files, list) or not all(isinstance(f, dict) for f in files):
                raise ValueError
        except (ValueError, KeyError, TypeError, UnicodeError):
            self.send_json({"ok": False, "error": "Demande de contrôle illisible"}, 400)
            return
        if len(files) > config.UPLOAD_CHECK_MAX_FILES:
            self.send_json({"ok": False, "error": f"Trop de fichiers dans un lot (maximum {config.UPLOAD_CHECK_MAX_FILES})"}, 413)
            return
        dest = q.get("d", [""])[0]
        overwrite = q.get("o", [""])[0] == "1"
        batch = uploads.Batch()
        results = []
        for i, f in enumerate(files):
            name, size = f.get("n"), f.get("s")
            if not isinstance(name, str):
                plan, bad = None, uploads.Refusal("Nom de fichier invalide", 400, "name")
            else:
                try:
                    plan, bad = uploads.inspect(dest, name, size, overwrite, batch)
                except OSError as e:               # un dossier qui disparaît ou un disque qui lâche pendant le contrôle : refus lisible
                    plan, bad = None, uploads._os_refusal(e, "Vérification impossible")
            if bad:
                results.append({"i": i, "ok": False, "error": bad.message, "code": bad.code, "status": bad.status})
            else:
                results.append({"i": i, "ok": True})
        self.send_json({"ok": True, "results": results})

    def route_upload(self, q):
        """POST /upload?d=<dossier>&n=<chemin relatif>[&o=1] ; corps : contenu du fichier (en flux)."""
        try:
            self.connection.settimeout(config.UPLOAD_IDLE_TIMEOUT)   # un client muet ne bloque ni le temporaire ni l'espace réservé
        except OSError:
            pass
        self._upload(q)

    def _upload(self, q):
        def arg(name):
            return q.get(name, [""])[0]

        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        if length < 0:
            self.close_connection = True
            self.send_json({"ok": False, "error": "Content-Length requis"}, 411)
            return
        gate = self.upload_gate()
        if gate:
            return self.upload_error(length, *gate)

        # --- Toutes les vérifications, AVANT de lire le corps de la requête ---
        expected_sha = self.headers.get("X-Upload-Sha256", "").strip()
        if expected_sha and not _SHA256.match(expected_sha):
            return self.upload_error(length, "Somme de contrôle fournie invalide", 400, "sha")
        try:
            plan, bad = uploads.inspect(arg("d"), arg("n"), length, arg("o") == "1")
        except OSError as e:
            plan, bad = None, uploads._os_refusal(e, "Vérification impossible")
        if bad:
            return self.upload_error(length, bad.message, bad.status, bad.code)
        token, bad = uploads.guard.begin(plan.final, plan.device, plan.probe, length)     # fichier + espace réservés, de façon atomique
        if bad:
            return self.upload_error(length, bad.message, bad.status, bad.code)

        # --- Réception : écriture dans un temporaire, vérification, puis publication d'un coup. La réponse n'est envoyée qu'APRÈS le
        # nettoyage : quand le navigateur la reçoit, il ne reste ni temporaire ni dossier créé pour rien.
        state = {"created": [], "tmp": None, "journal": None}
        reply = None
        try:
            reply = self._receive(plan, length, expected_sha, arg("n"), state)
        finally:
            if state["tmp"] is not None:
                try:
                    os.unlink(state["tmp"])              # temporaire (ou second lien) : toujours nettoyé
                except OSError:
                    pass
            uploads.journal_remove(state["journal"])
            uploads.guard.end(plan.final, token)
            if not (reply and reply[0].get("ok")):
                uploads.remove_empty_dirs(state["created"])      # pas de dossiers vides laissés par un envoi qui a échoué
        if reply:
            self.send_json(*reply)

    def _receive(self, plan, length, expected_sha, name, state):
        """Reçoit le corps dans un temporaire puis le publie. -> (réponse JSON, statut), ou None si le client a disparu."""
        received = 0
        try:
            for folder in plan.missing:                  # dossiers intermédiaires (envoi d'un dossier) : retirés si l'envoi échoue
                try:
                    os.mkdir(folder)
                except FileExistsError:
                    continue
                state["created"].append(folder)
            tmp = plan.dest.with_name(f"{uploads.TMP_PREFIX}{os.urandom(6).hex()}{uploads.TMP_SUFFIX}")
            state["tmp"] = tmp
            state["journal"] = uploads.journal_add(tmp)
            digest = hashlib.sha256() if expected_sha else None
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o666)     # O_BINARY : sous Windows, pas de conversion des fins de ligne
            with os.fdopen(fd, "wb") as f:
                while received < length:
                    chunk = self.rfile.read(min(UPLOAD_CHUNK, length - received))
                    if not chunk:
                        break
                    f.write(chunk)
                    if digest:
                        digest.update(chunk)
                    received += len(chunk)
                if received != length:                   # envoi interrompu par le client : rien n'est publié
                    self.close_connection = True
                    return None
                f.flush()
                os.fsync(f.fileno())
                if os.fstat(f.fileno()).st_size != length:
                    return {"ok": False, "error": "Écriture incomplète : la taille du fichier écrit ne correspond pas à celle reçue"}, 500
            if digest and digest.hexdigest() != expected_sha.lower():
                return {"ok": False, "code": "integrity",
                        "error": "Intégrité : le fichier reçu est différent de l'original (somme de contrôle SHA-256 différente). "
                                 "Rien n'a été enregistré : renvoie le fichier"}, 422
            appeared = {"ok": False, "code": "exists", "error": "Déjà présent : un fichier de ce nom vient d'apparaître dans la destination"}, 409
            if plan.exists:
                try:
                    os.chmod(tmp, stat.S_IMODE(plan.dest.stat().st_mode))
                except OSError:
                    pass
                os.replace(tmp, plan.dest)
            else:
                try:
                    os.link(tmp, plan.dest)              # échoue si le fichier est apparu entre-temps : jamais d'écrasement sans autorisation
                except FileExistsError:
                    return appeared
                except OSError:                          # système de fichiers sans liens physiques
                    if os.path.lexists(plan.dest):
                        return appeared
                    os.replace(tmp, plan.dest)
            return {"ok": True, "name": "/".join(config.paths.clean_upload_name(name)), "size": length}, 200
        except OSError as e:
            if isinstance(e, (TimeoutError, ConnectionError)):    # client disparu ou muet : personne à qui répondre
                self.close_connection = True
                return None
            if e.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
                refusal = uploads.Refusal("Espace disque insuffisant : le disque s'est rempli pendant l'écriture. Rien n'a été enregistré", 507, "space")
            else:
                refusal = uploads._os_refusal(e, "Écriture impossible")
            self.drain(max(0, length - received))
            return {"ok": False, "error": refusal.message, "code": refusal.code}, refusal.status
