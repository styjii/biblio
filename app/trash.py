"""Corbeille : la suppression déplace l'élément au lieu de l'effacer (réglage BIBLIO_TRASH du .env).

Chaque dossier d'entrée a sa corbeille : `<dossier d'entrée>/.corbeille/`, sur le même volume (le déplacement est un simple
renommage, immédiat même pour un gros dossier). Un élément supprimé devient deux entrées :
    .corbeille/<id>        l'élément lui-même (fichier, dossier ou raccourci), renommé en <id> : aucun conflit de nom
    .corbeille/<id>.json   {"name", "path", "dir", "size", "at"} : nom d'origine, chemin d'origine (relatif au dossier d'entrée),
                           type, taille (fichiers) et date de suppression
`<id>` = « <millisecondes>-<6 hexa> ». Le dossier `.corbeille` n'est atteignable par aucune route ordinaire
(config.PathGuard.resolve le refuse, la liste et l'archive ZIP l'ignorent) : on le lit et on le vide ici seulement."""

import json
import os
import re
import secrets
import shutil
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
    """Nombre d'éléments (fiches) dans la corbeille : une simple lecture de dossier, assez légère pour la barre latérale."""
    try:
        return sum(1 for n in os.listdir(folder(mount)) if n.endswith(".json"))
    except OSError:
        return 0


def has_items(mount=None):
    return count(mount) > 0


def visible(mount=None):
    """La corbeille est proposée dans l'interface : réglage actif, ou éléments déjà présents à restaurer."""
    return enabled() or has_items(mount)


def _remove(p):
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
    elif os.path.lexists(p):
        os.unlink(p)


def _size(p):
    try:
        return p.stat().st_size if p.is_file() else None
    except OSError:
        return None


def send(p, mount=None):
    """Déplace `p` (chemin logique sous le dossier d'entrée) dans la corbeille -> entrée {id, name, path, dir, size, at}.
    Lève OSError si le déplacement est impossible (l'élément reste alors à sa place)."""
    mount = mount or config.library.current
    root = folder(mount)
    root.mkdir(exist_ok=True)
    item_id = f"{int(time.time() * 1000)}-{secrets.token_hex(3)}"
    meta = {"id": item_id, "name": p.name, "path": p.relative_to(mount.path).as_posix(),
            "dir": p.is_dir() and not p.is_symlink(), "size": _size(p), "at": time.time()}
    shutil.move(str(p), str(root / item_id))
    try:
        (root / f"{item_id}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    except OSError:
        shutil.move(str(root / item_id), str(p))        # sans sa fiche l'élément serait introuvable : on annule
        raise
    return meta


def entries(mount=None):
    """Contenu de la corbeille, du plus récent au plus ancien. Les fiches orphelines (élément disparu) sont nettoyées."""
    root = folder(mount)
    found = []
    try:
        names = os.listdir(root)
    except OSError:
        return found
    for name in names:
        if not name.endswith(".json") or not ID_RE.match(name[:-5]):
            continue
        item_id = name[:-5]
        try:
            meta = json.loads((root / name).read_text(encoding="utf-8"))
            if not isinstance(meta, dict) or not isinstance(meta.get("name"), str) or not isinstance(meta.get("path"), str):
                raise ValueError
        except (OSError, ValueError):
            continue
        if not os.path.lexists(root / item_id):
            try:
                (root / name).unlink()
            except OSError:
                pass
            continue
        found.append({"id": item_id, "name": meta["name"], "path": meta["path"], "dir": bool(meta.get("dir")),
                      "size": meta.get("size") if isinstance(meta.get("size"), int) else None,
                      "at": float(meta.get("at") or 0)})
    found.sort(key=lambda e: -e["at"])
    return found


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
    """Remet l'élément à son emplacement d'origine (dossiers recréés si besoin, nom adapté s'il est pris) -> chemin relatif final,
    ou None si l'élément n'existe pas. Lève OSError si la remise échoue."""
    mount = mount or config.library.current
    if not ID_RE.match(item_id):
        return None
    meta = next((e for e in entries(mount) if e["id"] == item_id), None)
    if meta is None:
        return None
    dest = Path(os.path.normpath(mount.path / meta["path"]))
    try:
        parts = dest.relative_to(mount.path).parts
    except ValueError:
        parts = ()
    if not parts or parts[0] == config.TRASH_DIR:           # fiche altérée : on restaure à la racine plutôt que de sortir du dossier d'entrée
        dest = mount.path / meta["name"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest = _free_name(dest)
    root = folder(mount)
    shutil.move(str(root / item_id), str(dest))
    try:
        (root / f"{item_id}.json").unlink()
    except OSError:
        pass
    return dest.relative_to(mount.path).as_posix()


def purge(item_id, mount=None):
    """Supprime définitivement un élément de la corbeille -> vrai s'il existait."""
    mount = mount or config.library.current
    if not ID_RE.match(item_id):
        return False
    root = folder(mount)
    known = os.path.lexists(root / item_id) or os.path.exists(root / f"{item_id}.json")
    _remove(root / item_id)
    try:
        (root / f"{item_id}.json").unlink()
    except OSError:
        pass
    return known


def empty(mount=None):
    """Vide la corbeille -> nombre d'éléments supprimés."""
    count = 0
    for e in entries(mount):
        if purge(e["id"], mount):
            count += 1
    return count


def purge_expired(mount=None):
    """Supprime les éléments plus vieux que BIBLIO_TRASH_DAYS (0 : rien) -> nombre d'éléments supprimés."""
    if not config.TRASH_DAYS:
        return 0
    limit = time.time() - config.TRASH_DAYS * 86400
    count = 0
    for e in entries(mount):
        if e["at"] and e["at"] < limit and purge(e["id"], mount):
            count += 1
    return count
