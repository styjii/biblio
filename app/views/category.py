"""Page « /browse?cat=… » : les fichiers d'une catégorie de la barre latérale, tous dossiers d'entrée accessibles confondus.

Réutilise la liste de la page « Mes fichiers » (mêmes cartes, mêmes sections, même recherche, même tri, même menu d'actions) : seule
change la source des fichiers, l'index JSON de `app.catalog` (aucun parcours du disque ici ; le classement vient de `filesystem.category_of`).
Une section par dossier d'entrée ; les filtres de la barre sont les extensions les plus fréquentes."""

from collections import Counter
from html import escape

from app import config
from app.catalog import index
from app.filesystem import card_kind
from app.icons import icon
from app.playable import is_playable
from app.templating import render
from app.views.cards import file_card, video_card
from app.views.layout import SIDEBAR_CATS

MAX_CARDS = 3000        # cartes affichées au plus (la recherche et le tri se font dans la page : une liste sans fin la rendrait lourde)
MAX_CHIPS = 8           # filtres par extension ; les autres extensions passent sous « Divers »
OTHER_GROUP = "~divers"
CATEGORY_INFO = {key: (label, ic, cls) for key, label, ic, cls in SIDEBAR_CATS}
EMPTY_TEXT = {
    "docs": "Aucun document trouvé dans les emplacements accessibles.",
    "images": "Aucune image trouvée dans les emplacements accessibles.",
    "videos": "Aucune vidéo trouvée dans les emplacements accessibles.",
    "music": "Aucun fichier audio trouvé dans les emplacements accessibles.",
    "other": "Aucun autre fichier trouvé dans les emplacements accessibles.",
}


def is_category(cat):
    return cat in CATEGORY_INFO


def _note(text, warn=False):
    return render("browse/category_note", tone="warn" if warn else "", icon_svg=icon("alert" if warn else "info", 18), text=escape(text))


def _plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def _group_of(p, keep):
    ext = p.suffix[1:].casefold() or "_"
    return ext if ext in keep else OTHER_GROUP


def _chips(groups):
    """Filtres par extension : « Tout » puis les extensions par fréquence décroissante, « Divers » en dernier."""
    ordered = sorted(groups.items(), key=lambda kv: (kv[0] == OTHER_GROUP, -kv[1], kv[0]))
    return "".join(render("browse/filter_chip", key=escape(key, quote=True),
                          label="Divers" if key == OTHER_GROUP else "Sans extension" if key == "_" else escape(key.upper()), count=n)
                   for key, n in ordered)


def category_content(cat):
    """-> (contenu HTML de <main>, nombre de fichiers listés, nombre de dossiers d'entrée concernés)."""
    label, ic, cls = CATEGORY_INFO[cat]
    notes, found = [], []                         # found : [(mount, [fichiers])]
    state = index.status()
    summary = index.summary()
    if state.get("running") and not summary[1]:
        notes.append(_note("Première indexation en cours : les fichiers apparaîtront ici dès qu'elle sera terminée.", warn=True))
    for mount in config.library.mounts:
        if not mount.available:
            notes.append(_note(f"« {mount.name} » est inaccessible : disque débranché, démonté ou en veille ? Ses fichiers ne sont pas listés.", warn=True))
            continue
        result = index.scan(mount)
        if not result.indexed:
            if summary[1]:
                notes.append(_note(f"« {mount.name} » n'est pas encore dans l'index : clique sur « Mettre à jour les fichiers ».", warn=True))
            continue
        if result.denied:
            notes.append(_note(f"{_plural(result.denied, 'dossier illisible ignoré', 'dossiers illisibles ignorés')} dans « {mount.name} » (accès refusé)."))
        if result.truncated:
            notes.append(_note(f"« {mount.name} » est très volumineux : le parcours a été interrompu, la liste est partielle.", warn=True))
        if result.files[cat]:
            found.append((mount, result.files[cat]))

    total = sum(len(files) for _, files in found)
    shown = [(mount, p) for mount, files in found for p in files][:MAX_CARDS]
    present = [(mount, p) for mount, p in shown if p.is_file()]          # l'index peut dater : seuls les fichiers affichés sont vérifiés
    if len(present) < len(shown):
        notes.append(_note(f"{_plural(len(shown) - len(present), 'fichier de l’index a disparu', 'fichiers de l’index ont disparu')} "
                           "depuis la dernière mise à jour : clique sur « Mettre à jour les fichiers ».", warn=True))
        total -= len(shown) - len(present)                               # le compteur du bandeau ne compte que ce qui existe
    if cat == "videos":                                                  # une vidéo vide, illisible ou qui n'en est pas une n'a pas de lecteur : elle n'est pas proposée
        playable = [(mount, p) for mount, p in present if is_playable(p)]
        if len(playable) < len(present):
            notes.append(_note(f"{_plural(len(present) - len(playable), 'vidéo illisible ou invalide non listée', 'vidéos illisibles ou invalides non listées')} "
                               "(fichier vide, droits d'accès, contenu endommagé). Elles restent visibles dans « Mes fichiers ».", warn=True))
        total -= len(present) - len(playable)
        present = playable
    shown = present
    if total > MAX_CARDS:
        notes.append(_note(f"Affichage limité aux {MAX_CARDS} premiers fichiers sur {total} : affine avec un dossier précis dans « Mes fichiers ».", warn=True))

    parts = [render("layout/hero", cls=" compact", icon_svg=icon(ic, 34), title=escape(label),
                    text=escape(f"{_plural(total, 'fichier', 'fichiers')} · {_plural(len(found), 'emplacement', 'emplacements')}"
                                if total else "Aucun fichier"), actions="")]
    parts.extend(notes)
    if not shown:
        parts.append(render("browse/category_empty", cls=cls, icon_svg=icon(ic, 28), text=escape(EMPTY_TEXT[cat])))
        return "".join(parts), 0, 0

    exts = Counter(p.suffix[1:].casefold() or "_" for _, p in shown)
    keep = {ext for ext, _ in sorted(exts.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_CHIPS]}
    groups = Counter(_group_of(p, keep) for _, p in shown)
    parts.append(render("browse/listbar", filters=render("browse/filters", total=len(shown), chips=_chips(groups))))

    order = 0
    for mount in config.library.mounts:
        cards = []
        for owner, p in shown:
            if owner.id != mount.id:
                continue
            kind, group = card_kind(p), _group_of(p, keep)
            cards.append(video_card(p, order, mount, group) if kind == "video" else file_card(p, kind, order, mount, group))
            order += 1
        if cards:
            parts.append(render("browse/section", key="files", label=escape(mount.name), count=len(cards), layout="files",
                                content="".join(cards)))
    parts.append(render("browse/no_result"))
    return "".join(parts), len(shown), len(found)
