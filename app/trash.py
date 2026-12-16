"""Corbeille : la suppression déplace l'élément au lieu de l'effacer (réglage BIBLIO_TRASH du .env).

Chaque dossier d'entrée a sa corbeille : `<dossier d'entrée>/.corbeille/`, sur le même volume (le déplacement est un simple
renommage, immédiat même pour un gros dossier). Un élément supprimé devient deux entrées :
    .corbeille/<id>        l'élément lui-même (fichier, dossier ou raccourci), renommé en <id> : aucun conflit de nom
    .corbeille/<id>.json   {"name", "path", "dir", "size", "at"} : nom d'origine, chemin d'origine (relatif au dossier d'entrée),
                           type, taille (fichiers) et date de suppression
`<id>` = « <millisecondes>-<6 hexa> ». Le dossier `.corbeille` n'est atteignable par aucune route ordinaire
(config.PathGuard.resolve le refuse, la liste et l'archive ZIP l'ignorent) : on le lit et on le vide ici seulement.

Source de vérité unique : `scan()` réconcilie les fiches et les données. Le compteur, la liste, la restauration, la purge et le vidage
en dépendent tous, si bien qu'ils ne peuvent plus diverger. Une fiche illisible ou incomplète est reconstruite à partir de l'élément
lui-même ; un élément sans fiche est recensé (nom « récupéré », date de modification) ; une fiche sans élément est supprimée."""

import json
import os
import re
import secrets
import shutil
import sys
import time
from pathlib import Path

from app import config

ID_RE = re.compile(r"^\d{10,}-[0-9a-f]{6}$")


def enabled():
    """Vrai si la suppression passe par la corbeille (réglage du .env, jamais en lecture seule)."""
    return bool(config.TRASH) and not config.READONLY


def folder(mount=None):
    return (mount or config.library.current).path / config.TRASH_DIR


def count(mount=None):
    """Nombre d'éléments de la corbeille = exactement ce que `entries()` affiche (même scan, jamais deux logiques)."""
    return len(scan(mount, repair=False))


def has_items(mount=None):
    return count(mount) > 0


def visible(mount=None):
    """La corbeille est proposée dans l'interface : réglage actif, ou éléments déjà présents à restaurer."""
    return enabled() or has_items(mount)


def _unlock_and_retry(func, path, _exc):
    """rmtree : un fichier en lecture seule (Windows) bloquerait la purge ; on lève le drapeau puis on réessaie une fois."""
    os.chmod(path, 0o700)
    func(path)


def _remove(p):
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p, onexc=_unlock_and_retry) if sys.version_info >= (3, 12) else shutil.rmtree(p, onerror=_unlock_and_retry)
    elif os.path.lexists(p):
        try:
            os.unlink(p)
        except PermissionError:
            os.chmod(p, 0o600)
            os.unlink(p)


def _size(p):
    try:
        return p.stat().st_size if p.is_file() else None
    except OSError:
        return None


def send(p, mount=None):
    """Déplace `p` (chemin logique sous le dossier d'entrée) dans la corbeille -> entrée {id, name, path, dir, size, at}.
    La fiche est écrite d'abord (atomiquement) puis l'élément déplacé : en cas d'échec ou de coupure, il n'existe jamais d'élément
    caché sans fiche ; et si le déplacement échoue, la fiche est retirée et l'élément reste à sa place.
    Lève OSError si le déplacement est impossible."""
    mount = mount or config.library.current
    root = folder(mount)
    root.mkdir(exist_ok=True)
    item_id = f"{int(time.time() * 1000)}-{secrets.token_hex(3)}"
    while os.path.lexists(root / item_id):                # collision (même milliseconde, même jeton) : on retire au sort
        item_id = f"{int(time.time() * 1000)}-{secrets.token_hex(3)}"
    meta = {"id": item_id, "name": p.name, "path": p.relative_to(mount.path).as_posix(),
            "dir": p.is_dir() and not p.is_symlink(), "size": _size(p), "at": time.time()}
    _write_meta(root, item_id, meta)
    try:
        shutil.move(str(p), str(root / item_id))
    except OSError:
        try:
            (root / f"{item_id}.json").unlink()
        except OSError:
            pass
        raise
    return meta


