"""Briques HTML communes : en-tête de page, barre du haut, pages d'information et de verrouillage."""

import time
from html import escape
from urllib.parse import quote

from app import config, trash
from app.catalog import index as file_index
from app.assets import CSS, ERROR_BACK_JS, LOCK_JS, NAV_JS, SHELL_JS, THEME_INIT, THEME_JS, TRANSFER_UI_JS, TRANSFER_VERSION
from app.icons import FAVICON, icon
from app.sysinfo import SystemInfo
from app.templating import render
from app.utils import js_json


def theme_button(extra=""):
    return render("layout/theme_button", extra=extra)


# Épingle le dossier d'entrée dans l'adresse de la page (`?r=<id>`) avant tout chargement de ressource : le retour en arrière, le
# rechargement, la reprise d'une vidéo après une longue pause et les requêtes de la page (Referer) retrouvent ainsi le BON dossier,
# même si un autre onglet ou la page d'accueil a changé le choix mémorisé par le navigateur.
PIN_ROOT_JS = ("window.FLROOT={root};try{{const u=new URL(location.href);"
               "if(u.pathname!=='/'&&!u.pathname.startsWith('/dashboard')&&!u.pathname.startsWith('/s/')&&u.searchParams.get('r')!==FLROOT)"
               "{{u.searchParams.set('r',FLROOT);history.replaceState(history.state,'',u)}}}}catch(e){{}}")


def doc_open(title, body_class="", extra_css=""):
    """Début de page : <head> complet puis <body>."""
    pin = f"<script>{PIN_ROOT_JS.format(root=js_json(config.library.root_id))}</script>"
    return render("layout/document_start", title=escape(title), favicon=FAVICON, theme_init=pin + THEME_INIT,
                  css=CSS, extra_css=extra_css, body_class=body_class)


def site_prefix():
    """Début des adresses d'aperçu web : le jeton, puis le dossier d'entrée (« ~<id> »), car la page est isolée (sandbox, sans cookie)."""
    return f"/s/{config.TOKEN}~{config.library.root_id}/"


def transfer_script():
    """Panneau des envois (SharedWorker) : chargé sur toutes les pages tant que l'envoi de fichiers n'est pas désactivé."""
    if config.READONLY:
        return ""
    ico = {name: icon(name, size) for name, size in (("upload", 16), ("minus", 16), ("check", 14))}
    return f"window.TCFG = {js_json({'v': TRANSFER_VERSION, 'ico': ico})};{TRANSFER_UI_JS}\n"


def doc_close(script, before="", after="", shell=False):
    """Fin de page : script en ligne (+ balises avant / après) puis fermeture de <body>.
    `shell=True` : page avec barre latérale (ajoute le script de la coque : tiroir mobile, favoris)."""
    return render("layout/document_end", script=NAV_JS + transfer_script() + (SHELL_JS if shell else "") + script,
                  before=before, after=after)


def topbar(with_search, lock=False):
    return render("layout/topbar",
                  search=render("layout/search_box") if with_search else "",
                  theme_button=theme_button(),
                  lock_button=render("layout/lock_button") if lock else "")


# ---------- Coque de l'application : barre latérale + en-tête (accueil, navigation, tableau de bord, pages d'information) ----------

# clé de catégorie -> (libellé, icône, classe de couleur). Les types de fichiers de chaque catégorie sont dans frontend/js/browse (CATEGORIES).
SIDEBAR_CATS = [("docs", "Documents", "file", "c-docs"), ("images", "Images", "image", "c-images"),
                ("videos", "Vidéos", "film", "c-videos"), ("music", "Musique", "music", "c-music"),
                ("other", "Autres", "box", "c-other")]


def _nav_link(href, icon_name, label, active=False, extra="", off=False, tag=""):
    cls = (" on" if active else "") + (" sl-off" if off else "") + (f" {extra}" if extra else "")
    attrs = " aria-current='page'" if active else (" aria-disabled='true' tabindex='-1' title='Pas encore disponible'" if off else "")
    return render("layout/nav_link", cls=cls, href=href, attrs=attrs, icon_svg=icon(icon_name, 20), label=label, tag=tag)


