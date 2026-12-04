"""Médias : miniatures et durées (ffmpeg), tags audio, pochettes, sous-titres."""

import hashlib
import json
import re
import subprocess
import threading
from html import escape

from app import config
from app.filesystem import kind_of, rel_of
from app.utils import natural_key


class MediaLibrary:
    """Extraction d'informations sur les vidéos et les pistes audio (ffmpeg / ffprobe), avec caches en mémoire et sur disque."""
    SUB_TYPES = {".srt", ".vtt"}
    LANGS = {"fr": "Français", "en": "English", "ar": "Arabe", "es": "Español", "de": "Deutsch", "it": "Italiano"}
    COVER_NAMES = {"cover", "folder", "front", "album", "albumart", "artwork"}
    COVER_EXT = {".jpg", ".jpeg", ".png", ".webp"}
    MAX_AUDIO_CACHE = 5000
    EMPTY_AUDIO = {"duration": None, "title": "", "artist": "", "album": "", "embedded": False, "bitrate": None}

    def __init__(self, cache_dir, ffmpeg, ffprobe, max_parallel=2):
        self.cache_dir = cache_dir
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe
        self.semaphore = threading.Semaphore(max_parallel)   # limite les processus ffmpeg simultanés
        self._durations = {}
        self._video = {}
        self._audio = {}
        self._failed = set()

    # --- utilitaires ---
    @staticmethod
    def key(p, mount=None):
        """Clé stable d'un média (dossier servi + chemin), utilisée côté navigateur pour mémoriser la lecture.
        `mount` : dossier d'entrée du fichier, s'il n'est pas le dossier actif (vue par catégorie)."""
        if mount is None:
            return escape(f"{config.library.root_id}:{rel_of(p)}", quote=True)
        return escape(f"{mount.id}:{p.relative_to(mount.path).as_posix()}", quote=True)

    @staticmethod
    def _signature(path):
        st = path.stat()
        return str(path), st.st_mtime_ns, st.st_size

    @staticmethod
    def _tag(tags, *names):
        low = {str(k).lower(): v for k, v in (tags or {}).items()}
        for n in names:
            v = low.get(n)
            if v is not None and str(v).strip():
                return str(v).strip()
        return ""

    # --- durées et miniatures ---
    def duration(self, path):
        """Durée en secondes (ffprobe), None si indisponible. Mise en cache."""
        if not self.ffprobe:
            return None
        key = self._signature(path)
        if key in self._durations:
            return self._durations[key]
        try:
            out = subprocess.run(
                [self.ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
                capture_output=True, text=True, timeout=20, **config.SUBPROCESS_FLAGS)
            value = float(out.stdout.strip())
        except (ValueError, subprocess.SubprocessError, OSError):
            value = None
        self._durations[key] = value
        return value

    def video_info(self, path):
        """Largeur, hauteur (après rotation éventuelle) et durée d'une vidéo, mesurées par ffprobe : {"w", "h", "duration"}, ou None si
        indisponible. Mises en cache (clé : chemin, date et taille du fichier)."""
        if not self.ffprobe:
            return None
        try:
            key = self._signature(path)
        except OSError:
            return None
        if key in self._video:
            return self._video[key]
        info = None
        try:
            out = subprocess.run(
                [self.ffprobe, "-v", "error", "-select_streams", "v:0", "-print_format", "json",
                 "-show_entries", "stream=width,height:stream_side_data=rotation:stream_tags=rotate:format=duration", str(path)],
                capture_output=True, text=True, timeout=20, **config.SUBPROCESS_FLAGS)
            j = json.loads(out.stdout or "{}")
            stream = (j.get("streams") or [{}])[0]
            width, height = int(stream.get("width") or 0), int(stream.get("height") or 0)
            rotation = (stream.get("tags") or {}).get("rotate")
            for side in stream.get("side_data_list") or []:
                rotation = side.get("rotation", rotation)
            if rotation is not None and abs(int(float(rotation))) % 180 == 90:
                width, height = height, width
            duration = float((j.get("format") or {}).get("duration") or 0)
            if width > 0 and height > 0 and duration > 0:
                info = {"w": width, "h": height, "duration": duration}
        except (ValueError, TypeError, subprocess.SubprocessError, OSError):
            info = None
        if len(self._video) > self.MAX_AUDIO_CACHE:
            self._video.clear()
        self._video[key] = info
        return info

    def _cached_image(self, key, attempts):
        """Image JPEG en cache : `attempts(tmp)` donne les commandes ffmpeg à essayer pour la produire (None si toutes échouent)."""
        out = self.cache_dir / f"{key}.jpg"
        if out.exists():
            return out
        if key in self._failed:
            return None
        with self.semaphore:
            if out.exists():
                return out
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_dir / f"{key}.tmp.jpg"
            for command in attempts(tmp):
                try:
                    subprocess.run(command, capture_output=True, timeout=40, **config.SUBPROCESS_FLAGS)
                except (subprocess.SubprocessError, OSError):
                    continue
                if tmp.exists() and tmp.stat().st_size > 0:
                    tmp.replace(out)
                    return out
            self._failed.add(key)
        return None

    def thumbnail(self, path):
        """Miniature JPEG d'une vidéo (ffmpeg), None si impossible."""
        if not self.ffmpeg:
            return None
        _, mtime, size = self._signature(path)
        key = hashlib.sha1(f"{path}|{mtime}|{size}".encode()).hexdigest()

        def attempts(tmp):
            dur = self.duration(path)
            for ss in ([max(dur * 0.1, 1.0)] if dur else []) + [0.0]:
                yield [self.ffmpeg, "-v", "error", "-y", "-ss", f"{ss:.2f}", "-i", str(path),
                       "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "5", str(tmp)]

        return self._cached_image(key, attempts)

    def image_thumbnail(self, path):
        """Miniature JPEG d'une image (ffmpeg), None si impossible (format inconnu de ffmpeg, ffmpeg absent)."""
        if not self.ffmpeg:
            return None
        _, mtime, size = self._signature(path)
        key = hashlib.sha1(f"image|{path}|{mtime}|{size}".encode()).hexdigest()

        def attempts(tmp):
            yield [self.ffmpeg, "-v", "error", "-y", "-i", str(path), "-frames:v", "1",
                   "-vf", "scale='min(480,iw)':-2", "-q:v", "5", str(tmp)]

        return self._cached_image(key, attempts)

    # --- audio ---
    def audio_info(self, path):
        """Durée, titre, artiste, album, débit d'un fichier audio (ffprobe), mis en cache.
        Sans ffprobe ou si le fichier est illisible : valeurs vides, le lecteur se rabat sur le nom du fichier."""
        if not self.ffprobe:
            return dict(self.EMPTY_AUDIO)
        try:
            key = self._signature(path)
        except OSError:
            return dict(self.EMPTY_AUDIO)
        if key in self._audio:
            return self._audio[key]
        info = dict(self.EMPTY_AUDIO)
        try:
            out = subprocess.run(
                [self.ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                capture_output=True, text=True, timeout=20, **config.SUBPROCESS_FLAGS)
            j = json.loads(out.stdout or "{}")
        except (ValueError, subprocess.SubprocessError, OSError):
            j = {}
        fmt = j.get("format") or {}
        try:
            d = float(fmt.get("duration") or 0)
            info["duration"] = d if d > 0 else None
        except (TypeError, ValueError):
            pass
        tags = dict(fmt.get("tags") or {})
        raw_rate = fmt.get("bit_rate")                                     # repli : débit du conteneur (pochette incluse)
        for stream in j.get("streams") or []:
            if stream.get("codec_type") == "audio":
                raw_rate = stream.get("bit_rate") or raw_rate                 # débit du flux audio : 320 kbit/s et non 321
                for k, v in (stream.get("tags") or {}).items():     # ogg / opus : tags portés par le flux
                    tags.setdefault(k, v)
            elif stream.get("codec_type") == "video" and (stream.get("disposition") or {}).get("attached_pic"):
                info["embedded"] = True
        try:
            kbps = round(float(raw_rate or 0) / 1000)                         # kbit/s
            info["bitrate"] = kbps if kbps > 0 else None
        except (TypeError, ValueError):
            pass
        info["title"] = self._tag(tags, "title")
        info["artist"] = self._tag(tags, "artist", "album_artist", "albumartist")
        info["album"] = self._tag(tags, "album")
        if len(self._audio) > self.MAX_AUDIO_CACHE:
            self._audio.clear()
        self._audio[key] = info
        return info

    def folder_cover(self, directory):
        """cover.jpg, folder.png, front.webp… présent dans le dossier de la piste."""
        try:
            for f in sorted(directory.iterdir(), key=lambda x: x.name.lower()):
                if f.suffix.lower() in self.COVER_EXT and f.stem.lower() in self.COVER_NAMES and f.is_file():
                    return f
        except OSError:
            pass
        return None

    def has_cover(self, path, info):
        return bool((info["embedded"] and self.ffmpeg) or self.folder_cover(path.parent))

    def cover_for(self, path):
        """Pochette d'une piste : image intégrée aux tags (ffmpeg, JPEG en cache), sinon image du dossier."""
        info = self.audio_info(path)
        if info["embedded"] and self.ffmpeg:
            _, mtime, size = self._signature(path)
            key = hashlib.sha1(f"cover|{path}|{mtime}|{size}".encode()).hexdigest()

            def attempts(tmp):
                yield [self.ffmpeg, "-v", "error", "-y", "-i", str(path), "-an", "-map", "0:v:0", "-frames:v", "1",
                       "-vf", "scale='min(640,iw)':-2", "-q:v", "4", str(tmp)]

            cover = self._cached_image(key, attempts)
            if cover:
                return cover
        return self.folder_cover(path.parent)

    # --- sous-titres ---
    def find_subtitles(self, video):
        """Sous-titres voisins de la vidéo (« film.fr.srt »…) -> [(fichier, suffixe de langue)]."""
        subs = []
        stem = video.stem.casefold() + "."
        try:
            for f in sorted(video.parent.iterdir(), key=natural_key):
                if f.suffix.lower() in self.SUB_TYPES and f.name.casefold().startswith(stem) and f.is_file():
                    subs.append((f, f.stem[len(video.stem) + 1:]))
        except OSError:
            pass
        return subs

    def attached_subtitles(self, files):
        """Sous-titres de `files` rattachés à une vidéo de la même liste (même règle que `find_subtitles`) -> ensemble de chemins."""
        prefixes = tuple(f.stem.casefold() + "." for f in files if kind_of(f) == "video")
        if not prefixes:
            return set()
        return {f for f in files if f.suffix.lower() in self.SUB_TYPES and f.name.casefold().startswith(prefixes)}

    @staticmethod
    def srt_to_vtt(text):
        text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
        if text.startswith("WEBVTT"):
            return text
        text = re.sub(r"(\d{2}:\d{2}:\d{2}),(\d{3})", r"\1.\2", text)
        return "WEBVTT\n\n" + text


media = MediaLibrary(config.CACHE, config.FFMPEG, config.FFPROBE)
