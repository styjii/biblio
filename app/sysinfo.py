"""Informations système du tableau de bord : mémoire et disques."""

import os
import re
import shutil
import subprocess
import sys
import threading
import time

from app import config
from app.utils import fmt_size


class SystemInfo:
    """Mémoire de l'appareil et capacité des disques configurés (BIBLIO_DISKS)."""

    @staticmethod
    def _mem_linux():
        """(total, disponible) lus dans /proc/meminfo (Linux, Android/Termux), ou None."""
        info = {}
        try:
            with open("/proc/meminfo", encoding="ascii", errors="replace") as f:
                for line in f:
                    key, _, rest = line.partition(":")
                    parts = rest.split()
                    if parts and parts[0].isdigit():
                        info[key] = int(parts[0]) * 1024      # valeurs en Kio
        except OSError:
            return None
        total = info.get("MemTotal")
        avail = info.get("MemAvailable")
        if avail is None and total:                           # très vieux noyaux
            avail = info.get("MemFree", 0) + info.get("Buffers", 0) + info.get("Cached", 0)
        return (total, avail) if total and avail is not None else None

    @staticmethod
    def _mem_windows():
        """(total, disponible) via GlobalMemoryStatusEx (Windows, bibliothèque standard : ctypes), ou None."""
        if os.name != "nt":
            return None
        try:
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]

            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return int(status.ullTotalPhys), int(status.ullAvailPhys)
        except (OSError, AttributeError, ValueError):
            return None

    @staticmethod
    def _run(*cmd):
        """Sortie texte d'une commande système (2 s maximum), ou chaîne vide."""
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=2, check=False).stdout
        except (OSError, subprocess.SubprocessError):
            return ""

    @classmethod
    def _mem_macos(cls):
        """(total, disponible) via sysctl et vm_stat (macOS) : libre + inactif + spéculatif + purgeable."""
        if sys.platform != "darwin":
            return None
        total = cls._run("sysctl", "-n", "hw.memsize").strip()
        out = cls._run("vm_stat")
        if not total.isdigit() or not out:
            return None
        page = 4096
        m = re.search(r"page size of (\d+) bytes", out)
        if m:
            page = int(m.group(1))
        pages = {}
        for line in out.splitlines():
            key, _, val = line.partition(":")
            val = val.strip().rstrip(".")
            if val.isdigit():
                pages[key.strip().lower()] = int(val)
        free = sum(pages.get(k, 0) for k in ("pages free", "pages inactive", "pages speculative", "pages purgeable"))
        return int(total), free * page

    @classmethod
    def _mem_bsd(cls):
        """(total, disponible) via sysctl (FreeBSD, OpenBSD, NetBSD…), ou None."""
        if "bsd" not in sys.platform:
            return None
        total = cls._run("sysctl", "-n", "hw.physmem").strip()
        page = cls._run("sysctl", "-n", "hw.pagesize").strip()
        free = cls._run("sysctl", "-n", "vm.stats.vm.v_free_count").strip()
        inactive = cls._run("sysctl", "-n", "vm.stats.vm.v_inactive_count").strip() or "0"
        if total.isdigit() and page.isdigit() and free.isdigit() and inactive.isdigit():
            return int(total), (int(free) + int(inactive)) * int(page)
        return None

    @staticmethod
    def _mem_sysconf():
        """(total, disponible) via sysconf (Unix) : repli, ne tient pas compte du cache récupérable."""
        try:
            page = os.sysconf("SC_PAGE_SIZE")
            return page * os.sysconf("SC_PHYS_PAGES"), page * os.sysconf("SC_AVPHYS_PAGES")
        except (ValueError, OSError, AttributeError):
            return None

    @staticmethod
    def _mem_psutil():
        """(total, disponible) via psutil s'il est installé (dernier recours, toutes plateformes), ou None."""
        try:
            import psutil
            vm = psutil.virtual_memory()
            return int(vm.total), int(vm.available)
        except Exception:                                      # absent, ou plateforme non prise en charge
            return None

    @classmethod
    def memory(cls):
        """Mémoire de l'appareil (octets) ou None. « Libre » = mémoire disponible (cache récupérable inclus) :
        MemAvailable sous Linux, GlobalMemoryStatusEx sous Windows, vm_stat sous macOS, sysctl sous BSD.
        Chaque lecteur est essayé tour à tour : le premier qui répond l'emporte."""
        for reader in (cls._mem_linux, cls._mem_windows, cls._mem_macos, cls._mem_bsd, cls._mem_sysconf, cls._mem_psutil):
            try:
                result = reader()
            except Exception:                                  # un lecteur défaillant ne doit jamais casser la page
                result = None
            if result and result[0] and result[1] is not None:
                total, avail = result
                break
        else:
            return None
        avail = max(0, min(avail, total))
        used = total - avail
        return {"total": total, "used": used, "free": avail, "percent": round(used * 100 / total, 1),
                "total_h": fmt_size(total), "used_h": fmt_size(used), "free_h": fmt_size(avail)}

    @staticmethod
    def volume(path):
        """Capacité du volume qui contient `path` : champs `total`, `used`, `free`… ou `error` s'il est illisible."""
        try:
            u = shutil.disk_usage(path)
        except FileNotFoundError:
            return {"error": "Introuvable (non monté ?)"}
        except PermissionError:
            return {"error": "Accès refusé"}
        except OSError as e:
            return {"error": e.strerror or "Illisible"}
        return {"total": u.total, "used": u.used, "free": u.free,
                "percent": round(u.used * 100 / u.total, 1) if u.total else 0.0,
                "total_h": fmt_size(u.total), "used_h": fmt_size(u.used), "free_h": fmt_size(u.free)}

    @staticmethod
    def _device(path):
        try:
            return os.stat(path).st_dev
        except OSError:
            return None

    @classmethod
    def storage(cls):
        """Stockage des chemins du .env, sans double comptage :

        - une ligne par chemin configuré, avec son espace libre ;
        - le dossier courant, déjà rattaché à l'un de ces chemins (il est dedans, ou sur le même volume), n'est pas
          recompté comme un volume : sa taille est une part du volume (`folder`, en octets de contenu) ;
          s'il est seul sur son volume, il apparaît comme une ligne à part ;
        - l'espace libre total additionne chaque volume une seule fois (deux chemins du même volume = un seul volume)."""
        mounts = list(config.library.mounts)
        launch = config.library.launch
        main = [m for m in mounts if m.configured] or mounts    # sans BIBLIO_DISKS, le dossier courant est le seul chemin
        rows, seen_dev = [], {}
        for m in main:
            row = {"id": m.id, "path": m.shown, "label": m.name, "current": m.launch}
            vol = cls.volume(m.path)
            row.update(vol)
            if "error" not in vol:
                dev = cls._device(m.path)
                if dev in seen_dev:
                    row["same_volume_as"] = seen_dev[dev]
                elif dev is not None:
                    seen_dev[dev] = m.name
                try:   # même volume que « / » : le disque n'est probablement pas monté
                    row["system"] = dev == os.stat("/").st_dev and os.path.realpath(m.path) != "/"
                except OSError:
                    row["system"] = False
                row["_counted"] = "same_volume_as" not in row
            rows.append(row)
        # dossier courant : rattaché à un chemin existant ou volume à part
        if launch is not None and launch not in main:
            host = cls._host_row(launch, main, rows)
            if host is not None:
                host["folder"] = cls._folder_info(launch, host)
            else:
                row = {"id": launch.id, "path": launch.shown, "label": launch.name, "current": True}
                row.update(cls.volume(launch.path))
                row["_counted"] = "error" not in row
                rows.insert(0, row)
        free_total = sum(r["free"] for r in rows if r.pop("_counted", False))
        return {"disks": rows, "free_total": free_total, "free_total_h": fmt_size(free_total),
                "volumes": sum(1 for r in rows if "error" not in r and "same_volume_as" not in r)}

    @classmethod
    def _host_row(cls, launch, main, rows):
        """Ligne du chemin configuré auquel le dossier courant est rattaché, ou None."""
        by_id = {r["id"]: r for r in rows}
        target = os.path.realpath(launch.path)
        best = None
        for m in main:
            base = os.path.realpath(m.path)
            try:
                inside = os.path.commonpath([target, base]) == base
            except ValueError:
                inside = False
            if inside and (best is None or len(str(m.path)) > len(str(best.path))):
                best = m
        if best is None:
            dev = cls._device(launch.path)
            best = next((m for m in main if dev is not None and cls._device(m.path) == dev), None)
        return by_id.get(best.id) if best else None

    @staticmethod
    def _folder_info(launch, host):
        size = folder_sizes.get(launch.path)
        info = {"name": launch.name, "path": str(launch.path), "computing": size["running"],
                "bytes": size["bytes"], "files": size["files"]}
        if size["bytes"] is not None:
            info["bytes_h"] = fmt_size(size["bytes"])
            if host.get("total"):
                info["percent"] = round(min(size["bytes"], host["total"]) * 100 / host["total"], 2)
        return info


