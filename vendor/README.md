# Bibliothèques tierces de l'aperçu Markdown

Servies par le serveur sur `/static/vendor/<nom>` (liste fermée dans `app/config.py`, `VENDOR_FILES`) et chargées par la page d'aperçu :

| Fichier | Rôle | Version | Licence |
|---|---|---|---|
| `mermaid.min.js` | Dessin des blocs ```` ```mermaid ```` en SVG (chargé seulement si le document contient un diagramme) | 12.4.1 | MIT, `LICENSE-mermaid.txt` |
| `highlight.min.js` | Coloration syntaxique des blocs de code (chargé avec la page) | 11.12.0 | BSD 3-Clause, `LICENSE-highlightjs.txt` |

Sans ce dossier, l'aperçu fonctionne toujours : les diagrammes restent affichés comme code (avec un message), le code n'est pas coloré.

## Mise à jour

```bash
npm pack mermaid @highlightjs/cdn-assets
tar xzf mermaid-*.tgz && cp package/dist/mermaid.min.js vendor/mermaid.min.js
```

`highlight.min.js` est le fichier `highlight.min.js` de `@highlightjs/cdn-assets` (langages courants) suivi des fichiers
`languages/<nom>.min.js` suivants, mis bout à bout : dockerfile, nginx, powershell, dos, latex, dart, scala, haskell, elixir, http, apache,
groovy, julia, matlab, protobuf, awk, handlebars, django, twig, lisp, clojure, erlang, ocaml, fsharp, perl.

Relancer le serveur après un remplacement (les scripts sont gardés en mémoire, la version suit la date du fichier).