def _write_meta(root, item_id, meta):
    """Écrit la fiche de façon atomique (fichier temporaire puis remplacement) : une coupure ne laisse jamais de fiche tronquée."""
    tmp = root / f"{item_id}.json.tmp"
    tmp.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, root / f"{item_id}.json")


def _read_meta(path):
    """Fiche valide -> dict ; sinon None (absente, vide, tronquée, mal typée)."""
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(meta, dict) or not isinstance(meta.get("name"), str) or not meta["name"] \
            or not isinstance(meta.get("path"), str):
        return None
    return meta


def _entry(item_id, meta, data):
    """Entrée normalisée. `data` : chemin de l'élément dans la corbeille (pour le type réel et la date de repli)."""
    try:
        is_dir = data.is_dir() and not data.is_symlink()
    except OSError:
        is_dir = bool(meta.get("dir"))
    at = meta.get("at")
    if not isinstance(at, (int, float)) or isinstance(at, bool) or at <= 0:
        at = time.time()          # date inconnue : le délai de conservation repart d'aujourd'hui (jamais d'expiration immédiate)
    size = meta.get("size") if isinstance(meta.get("size"), int) and not isinstance(meta.get("size"), bool) else None
    return {"id": item_id, "name": meta["name"], "path": meta["path"], "dir": is_dir,
            "size": None if is_dir else size, "at": float(at)}


def scan(mount=None, repair=True):
    """Contenu réel de la corbeille, du plus récent au plus ancien : réconcilie les fiches `<id>.json` et les éléments `<id>`.

    - fiche valide + élément            -> entrée normale
    - fiche illisible/incomplète + élément -> fiche reconstruite (nom « récupéré <id> », emplacement : racine)
    - élément sans fiche                -> fiche recréée (l'élément n'est plus jamais orphelin, donc restaurable et supprimable)
    - fiche sans élément                -> fiche supprimée (rien à restaurer)
    - autres fichiers (« .tmp » d'une écriture interrompue, noms hors format) : ignorés, jamais supprimés ici.
    `repair=False` : lecture seule, rien n'est écrit ni supprimé (le résultat est identique)."""
    root = folder(mount)
    try:
        names = os.listdir(root)
    except OSError:
        return []
    present = set(names)
    ids = {n[:-5] if n.endswith(".json") else n for n in names}
    found = []
    for item_id in ids:
        if not ID_RE.match(item_id):
            continue
        has_data = item_id in present
        has_meta = f"{item_id}.json" in present
        if not has_data:
            if has_meta and repair:                       # fiche sans élément : rien à restaurer
                try:
                    (root / f"{item_id}.json").unlink()
                except OSError:
                    pass
            continue
        data = root / item_id
        meta = _read_meta(root / f"{item_id}.json") if has_meta else None
        rebuilt = meta is None
        if rebuilt:                                       # fiche absente ou inutilisable : reconstruite depuis l'élément
            meta = {"name": f"récupéré {item_id}", "path": f"récupéré {item_id}"}
        entry = _entry(item_id, meta, data)
        if repair and (rebuilt or meta.get("at") != entry["at"] or meta.get("dir") != entry["dir"]):
            try:
                _write_meta(root, item_id, {"id": item_id, "name": entry["name"], "path": entry["path"], "dir": entry["dir"],
                                            "size": entry["size"], "at": entry["at"]})
            except OSError:
                pass
        found.append(entry)
    found.sort(key=lambda e: (-e["at"], e["id"]))
    return found


def entries(mount=None):
    """Contenu de la corbeille, du plus récent au plus ancien (voir `scan`)."""
    return scan(mount)


def _free_name(dest):
    """`dest` s'il est libre, sinon « nom (restauré).ext », « nom (restauré 2).ext »…"""
    if not os.path.lexists(dest):
        return dest
    stem, suffix = (dest.name, "") if dest.is_dir() else (dest.stem, dest.suffix)
    n = 1
    while True:
        label = "restauré" if n == 1 else f"restauré {n}"
        candidate = dest.with_name(f"{stem} ({label}){suffix}")
        if not os.path.lexists(candidate):
            return candidate
        n += 1