def _cat_link(key, label, icon_name, cls, active):
    """Lien d'une catégorie. Actif : un second clic retire le filtre (retour à « Mes fichiers »)."""
    link = _nav_link("/browse" if active else f"/browse?cat={key}", icon_name, label, active, extra=f"sl-cat {cls}")
    if active:
        link = link.replace("<a ", "<a title='Retirer le filtre' ", 1)
    return link.replace("<a ", f"<a data-cat='{key}' ", 1)


def index_block():
    """Bouton « Mettre à jour les fichiers » et résumé de l'index (nombre de fichiers, date de la dernière mise à jour)."""
    total, updated = file_index.summary()
    info = (f"{total:,} fichiers · mis à jour le {time.strftime('%d/%m à %H:%M', time.localtime(updated))}".replace(",", "\u202f")
            if updated else "Index des fichiers pas encore créé")
    return render("layout/index_update", info=escape(info), running=" data-running='1'" if file_index.status().get("running") else "")


def storage_card():
    """Espace utilisé du volume du dossier d'entrée actif (vide si illisible)."""
    v = SystemInfo.volume(config.library.current.path)
    if "error" in v or not v.get("total"):
        return ""
    pct = v["percent"]
    tone = " crit" if pct >= 95 else " warn" if pct >= 85 else ""
    shown = f"{pct:.0f}".replace(".", ",")
    return render("layout/storage", tone=tone, title=escape(f"{config.library.current.name} : {v['free_h']} libres", quote=True),
                  percent=shown, used=v["used_h"], total=v["total_h"], free=v["free_h"])


def sidebar(active="", cat=""):
    """`active` : « home », « files », « trash » ou « dash ». `cat` : catégorie affichée (« docs », « videos »…), repérée dans la liste."""
    nav = "".join((
        _nav_link("/", "home", "Accueil", active == "home"),
        _nav_link("/browse", "folder", "Mes fichiers", active == "files"),
        _nav_link("/#favoris", "star", "Favoris", extra="sl-hash"),
        _nav_link("/#recents", "clock", "Récents", extra="sl-hash"),
    ))
    if trash.visible():                                  # réglage BIBLIO_TRASH actif, ou éléments restant à restaurer
        n = trash.count()
        nav += _nav_link("/trash", "trash", "Corbeille", active == "trash", tag=f"<span class='sl-tag'>{n}</span>" if n else "")
    cats = "".join(_cat_link(key, label, ic, cls, key == cat) for key, label, ic, cls in SIDEBAR_CATS)
    return render("layout/sidebar", nav=nav, cats=cats, index=index_block(), storage=storage_card())


def shell_open(active, search=None, lock=True, cat="", back=None, back_to_parent=False):
    """Début d'une page à barre latérale. `search` : texte d'invite de la recherche (None : pas de recherche).
    `cat` : catégorie de la barre latérale affichée (page « /browse?cat=… »).
    `back` : adresse de repli du bouton « Retour » de l'en-tête (dossier parent, accueil…) ; None : pas de bouton (accueil, pages d'information
    qui ont leurs propres boutons). L'en-tête reste collé en haut : le bouton est toujours accessible, le contenu défile dessous.
    `back_to_parent` : pages de dossier, où `back` est le dossier parent et où « Retour » y mène toujours (et non à la page précédente de l'historique).
    À fermer avec shell_close() ; le contenu (<main>) se place entre les deux."""
    head = render("layout/app_header",
                  back=render("layout/app_back", href=escape(back, quote=True), mode="parent" if back_to_parent else "") if back else "",
                  search=render("layout/app_search", placeholder=escape(search, quote=True)) if search else "<div class='head-fill'></div>",
                  theme_button=theme_button(),
                  lock_button=render("layout/lock_button") if lock else "")
    return "<div class='app'>" + sidebar(active, cat) + "<div class='app-main'>" + head


def shell_close():
    return "</div></div>"


def hero(title, text, icon_name, actions="", compact=False):
    return render("layout/hero", cls=" compact" if compact else "", icon_svg=icon(icon_name, 34),
                  title=escape(title), text=escape(text), actions=actions)


def hero_button(href, icon_name, label, ghost=False):
    return render("components/hero_button", cls=" ghost" if ghost else "", href=href, icon_svg=icon(icon_name, 16), label=escape(label))


def folder_label_of(p):
    """Libellé du dossier d'un fichier, relatif au dossier servi (« / » ou son nom pour la racine)."""
    parent = p.parent
    return parent.relative_to(config.library.root).as_posix() if parent != config.library.root else (config.library.current.name)