class FolderSizes:
    """Taille du contenu d'un dossier, calculée en arrière-plan (un parcours peut durer) et mise en cache.
    Les liens symboliques ne sont pas suivis : un fichier n'est compté qu'une fois."""
    TTL = 300

    def __init__(self):
        self._lock = threading.Lock()
        self._cache = {}

    def get(self, path):
        """-> {"bytes", "files", "running"} ; `bytes` vaut None tant que le premier calcul n'a rien trouvé."""
        key = str(path)
        with self._lock:
            entry = self._cache.get(key)
            if entry is None or (not entry["running"] and time.time() - entry["at"] > self.TTL):
                entry = {"bytes": entry["bytes"] if entry else None, "files": entry["files"] if entry else 0,
                         "at": time.time(), "running": True}
                self._cache[key] = entry
                threading.Thread(target=self._scan, args=(key,), daemon=True).start()
            return {k: entry[k] for k in ("bytes", "files", "running")}

    def _scan(self, key):
        total = files = 0
        pending = [key]
        while pending:
            try:
                with os.scandir(pending.pop()) as it:
                    for ent in it:
                        try:
                            if ent.is_symlink():
                                continue
                            if ent.is_dir(follow_symlinks=False):
                                pending.append(ent.path)
                            elif ent.is_file(follow_symlinks=False):
                                total += ent.stat(follow_symlinks=False).st_size
                                files += 1
                        except OSError:
                            continue
            except OSError:
                continue
        with self._lock:
            self._cache[key].update(bytes=total, files=files, at=time.time(), running=False)


folder_sizes = FolderSizes()
