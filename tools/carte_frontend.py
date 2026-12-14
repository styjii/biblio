#!/usr/bin/env python3
"""Génère docs/carte-frontend.md : pour chaque dossier de scripts de frontend/js/, ses fichiers dans l'ordre d'exécution, ce que chacun déclare,
ce qu'il utilise venant d'un autre fichier, qui s'en sert, et où le dossier démarre. Les scripts partagés entre pages (progress.js, sleep-timer.js…)
sont listés avec les dossiers qui s'en servent.

    python3 tools/carte_frontend.py            # réécrit docs/carte-frontend.md
    python3 tools/carte_frontend.py --check    # code 1 si le fichier n'est plus à jour (utile avant de livrer)

Analyse simple et textuelle (expressions régulières), sans exécuter de code : elle repère les déclarations de premier niveau (class, function, const, let)
et les mots qui les citent dans un autre fichier. Les noms trop courants ($, cfg…) sont réservés au fichier « 00-init.js » de chaque dossier et ne sont
pas comptés comme dépendances."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "frontend" / "js"
OUT = ROOT / "docs" / "carte-frontend.md"
DECL = re.compile(r"^(?:async\s+)?(class|function|const|let)\s+([A-Za-z_$][\w$]*)", re.M)
START = re.compile(r"^(?:const\s+\w+\s*=\s*)?new\s+([A-Z]\w*)\(", re.M)
COMMON = {"$", "cfg", "ICO", "icons", "esc", "escHtml", "escapeHtml", "clamp"}        # outils de 00-init.js, cités partout : sans intérêt dans la carte
PAGE_OF = {                                                                            # dossier -> (page, constante de app/assets.py)
    "browse": ("/browse (navigation, catégories)", "BROWSE_JS"), "watch": ("/watch (lecteur vidéo) et lecteur de l'accueil", "WATCH_JS"),
    "listen": ("/listen (lecteur audio)", "LISTEN_JS"), "home": ("/ (accueil)", "HOME_JS"), "dashboard": ("/dashboard", "DASH_JS"),
    "image": ("/image (visionneuse)", "IMAGE_JS"), "markdown": ("/view d'un .md (lecteur Markdown)", "MD_JS"),
    "transfers": ("envois de fichiers (SharedWorker)", "TRANSFER_*"),
}


def comment_of(text):
    """Première phrase du premier commentaire du fichier."""
    match = re.search(r"/\*+\s*(.+?)(?:\*/|\n\s*\n)", text, re.S)
    line = " ".join(match.group(1).split()) if match else ""
    line = re.sub(r"^\*\s*", "", line)
    line = line.split(". ")[0].rstrip(".")
    return (line[:150].rsplit(" ", 1)[0] + "…" if len(line) > 150 else line + ".") if line else ""


STRINGS_AND_COMMENTS = re.compile(r"/\*.*?\*/|//[^\n]*|'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"", re.S)


def code_only(text):
    """Le texte sans commentaires ni chaînes entre guillemets (un `$('player')` ne cite pas la variable `player`). Les gabarits entre accents graves restent
    (ils contiennent des `${…}` qui citent du code)."""
    return STRINGS_AND_COMMENTS.sub(" ", text)


def cites(symbol, text):
    return re.search(rf"(?<![\w$.#]){re.escape(symbol)}\b", text) is not None


def describe_dir(folder):
    files = sorted(folder.glob("*.js"))
    raw = {f.name: f.read_text(encoding="utf-8") for f in files}
    texts = {name: code_only(text) for name, text in raw.items()}
    declared = {}
    for name, text in texts.items():
        for _kind, symbol in DECL.findall(text):
            if symbol not in COMMON:
                declared.setdefault(symbol, name)
    lines = [f"| # | Fichier | Rôle | Déclare | Utilise (autres fichiers) | Utilisé par |", "|---|---|---|---|---|---|"]
    for number, (name, text) in enumerate(texts.items(), 1):
        mine = [s for s, owner in declared.items() if owner == name]
        uses = sorted({owner for s, owner in declared.items() if owner != name and cites(s, text)})
        used_by = sorted({other for other, other_text in texts.items() if other != name and any(cites(s, other_text) for s in mine)})
        starts = [c for c in START.findall(text) if c in declared]
        role = comment_of(raw[name]).replace("|", "\\|")
        lines.append(f"| {number} | `{name}` | {role} | {', '.join(f'`{s}`' for s in mine) or '—'}"
                     f"{' ▶ démarre ' + ', '.join(f'`{s}`' for s in starts) if starts else ''} | {', '.join(f'`{u}`' for u in uses) or '—'} "
                     f"| {', '.join(f'`{u}`' for u in used_by) or '—'} |")
    return len(files), sum(len(t.splitlines()) for t in raw.values()), lines


def shared_scripts():
    """Scripts isolés de frontend/js/ : ce qu'ils exposent et quels dossiers (ou autres scripts) s'en servent."""
    rows = ["| Script | Expose | Utilisé par |", "|---|---|---|"]
    folders = {d.name: "\n".join(f.read_text(encoding="utf-8") for f in sorted(d.glob("*.js"))) for d in sorted(JS.iterdir()) if d.is_dir()}
    singles = {f.name: f.read_text(encoding="utf-8") for f in sorted(JS.glob("*.js"))}
    for name, text in singles.items():
        exposed = set(re.findall(r"\bwindow\.([A-Z]\w*)\s*=", text))                      # ce que le script met à disposition des autres (window.Progress…)
        symbols = sorted(exposed or {s for _k, s in DECL.findall(text) if s not in COMMON})
        users = [f"`{d}/`" for d, body in folders.items() if any(re.search(rf"\b{re.escape(s)}\b", body) for s in symbols)]
        users += [f"`{n}`" for n, body in singles.items() if n != name and any(re.search(rf"\b{re.escape(s)}\b", body) for s in symbols)]
        rows.append(f"| `{name}` | {', '.join(f'`{s}`' for s in symbols) or '—'} | {', '.join(users) or '—'} |")
    return rows


def build():
    out = ["# Carte du frontend (générée)", "",
           "> **Ne pas modifier à la main** : fichier produit par `python3 tools/carte_frontend.py` à partir du code. "
           "Les explications (pourquoi, dans quel ordre, comment lire) sont dans [architecture.md](architecture.md).", "",
           "Dans un même dossier, les fichiers sont **concaténés dans l'ordre du tableau (ordre alphabétique des noms)** et partagent **une seule portée** : "
           "un fichier voit tout ce que déclarent les fichiers qui le précèdent (et, à l'exécution, ceux qui le suivent). "
           "La colonne « démarre » marque l'endroit où le dossier se met en marche (`new …()`).", ""]
    for folder in sorted(p for p in JS.iterdir() if p.is_dir()):
        count, lines, table = describe_dir(folder)
        page, constant = PAGE_OF.get(folder.name, (folder.name, "?"))
        out += [f"## `js/{folder.name}/` — {page}", "", f"{count} fichiers, {lines} lignes ; assemblé par `app/assets.py` en `{constant}`.", ""] + table + [""]
    out += ["## Scripts partagés (`js/*.js`)", "", "Insérés tels quels dans les pages qui en ont besoin (voir l'ordre des blocs de chaque page dans architecture.md). « — » dans « Expose » : script autonome, qui agit dès qu'il est inséré (il ne met rien à disposition des autres).", ""] + shared_scripts() + [""]
    return "\n".join(out)


if __name__ == "__main__":
    content = build()
    if "--check" in sys.argv:
        sys.exit(0 if OUT.is_file() and OUT.read_text(encoding="utf-8") == content else 1)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(content, encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)} écrit ({len(content.splitlines())} lignes)")