def restore(item_id, mount=None):
    """Remet l'élément à son emplacement d'origine (dossiers recréés si besoin, nom adapté s'il est pris, jamais d'écrasement)
    -> chemin relatif final, ou None si l'élément n'existe pas. Lève OSError si la remise échoue : l'élément reste alors dans la corbeille."""
    mount = mount or config.library.current
    if not ID_RE.match(item_id):
        return None
    meta = next((e for e in scan(mount) if e["id"] == item_id), None)
    if meta is None:
        return None
    dest = Path(os.path.normpath(mount.path / meta["path"]))
    try:
        parts = dest.relative_to(mount.path).parts
    except ValueError:
        parts = ()
    if not parts or parts[0] == config.TRASH_DIR:           # fiche altérée : on restaure à la racine plutôt que de sortir du dossier d'entrée
        dest = mount.path / meta["name"]
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
    except OSError:                                         # un fichier occupe la place d'un dossier parent : on restaure à la racine
        dest = mount.path / meta["name"]
    dest = _free_name(dest)
    root = folder(mount)
    shutil.move(str(root / item_id), str(dest))
    try:
        (root / f"{item_id}.json").unlink()
    except OSError:
        pass                                                # sans élément, la fiche restante est nettoyée au prochain scan
    return dest.relative_to(mount.path).as_posix()


def purge(item_id, mount=None):
    """Supprime définitivement un élément de la corbeille -> vrai s'il existait. L'élément est effacé avant sa fiche :
    si l'effacement échoue (OSError), la fiche reste et l'élément reste visible, donc réessayable."""
    mount = mount or config.library.current
    if not ID_RE.match(item_id):
        return False
    root = folder(mount)
    known = os.path.lexists(root / item_id) or os.path.lexists(root / f"{item_id}.json")
    _remove(root / item_id)
    for leftover in (f"{item_id}.json", f"{item_id}.json.tmp"):
        try:
            (root / leftover).unlink()
        except OSError:
            pass
    return known


def purge_many(ids, mount=None):
    """Supprime définitivement plusieurs éléments sans s'arrêter au premier échec -> (supprimés, introuvables, en échec)."""
    done, missing, failed = [], [], []
    for item_id in dict.fromkeys(ids):                      # doublons ignorés, ordre conservé
        try:
            (done if purge(item_id, mount) else missing).append(item_id)
        except OSError:
            failed.append(item_id)
    return done, missing, failed


def restore_many(ids, mount=None):
    """Restaure plusieurs éléments sans s'arrêter au premier échec -> ({id: chemin}, introuvables, en échec)."""
    done, missing, failed = {}, [], []
    for item_id in dict.fromkeys(ids):
        try:
            path = restore(item_id, mount)
        except OSError:
            failed.append(item_id)
            continue
        if path is None:
            missing.append(item_id)
        else:
            done[item_id] = path
    return done, missing, failed


def empty(mount=None):
    """Vide la corbeille -> (nombre d'éléments supprimés, nombre en échec). Un élément bloqué n'empêche pas de supprimer les autres."""
    done, _missing, failed = purge_many([e["id"] for e in scan(mount)], mount)
    root = folder(mount)
    try:                                                    # résidus d'écritures interrompues (« .json.tmp »)
        for name in os.listdir(root):
            if name.endswith(".json.tmp"):
                try:
                    (root / name).unlink()
                except OSError:
                    pass
    except OSError:
        pass
    return len(done), len(failed)


def purge_expired(mount=None):
    """Supprime les éléments plus vieux que BIBLIO_TRASH_DAYS (0 : rien) -> nombre d'éléments supprimés."""
    if not config.TRASH_DAYS:
        return 0
    limit = time.time() - config.TRASH_DAYS * 86400
    expired = [e["id"] for e in scan(mount) if e["at"] < limit]
    return len(purge_many(expired, mount)[0])
