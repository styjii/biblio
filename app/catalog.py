"""Index des fichiers : tous les fichiers des dossiers d'entrée configurés, enregistrés dans un fichier JSON (`config.INDEX_PATH`).

Les catégories de la barre latérale (Documents, Images, Vidéos, Musique, Autres) se lisent dans cet index : ouvrir ou changer de
catégorie ne parcourt JAMAIS le disque. Le parcours complet n'a lieu que :
  - au premier démarrage, si le fichier JSON n'existe pas (ou est illisible) ;
  - quand l'utilisateur clique sur « Mettre à jour les fichiers » (POST /index/refresh).
Il s'exécute dans un fil à part, avec un état de progression (`status`) que la page interroge.

Périmètre strict : seuls les dossiers d'entrée de `config.library.mounts` (les chemins du .env : `BIBLIO_DISKS`, ou le dossier passé
au lancement) sont parcourus. Jamais le reste du système : un chemin absent est ignoré, un raccourci (lien) qui mène hors du dossier
d'entrée n'est pas suivi, un dossier d'entrée imbriqué dans un autre n'est parcouru qu'une fois, un chemin n'est enregistré qu'une fois.
Profondeur : au plus `config.INDEX_DEPTH` niveaux de sous-dossiers sous chaque dossier d'entrée (BIBLIO_INDEX_DEPTH dans le .env, 3 par défaut,
0 = la racine seule) ; ce qui est plus profond n'est ni parcouru ni indexé (les fichiers de ces dossiers restent accessibles par « Mes fichiers »).
La profondeur est enregistrée dans le JSON : si le réglage change, l'index est considéré comme périmé et recréé au démarrage.
Classement des fichiers : `filesystem.category_of` (une seule règle pour toute l'application).

Format du JSON :
    {"version": 1, "updated": <secondes>, "depth": <profondeur du parcours>,
     "roots": {"<id>": {"name", "path", "scanned", "available", "denied", "truncated"}},
     "files": [{"path": "<chemin absolu>", "name", "ext", "category", "root": "<id>"}, ...]}    # trié, sans doublon
"""

import json
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from app import config
from app.filesystem import CATEGORIES, category_of
from app.media import media
from app.utils import atomic_write, natural_key

VERSION = 1
MAX_FILES = 200000      # fichiers examinés au plus par dossier d'entrée (garde-fou)
MAX_SECONDS = 600.0     # durée maximale du parcours d'un dossier d'entrée


@dataclass
class MountScan:
    """Ce que l'index sait d'un dossier d'entrée : fichiers par catégorie (ordre naturel du chemin)."""
    files: dict = field(default_factory=lambda: {key: [] for key in CATEGORIES})
    denied: int = 0         # dossiers illisibles, ignorés lors du dernier parcours
    truncated: bool = False
    indexed: bool = False   # faux : ce dossier d'entrée n'a pas (encore) été parcouru (ajouté au .env, ou absent lors de la mise à jour)
    scanned: float = 0.0

    @property
    def total(self):
        return sum(len(v) for v in self.files.values())


def _realpath(path):
    try:
        return os.path.realpath(path)
    except OSError:
        return str(path)


def _inside(path, base):
    try:
        return os.path.commonpath([path, base]) == base
    except ValueError:
        return False


