"""Vidéos similaires : l'index de recherche (mots du titre -> vidéos) classe exactement comme l'ancien balayage complet de l'index des fichiers."""
import random
import re
import unittest
from pathlib import Path
from unittest import mock

from app import config
from app.catalog import MountScan
from app.views import player

MOTS = ["saison", "final", "episode", "documentaire", "nature", "océan", "Voyage", "montagne", "été", "cuisine", "recette", "histoire",
        "guerre", "mondiale", "concert", "live", "tutoriel", "python", "réseau", "ab", "x1"]


def natural(v):
    """Ordre « naturel » de l'index des fichiers (nombres comparés comme des nombres : « 2 » avant « 10 »), différent de l'ordre alphabétique brut."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(v).casefold())]


def reference(p, skip, videos, limit=6):
    """L'algorithme d'origine, recopié tel quel (sans le contrôle de lecture, simulé par `playable`)."""
    skip = set(skip) | {p}

    def words(q):
        return {w for w in re.split(r"\W+", q.stem.casefold()) if len(w) > 2}

    mine = words(p)
    scored = []
    for v in videos:
        if v in skip:
            continue
        scored.append((-len(mine & words(v)), v.parent != p.parent.parent, str(v).casefold(), v))
    scored.sort(key=lambda row: row[:3])
    return [row[3] for row in scored[:limit]]


class SimilarIndexTests(unittest.TestCase):
    def setUp(self):
        self.root = Path("/biblio-test")
        rng = random.Random(7)
        self.videos = []
        for i in range(600):
            folder = self.root / rng.choice(["", "a", "a/b", "c", "c/d", "série 2", "Série 10", "Z"])
            name = " ".join(rng.choice(MOTS) for _ in range(rng.randint(1, 4)))
            self.videos.append(folder / f"{name} {rng.randint(1, 30)}.mp4")
        self.videos = sorted(set(self.videos), key=natural)
        self.scan = MountScan(indexed=True)
        self.scan.files["videos"] = list(self.videos)

    def _similar(self, p, skip=(), limit=6):
        mount = mock.Mock(path=self.root)
        with mock.patch.object(player.file_index, "scan", return_value=self.scan), \
                mock.patch.object(player.config.library, "_local", create=True), \
                mock.patch.object(type(config.library), "current", new=mock.PropertyMock(return_value=mount)), \
                mock.patch.object(type(config.library), "root", new=mock.PropertyMock(return_value=self.root)), \
                mock.patch.object(player, "is_playable", return_value=True):
            return player.similar_videos(p, skip, limit)

    def test_meme_classement_que_l_ancien_algorithme(self):
        rng = random.Random(11)
        for _ in range(250):
            p = rng.choice(self.videos)
            skip = rng.sample(self.videos, rng.randint(0, 8))
            limit = rng.choice([3, 6, 12])
            self.assertEqual(self._similar(p, skip, limit), reference(p, skip, self.videos, limit)[:limit], msg=f"{p} / {len(skip)} exclus")

    def test_vocabulaire_etendu_presque_aucun_mot_commun(self):
        """Titres presque tous différents : le classement dépend alors surtout du dossier parent et de l'ordre alphabétique du chemin (et non de l'ordre « naturel » de l'index)."""
        rng = random.Random(3)
        videos = []
        for i in range(500):
            folder = self.root / rng.choice(["", "a", "a/b", "a/c", "série 2", "série 10", "Série 3", "z/y", "z/x"])
            videos.append(folder / f"t{rng.randint(0, 4000)} u{rng.randint(0, 4000)}.mp4")       # aucun mot commun d'une vidéo à l'autre (sauf hasard)
        videos = sorted(set(videos), key=natural)
        self.scan.files["videos"] = list(videos)
        self.scan._similar = None
        for _ in range(250):
            p = rng.choice(videos)
            self.assertEqual(self._similar(p, (), 8), reference(p, (), videos, 8), msg=str(p))

    def test_fichier_absent_de_l_index_et_titre_sans_mot_commun(self):
        for p in (self.root / "nouveau" / "xyz.mp4", self.root / "ab.mp4", self.root / "a" / "b" / "c" / "zzz.mp4"):
            self.assertEqual(self._similar(p), reference(p, (), self.videos))

    def test_index_remplace_reconstruit(self):
        p = self.videos[0]
        self._similar(p)
        first = self.scan._similar
        self.scan.files["videos"] = self.videos[: len(self.videos) // 2]           # l'index est republié avec une autre liste
        self.assertEqual(self._similar(p), reference(p, (), self.scan.files["videos"]))
        self.assertIsNot(self.scan._similar, first)

    def test_les_videos_illisibles_sont_ecartees_sans_epuiser_le_nombre_demande(self):
        p = self.videos[5]
        broken = set(reference(p, (), self.videos, 3))
        mount = mock.Mock(path=self.root)
        with mock.patch.object(player.file_index, "scan", return_value=self.scan), \
                mock.patch.object(type(config.library), "current", new=mock.PropertyMock(return_value=mount)), \
                mock.patch.object(type(config.library), "root", new=mock.PropertyMock(return_value=self.root)), \
                mock.patch.object(player, "is_playable", side_effect=lambda v: v not in broken):
            found = player.similar_videos(p, (), 6)
        self.assertEqual(len(found), 6)
        self.assertFalse(broken & set(found))
        wanted = [v for v in reference(p, (), self.videos, 12) if v not in broken][:6]
        self.assertEqual(found, wanted)


if __name__ == "__main__":
    unittest.main()
