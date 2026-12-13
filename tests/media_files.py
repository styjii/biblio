"""Fichiers vidéo factices pour les tests : un en-tête de conteneur valide (le lecteur écarte les fichiers vides, remplis de zéros ou étrangers à leur extension)."""

MP4_HEAD = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom\x00\x00\x00\x08free"
MKV_HEAD = b"\x1a\x45\xdf\xa3\x93\x42\x82\x88matroska"


def write_video(path, size=64, head=MP4_HEAD):
    """Écrit une « vidéo » minimale : conteneur reconnaissable, puis du remplissage. Pas lisible par un navigateur, mais lisible pour le serveur."""
    path.write_bytes(head.ljust(size, b"\x00"))