class FileIndex:
    def __init__(self):
        self._lock = threading.Lock()           # données chargées et état
        self._job = threading.Lock()            # un seul parcours à la fois
        self._scans = {}                        # id du dossier d'entrée -> MountScan
        self._updated = 0.0
        self._exists = False
        self._status = {"running": False}

    # ---------- lecture ----------
    def start(self):
        """Au démarrage : charge le JSON ; sans fichier (première initialisation), lance le premier parcours en arrière-plan."""
        if not self._load():
            self.refresh()

    def _load(self):
        try:
            data = json.loads(config.INDEX_PATH.read_text(encoding="utf-8"))
            if data.get("version") != VERSION or data.get("depth") != config.INDEX_DEPTH:
                return False                                      # autre format, ou parcours fait avec une autre profondeur : recréé
            roots, entries = data["roots"], data["files"]
            scans = {}
            for mount in config.library.mounts:                  # seuls les dossiers d'entrée configurés comptent : le reste du JSON est ignoré
                meta = roots.get(mount.id)
                if meta is not None and meta.get("path") == str(mount.path):
                    scans[mount.id] = MountScan(denied=int(meta.get("denied", 0)), truncated=bool(meta.get("truncated")),
                                                indexed=bool(meta.get("available")), scanned=float(meta.get("scanned", 0)))
            bases = {m.id: _realpath(m.path) for m in config.library.mounts}
            real_dirs = {}                                        # dossier -> chemin réel : un « realpath » par dossier et non par fichier (démarrage très long sur un gros index)

            def real_of(path):
                parent, name = os.path.split(str(path))
                real = real_dirs.get(parent)
                if real is None:
                    real = real_dirs[parent] = _realpath(parent)
                candidate = os.path.join(real, name)
                return _realpath(candidate) if os.path.islink(candidate) else candidate       # un fichier qui est lui-même un lien est résolu

            for e in entries:
                scan = scans.get(e["root"])
                if scan is None or e["category"] not in scan.files or not _inside(real_of(e["path"]), bases[e["root"]]):
                    continue                                      # entrée étrangère ou JSON modifié à la main : ignorée
                scan.files[e["category"]].append(Path(e["path"]))
            updated = float(data["updated"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return False                                          # absent ou abîmé : recréé par un parcours complet
        with self._lock:
            self._scans, self._updated, self._exists = scans, updated, True
        return True

    def scan(self, mount):
        """Contenu de l'index pour un dossier d'entrée (vide, `indexed=False`, s'il n'y figure pas)."""
        with self._lock:
            return self._scans.get(mount.id) or MountScan()

    def summary(self):
        """-> (fichiers indexés, date de la dernière mise à jour) ; (0, 0) sans index."""
        with self._lock:
            return sum(s.total for s in self._scans.values()), (self._updated if self._exists else 0.0)

    def status(self):
        with self._lock:
            return dict(self._status)

    # ---------- mise à jour ----------
    def refresh(self):
        """Lance un parcours complet des dossiers d'entrée configurés (fil d'arrière-plan). Faux s'il y en a déjà un en cours."""
        if not self._job.acquire(blocking=False):
            return False
        with self._lock:
            self._status = {"running": True, "started": time.time(), "files": 0, "folders": 0, "current": "", "done": False}
        threading.Thread(target=self._run, name="biblio-index", daemon=True).start()
        return True

    def _progress(self, **values):
        with self._lock:
            self._status.update(values)

    def _run(self):
        try:
            result = self._rebuild()
            self._progress(running=False, done=True, ok=True, finished=time.time(), **result)
        except Exception as e:                                    # ne jamais laisser le bouton bloqué sur « en cours »
            self._progress(running=False, done=True, ok=False, finished=time.time(), error=f"{type(e).__name__}: {e}")
        finally:
            self._job.release()

    def _rebuild(self):
        with self._lock:
            first = not self._exists
            before = {str(p) for s in self._scans.values() for files in s.files.values() for p in files}
        entries, roots, seen, counted = [], {}, set(), {"files": 0, "folders": 0}
        for mount in list(config.library.mounts):
            meta = {"name": mount.name, "path": str(mount.path), "scanned": time.time(), "available": mount.available,
                    "denied": 0, "truncated": False}
            roots[mount.id] = meta
            if not mount.available:                               # chemin invalide ou disque absent : ignoré, jamais parcouru
                continue
            self._progress(current=mount.name)
            found = self._walk(mount, meta, counted)
            found.sort(key=lambda p: [natural_key(Path(part)) for part in p.relative_to(mount.path).parts])
            for p in found:
                key = str(p)
                if key in seen:                                   # chemins qui se chevauchent : un fichier n'est enregistré qu'une fois
                    continue
                seen.add(key)
                entries.append({"path": key, "name": p.name, "ext": p.suffix[1:].casefold(), "category": category_of(p), "root": mount.id})
        data = {"version": VERSION, "updated": time.time(), "depth": config.INDEX_DEPTH, "roots": roots, "files": entries}
        atomic_write(config.INDEX_PATH, json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        self._publish(entries, roots, data["updated"])
        removed, added = before - seen, seen - before
        gone = {os.path.basename(p) for p in removed}
        moved = {p for p in added if os.path.basename(p) in gone}      # même nom ailleurs : fichier déplacé
        return {"total": len(entries), "added": len(added) - len(moved), "removed": len(removed) - len(moved),
                "moved": len(moved), "first": first}

    def _publish(self, entries, roots, updated):
        """Remplace d'un coup les données en mémoire (les pages en cours de lecture gardent leur ancienne vue)."""
        scans = {m.id: MountScan(denied=roots[m.id]["denied"], truncated=roots[m.id]["truncated"],
                                 indexed=roots[m.id]["available"], scanned=roots[m.id]["scanned"])
                 for m in config.library.mounts}
        for e in entries:
            scans[e["root"]].files[e["category"]].append(Path(e["path"]))
        with self._lock:
            self._scans, self._updated, self._exists = scans, updated, True

    def _walk(self, mount, meta, counted):
        """Fichiers d'UN dossier d'entrée, sur `config.INDEX_DEPTH` niveaux de sous-dossiers au plus, sans en sortir (ni dossiers cachés, ni corbeille)."""
        base = _realpath(mount.path)
        skip = {_realpath(m.path) for m in config.library.mounts if m.id != mount.id}   # dossiers d'entrée imbriqués : parcourus pour eux-mêmes
        deadline = time.monotonic() + MAX_SECONDS
        env_path = config.ENV_PATH                                # le .env (jeton, mot de passe) n'est jamais listé
        env_name = env_path.name if env_path is not None else None
        seen, result, stack, examined = set(), [], [(mount.path, 0)], 0      # pile de (dossier, profondeur)
        while stack:
            folder, depth = stack.pop()
            real = _realpath(folder)
            if real in seen:                                      # raccourci qui reboucle sur un dossier déjà vu
                continue
            seen.add(real)
            files = []
            try:
                with os.scandir(folder) as it:
                    for entry in it:
                        name = entry.name
                        try:
                            if entry.is_dir():
                                target = _realpath(entry.path)
                                if depth < config.INDEX_DEPTH and not name.startswith(".") and target not in skip and _inside(target, base):   # un lien vers l'extérieur n'est pas suivi
                                    stack.append((Path(entry.path), depth + 1))
                            elif entry.is_file():
                                path = Path(entry.path)
                                if env_name == name and config.paths.is_env_file(path):
                                    continue
                                files.append(path)
                        except OSError:
                            continue
            except OSError:
                meta["denied"] += 1
                continue
            examined += len(files)
            hidden = media.attached_subtitles(files)              # sous-titres d'une vidéo du dossier : ouverts depuis le lecteur, pas listés
            result.extend(p for p in files if p not in hidden)
            counted["files"] += len(files)
            counted["folders"] += 1
            self._progress(files=counted["files"], folders=counted["folders"])
            if examined >= MAX_FILES or time.monotonic() > deadline:
                meta["truncated"] = bool(stack)
                break
        return result


index = FileIndex()