def pill_link(href, icon_name, label, extra=""):
    """Bouton-lien de la barre d'outils (icône + libellé) ; `extra` : attributs HTML supplémentaires."""
    return render("components/pill_link", href=href, extra=extra, icon_svg=icon(icon_name, 16), label=label)


def folder_url(p_dir):
    rel = p_dir.relative_to(config.library.root)
    return "/browse?folder=" + quote(rel.as_posix(), safe="") if rel.parts else "/browse"


def lock_script(reload=None):
    """Bouton cadenas + dialogue de déverrouillage ; `reload` : partie ("files"/"dash") dont le changement recharge la page."""
    ico = {n: icon(n, 20) for n in ("lock", "unlock")}
    return render("layout/script", code=f"window.LKICO = {js_json(ico)}; window.LKRELOAD = {js_json(reload)}; {LOCK_JS}")


def message_page(title, text, actions=""):
    return (doc_open(title) + shell_open("")
            + render("pages/message", title=escape(title), text=escape(text), actions=actions)
            + shell_close() + doc_close(THEME_JS, shell=True))


# code HTTP -> (icône, ton, titre, explication)
ERROR_PAGES = {
    400: ("close", "warn", "Requête invalide", "Cette requête n'a pas pu être comprise. Vérifie l'adresse et réessaie."),
    401: ("lock", "warn", "Accès protégé", "Ouvre le lien complet affiché dans le terminal au démarrage de biblio."),
    403: ("ban", "danger", "Accès refusé", "Tu n'as pas l'autorisation d'ouvrir cette page ou ce fichier."),
    404: ("search", "", "Page introuvable", "La page ou le fichier demandé n'existe pas, a été déplacé ou a été renommé."),
    405: ("ban", "warn", "Action non autorisée", "Cette action n'est pas disponible sur cette page."),
    413: ("upload", "warn", "Fichier trop volumineux", "Le fichier dépasse la taille maximale autorisée."),
    416: ("close", "warn", "Plage invalide", "La partie demandée du fichier n'existe pas."),
    500: ("refresh", "danger", "Erreur interne", "Quelque chose s'est mal passé côté serveur. Réessaie dans un instant."),
}


def error_page(code, detail="", where=""):
    """Page d'erreur HTTP : code, titre, explication, adresse demandée et boutons de sortie.
    `detail` : message précis de l'application (« Fichier introuvable »…) ; `where` : chemin demandé."""
    ic, tone, title, text = ERROR_PAGES.get(code, ("close", "danger" if code >= 500 else "warn", f"Erreur {code}",
                                                  "Une erreur est survenue."))
    detail_html = (render("pages/error_detail", detail=escape(detail))
                   if detail and detail.strip().casefold() != title.casefold() else "")
    where_html = render("pages/error_where", icon_svg=icon("globe", 14),
                        where=escape(where)) if where else ""
    actions = (render("components/pill_home")
               + render("components/pill_history_back"))
    return (doc_open(f"{title} — Ma bibliothèque") + shell_open("", lock=False)
            + render("pages/error", code=code, tone=tone, title=escape(title), text=escape(text),
                     icon_svg=icon(ic, 30), detail=detail_html, where=where_html, actions=actions)
            + shell_close() + doc_close(THEME_JS + ERROR_BACK_JS, shell=True))


EDIT_LOCKED_HINT = "Accès verrouillé : déverrouille l'accès (cadenas de la liste des fichiers) pour modifier ce fichier."


def edit_pill(q, locked):
    """Bouton « Éditer » : lien normal, ou simple indication « verrouillé » (aucune invite de mot de passe)."""
    if locked:
        return render("components/edit_pill_locked", hint=escape(EDIT_LOCKED_HINT, quote=True))
    return render("components/edit_pill", q=q)


def locked_page(what, scope, back=None, title="Accès verrouillé — Ma bibliothèque", css="", lock=False):
    """Page « accès verrouillé » commune : aucun champ de mot de passe, seulement un bouton pour déverrouiller."""
    actions = (render("components/pill_back", href=back) if back else "") + render("components/pill_unlock")
    return (doc_open(title, "", css) + shell_open("dash" if scope == "dash" else "", lock=lock)
            + render("pages/locked", what=escape(what), actions=actions)
            + shell_close() + doc_close(THEME_JS, after=lock_script(scope), shell=True))
