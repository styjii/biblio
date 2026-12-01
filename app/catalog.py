"""Catalogue par catégorie : les fichiers de chaque catégorie de la barre latérale, dans TOUS les dossiers d'entrée accessibles.

Un parcours par dossier d'entrée (récursif, sans les dossiers cachés ni la corbeille) classe chaque fichier avec la règle commune
de l'application (`filesystem.category_of`) ; le résultat est gardé quelques secondes : passer d'une catégorie à l'autre ne relance
donc aucun parcours. Toute action qui modifie les fichiers (envoi, suppression, renommage, corbeille…) l'invalide (`invalidate`).

Garde-fous : dossier illisible -> ignoré et compté ; disque trop gros ou trop lent -> parcours interrompu (`truncated`), le début
reste affiché ; dossier d'entrée imbriqué dans un autre -> il n'est parcouru qu'une fois ; raccourcis (liens) suivis sans boucle.
"""

import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from app import config
from app.filesystem import CATEGORIES, category_of
from app.media import media
from app.utils import natural_key

TTL = 20                # secondes pendant lesquelles un parcours reste valable
MAX_FILES = 60000       # fichiers examinés au plus par dossier d'entrée
MAX_SECONDS = 20.0      # durée maximale d'un parcours


@dataclass
class MountScan:
    """Résultat du parcours d'un dossier d'entrée : fichiers par catégorie (ordre naturel du chemin)."""
    files: dict = field(default_factory=lambda: {key: [] for key in CATEGORIES})
    denied: int = 0         # dossiers illisibles, ignorés
    truncated: bool = False
    at: float = 0.0

    @property
    def total(self):
        return sum(len(v) for v in self.files.values())


_cache = {}                 # id du dossier d'entrée -> MountScan
_lock = threading.Lock()


def invalidate():
    """Oublie tous les parcours (les fichiers viennent de changer)."""
    with _lock:
        _cache.clear()


def _realpath(path):
    try:
        return os.path.realpath(path)
    except OSError:
        return str(path)


def _scan(mount):
    result = MountScan(at=time.monotonic())
    deadline = result.at + MAX_SECONDS
    skip = {_realpath(m.path) for m in config.library.mounts if m.id != mount.id}   # autres dossiers d'entrée (imbriqués) : parcourus pour eux-mêmes
    seen = set()
    examined = 0
    stack = [mount.path]
    env_path = config.ENV_PATH                         # le .env (jeton, mot de passe) n'est jamais listé
    env_name = env_path.name if env_path is not None else None
    while stack:
        folder = stack.pop()
        real = _realpath(folder)
        if real in seen:                                  # raccourci qui reboucle sur un dossier déjà vu
            continue
        seen.add(real)
        files = []
        try:
            with os.scandir(folder) as it:
                for entry in it:
                    name = entry.name
                    try:
                        if entry.is_dir():                # is_dir() suit les liens symboliques, comme la liste des fichiers
                            if not name.startswith(".") and _realpath(entry.path) not in skip:
                                stack.append(Path(entry.path))
                        elif entry.is_file():
                            path = Path(entry.path)
                            if env_name == name and config.paths.is_env_file(path):
                                continue
                            files.append(path)
                    except OSError:
                        continue
        except OSError:
            result.denied += 1
            continue
        examined += len(files)
        hidden = media.attached_subtitles(files)           # sous-titres d'une vidéo du dossier : ouverts depuis le lecteur, pas listés
        for path in files:
            if path not in hidden:
                result.files[category_of(path)].append(path)
        if examined >= MAX_FILES or time.monotonic() > deadline:
            result.truncated = bool(stack)
            break
    for items in result.files.values():
        items.sort(key=lambda p: [natural_key(Path(part)) for part in p.relative_to(mount.path).parts])
    return result


def scan(mount):
    """Parcours (mis en cache) d'un dossier d'entrée disponible."""
    with _lock:
        hit = _cache.get(mount.id)
        if hit is not None and time.monotonic() - hit.at < TTL:
            return hit
        result = _scan(mount)                              # sous verrou : deux onglets ne parcourent pas deux fois le même disque
        _cache[mount.id] = result
        return result
