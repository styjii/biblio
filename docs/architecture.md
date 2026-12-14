# Comprendre le code de Biblio : qui appelle qui, dans quel ordre

Ce document répond à trois questions :

1. **Comment une page est-elle fabriquée ?** (du clic dans le navigateur jusqu'au HTML reçu)
2. **Dans quel ordre les fichiers s'exécutent-ils ?** (« qui est le premier »)
3. **Comment les fichiers du frontend se parlent-ils ?** (« qui appelle qui »)

> La liste détaillée « fichier par fichier » est générée automatiquement dans [carte-frontend.md](carte-frontend.md)
> (`python3 tools/carte_frontend.py`). Ce document-ci explique les principes ; la carte donne le détail et ne peut pas devenir fausse.

---

## 1. L'idée à retenir : une page = un seul document HTML autonome

Le navigateur ne télécharge **pas** de fichiers `.js` ou `.css` séparés. Pour chaque page, le serveur **assemble** tout dans un seul HTML :
le CSS est dans une balise `<style>`, les scripts dans des balises `<script>`, les données dans une variable JavaScript.
Il n'y a que **trois exceptions**, des fichiers tiers volumineux ou à part : l'éditeur de texte (`/static/editor.js`), les bibliothèques de `vendor/` utilisées par la
page Markdown (coloration du code, diagrammes) et le SharedWorker des envois de fichiers (`/static/upload-worker.js`).

Les nombreux fichiers de `frontend/` ne servent donc **qu'à organiser le code source** : le serveur les recolle au moment de répondre.
C'est la clé pour tout comprendre : *un fichier n'a pas d'existence propre dans le navigateur, seul compte l'ordre dans lequel il est recollé.*

```text
frontend/                       app/ (Python)
├─ templates/  (HTML en morceaux) ─┐
├─ css/        (styles)            ├─►  app/assets.py  lit et recolle ─►  app/views + app/routes  ─►  UN document HTML
└─ js/         (scripts)          ─┘        (CSS, JS)                      (assemblent la page)         envoyé au navigateur
```

### Le trajet d'une requête (exemple : ouvrir une vidéo, `GET /watch?f=Movies/film.mp4`)

```mermaid
flowchart TD
    A["Navigateur : GET /watch?f=…"] --> B["app/handler.py<br/>do_GET : table de routes (if/elif)"]
    B --> C["app/routes/player.py<br/>page_watch()"]
    C --> D["app/playable.py<br/>la vidéo existe-t-elle et se lit-elle ?"]
    C --> E["app/views/player.py<br/>video_box(), raccourcis, lignes de liste"]
    E --> F["frontend/templates/…<br/>morceaux d'HTML ({{ nom }}, {{ icon nom 16 }})"]
    C --> G["app/views/layout.py<br/>doc_open() : &lt;head&gt; + CSS<br/>doc_close() : scripts"]
    G --> H["app/assets.py<br/>CSS, WATCH_JS, PROGRESS_JS…"]
    G --> I["HTML complet envoyé"]
```

Qui fait quoi côté serveur :

| Couche | Dossier | Rôle |
|---|---|---|
| Routeur | `app/handler.py` | Lit l'URL et appelle la bonne méthode. **Point d'entrée de toutes les requêtes.** |
| Routes | `app/routes/*.py` | Une méthode par page ou par service (`page_watch`, `serve_playable`, `route_raw`…). Vérifient la requête, choisissent les données. |
| Vues | `app/views/*.py` | Fabriquent des morceaux de HTML (cartes, lecteur, barre latérale) avec les gabarits. |
| Gabarits | `frontend/templates/**.html` | HTML avec trous `{{ nom }}` (moteur : `app/templating.py`, une cinquantaine de lignes, sans dépendance). |
| Assets | `app/assets.py` | Lit `frontend/css` et `frontend/js` et les recolle (voir §3). |
| Logique | `app/filesystem.py`, `playable.py`, `media.py`, `catalog.py`… | Ce qui ne dépend pas de l'affichage (fichiers, index, ffmpeg, disponibilité des vidéos). |

### Les pages et ce qu'elles assemblent

| URL | Route (`app/routes/`) | Gabarits | CSS | Scripts de la page |
|---|---|---|---|---|
| `/` accueil | `home.py` `page_home` | `templates/home` | commun + `home.css` | `js/home/` + lecteur local `js/watch/` |
| `/browse` | `browse.py` `page_browse`, `page_category` | `templates/browse`, `components` | commun | `js/browse/` |
| `/watch` vidéo | `player.py` `page_watch` | `templates/player/watch.html`, `video_box.html` | commun (`06`, `07`, `10`, `12`) | `js/watch/` |
| `/listen` audio | `player.py` `page_listen` | `templates/player/listen.html` | commun + `listen.css` | `js/listen/` |
| `/image` | `gallery.py` `page_image` | `templates/viewer` | commun + `image.css` | `js/image/` |
| `/view`, `/edit`, `/preview` | `viewer.py` | `templates/viewer` | commun (+ `markdown.css` pour les `.md`) | `viewer.js`, `preview.js`, `js/markdown/`, éditeur (`/static/editor.js`) |
| `/trash` | `trash.py` | `templates/trash` | commun (`15`) | `trash.js` |
| `/dashboard` | `dashboard.py` | `templates/dashboard` | commun + `dashboard.css` | `js/dashboard/` |

Services appelés **par les scripts** pendant que la page est ouverte (pas des pages) : `/raw` (le flux vidéo), `/thumb`, `/meta`, `/playable`,
`/variants`, `/progress`, `/cover`, `/sub`… Ils sont tous dans la même table de `handler.py`.

---

## 2. Dans quel ordre tout s'exécute (« qui est le premier »)

### Dans le `<head>` et le `<body>`

1. `THEME_INIT` : applique le thème clair/sombre **avant** l'affichage (évite l'éclair blanc). Il lit `localStorage`.
2. La **feuille de style commune** (tous les fichiers `frontend/css/main/NN-*.css`, collés par ordre de numéro), puis éventuellement le CSS de la page.
3. Le HTML de la page (le contenu fabriqué par la vue).
4. **En fin de `<body>`, les scripts, dans cet ordre précis** (vérifié sur les pages réellement servies) :

| Page | Ordre des blocs |
|---|---|
| **Vidéo `/watch`** | `NAV_JS` → panneau d'envois (`TRANSFER_UI_JS`) → `SHELL_JS` → *(données `window.WCFG`)* `THEME_JS` → `DECORATE_JS` → `HOVER_PREVIEW_JS` → `PROGRESS_JS` → `SLEEP_JS` → **`WATCH_JS`** |
| **Audio `/listen`** | `NAV_JS` → `TRANSFER_UI_JS` → `SHELL_JS` → *(données `window.LCFG`)* `THEME_JS` → `PROGRESS_JS` → `SLEEP_JS` → **`LISTEN_JS`** |
| **Navigation `/browse`** | `NAV_JS` → `TRANSFER_UI_JS` → `SHELL_JS` → *(données `window.FLCFG`)* `THEME_JS` → `DECORATE_JS` → `HOVER_PREVIEW_JS` → **`BROWSE_JS`** → `LOCK_JS` |
| **Accueil `/`** | `NAV_JS` → `TRANSFER_UI_JS` → `SHELL_JS` → *(données `window.WCFG`)* `THEME_JS` → `PROGRESS_JS` → `SLEEP_JS` → `WATCH_JS` → **`HOME_JS`** → `LOCK_JS` |
| **Corbeille, tableau de bord** | `NAV_JS` → `TRANSFER_UI_JS` → `SHELL_JS` → *(données)* `THEME_JS` → **script de la page** → `LOCK_JS` |

**Règle générale** : les scripts *communs* d'abord (`nav`, `shell`, `theme`), puis les scripts *partagés* dont le lecteur a besoin (`progress`, `sleep-timer`),
et **le script de la page en dernier**, parce qu'il s'appuie sur tous les précédents. C'est pourquoi `WATCH_JS` peut utiliser `Progress` et `SleepTimer` sans rien importer :
ils ont déjà été exécutés.

### Les scripts partagés entre pages

| Script | Ce qu'il met à disposition | Utilisé par |
|---|---|---|
| `nav.js` | `BiblioNav` (retour, liste mémorisée) | browse, image, listen, watch |
| `shell.js` | `BiblioFavs` (favoris, tiroir mobile) | browse, home, listen, watch |
| `progress.js` | `Progress` (position de lecture, côté serveur) | listen, watch |
| `sleep-timer.js` | `SleepTimer` (minuterie d'arrêt) | listen, watch |
| `theme.js`, `lock.js`, `decorate.js`, `hover-preview.js` | agissent seuls dès qu'ils sont insérés | selon la page |

### Les données de Python vers JavaScript

Avant le script de la page, la vue écrit une ligne `window.XXXX = {…};` : c'est **la seule façon dont Python passe des données au JavaScript au chargement**.
Le premier fichier du dossier (`00-init.js`) la lit en tout début : `const cfg = window.WCFG;`.

| Variable | Contenu | Écrite dans | Lue dans |
|---|---|---|---|
| `WCFG`, `WICO` | liste des vidéos, index courant, icônes | `routes/player.py`, `views/home.py` | `js/watch/00-init.js` |
| `LCFG`, `LICO` | liste des pistes audio, icônes | `routes/player.py` | `js/listen/00-init.js` |
| `FLCFG`, `ICO` | dossier affiché, droits, icônes | `routes/browse.py` | `js/browse/00-init.js` |
| `DCFG`, `TRCFG`, `ICFG`, `MDCFG` | données du tableau de bord, corbeille, galerie, Markdown | leurs routes | leur `00-init.js` |
| `TCFG`, `LKICO`, `FLROOT` | envois, cadenas, dossier d'entrée | `views/layout.py` | `transfers/ui.js`, `lock.js`, `nav.js` |

---

## 3. Comment lire un dossier de scripts (`frontend/js/watch/`, `listen/`, `browse/`…)

Un dossier de scripts est **un seul gros programme découpé en fichiers**. Quatre règles suffisent pour s'y retrouver.

**Règle 1 : l'ordre est celui des noms.** `app/assets.py` trie les fichiers par ordre alphabétique et les colle bout à bout. D'où la numérotation `00-`, `01-`, `03-`…
Deux fichiers qui commencent par le même numéro (`03-position.js`, `03-plein-ecran.js`) se suivent par ordre alphabétique de la suite du nom.

**Règle 2 : une seule portée, pas d'`import`.** Tout le dossier est enveloppé dans une fonction `(() => { … })()`. Une classe déclarée dans le fichier 3
est visible dans le fichier 7 **sans** `import`, et rien n'est visible depuis l'extérieur. Si vous cherchez « d'où vient `PlayOrder` ? », cherchez `class PlayOrder`
dans le même dossier (il n'y en a qu'un).

**Règle 3 : `00-init.js` pose les bases communes.** Il lit les données (`cfg`), trouve les éléments de la page (`$('player')`), définit les petits outils partagés
(`say()` pour les messages, `prefs` pour les préférences). Tous les autres fichiers du dossier s'en servent.

**Règle 4 : le démarrage est la dernière ligne `new …()`.** Les fichiers précédents ne font que **définir** des classes ; rien ne tourne avant l'instanciation.

| Dossier | Où il démarre | Ce qui est instancié |
|---|---|---|
| `watch/` | `04-commandes.js`, dernière ligne : `const player = new VideoPlayer()` | `VideoPlayer` crée à son tour `PlayOrder`, `PlaybackSettings`, `ResumeTracker`, `PlaybackGuard` et `PlayerUI` |
| `listen/` | `06-lecteur.js`, dernière ligne : `new AudioPlayer()` | `AudioPlayer` crée `PlayerView`, `TrackInfo`, `PageChrome`, `Spectrum`, `TrackList`, `PlayOrder` et `PositionKeeper` |
| `browse/` | `07-nouveau-fichier.js` : `new Listing()`, `new ListSort()`, `new Sheet()`… | chaque morceau de la page |
| `home/` | `01-selection-de-fichiers.js` : `new LocalPicker()` | la sélection de fichiers de l'appareil (le lecteur, lui, démarre dans `watch/`, inséré juste avant) |
| `image/` | `02-visionneuse.js` : `new ImageViewer()` | la visionneuse |
| `dashboard/` | `04-actualisation.js` : `new Dashboard()` | les panneaux (appareils, mémoire, historique) |

### « Qui appelle qui » : deux sortes de dépendances

- **Au chargement** : le code du niveau supérieur d'un fichier ne peut utiliser que ce qui est **déjà défini plus haut**. Exemple : `03-defilement-plein-ecran.js`
  fait `new FullscreenScroll()` tout de suite, il ne peut donc s'appuyer que sur `00-init.js`.
- **À l'exécution** : dans une méthode appelée *plus tard* (un clic, un événement), on peut citer n'importe quelle classe du dossier, même d'un fichier situé plus bas.
  C'est ce que fait `03-interface-du-lecteur.js` (affichage du lecteur) quand il appelle `this.#host.next()` : `#host` est le `VideoPlayer` de `04-commandes.js`, défini après.

La carte [carte-frontend.md](carte-frontend.md) donne, pour **chaque fichier**, ce qu'il déclare, quels autres fichiers il utilise et qui l'utilise.

### Qui fait quoi dans le lecteur vidéo (`js/watch/`)

```mermaid
flowchart LR
    subgraph demarrage["Démarrage"]
        CMD["04-commandes.js<br/><b>VideoPlayer</b><br/>(chef d'orchestre)"]
    end
    CMD --> UI["03-interface-du-lecteur.js<br/>PlayerUI : barre, boutons, menu"]
    CMD --> ORD["01-ordre-de-lecture.js<br/>PlayOrder : suivante, aléatoire"]
    CMD --> DISP["01-disponibilite.js<br/>Availability : la vidéo existe-t-elle ?"]
    CMD --> SET["02-volume-vitesse.js<br/>PlaybackSettings"]
    CMD --> POS["03-position.js<br/>ResumeTracker : reprise"]
    CMD --> GARD["03-reprise-apres-incident.js<br/>PlaybackGuard : coupures"]
    CMD --> LOC["03-fichiers-locaux.js<br/>LocalFiles (accueil)"]
    UI --> FS["03-plein-ecran.js<br/>03-defilement-plein-ecran.js"]
    UI -. "appelle (clic)" .-> CMD
    PAGE["05-interface-de-page.js<br/>onglets, favoris, liste"] --> UI
    INIT["00-init.js<br/>cfg, video, say, prefs"] -.-> CMD
```

Le lecteur audio est bâti sur le même modèle : `AudioPlayer` (`06-lecteur.js`) est le chef d'orchestre ; `PlayerView` (affichage de la carte), `TrackList` (liste),
`TrackInfo` (titre, artiste, pochette demandés au serveur), `PageChrome` (pastilles, « À propos », grand lecteur du téléphone), `PlayOrder` (ordre),
`PositionKeeper` (reprise) et `Spectrum` (visualisation) sont ses outils. `Palette` (couleur de la pochette) est utilisée par `PlayerView` et `Spectrum`.

---

## 4. Exemple complet : un clic sur « Vidéo suivante »

Pour voir tous les morceaux travailler ensemble :

1. **Le bouton** est dans le gabarit `frontend/templates/player/video_box.html` : `<button … data-act='next'>`.
2. **Le clic** est capté dans `js/watch/03-interface-du-lecteur.js` (`PlayerUI`), qui appelle `this.#host.next()`.
3. `#host` est le `VideoPlayer` (`js/watch/04-commandes.js`) : `next()` demande à `PlayOrder` (`01-ordre-de-lecture.js`) quelle est la vidéo suivante (ordre normal ou mélangé).
4. `VideoPlayer.#goto()` appelle `#available()`, qui utilise `Availability.files()` (`js/watch/01-disponibilite.js`).
5. Celui-ci fait `fetch('/playable?f=…')` → `app/handler.py` → `app/routes/player.py` `serve_playable()` → `app/playable.py` `video_problem()` : la vidéo existe-t-elle, est-elle lisible ?
6. Si oui, `#enter()` → `#leaveTo()` : le navigateur ouvre `/watch?f=<suivante>` et on **revient au §1** (une nouvelle page est fabriquée).
   Si non, la vidéo est retirée de la liste (`#remove()`), un message s'affiche (`say()`) et la suivante est essayée.

Autre exemple, côté style : *« je veux changer le bouton lecture du lecteur audio »* → le bouton est dans `templates/player/listen.html` (`id='b-play'`),
ses styles dans `css/listen.css` (`.lplayer .abtn.big`), son comportement dans `js/listen/04-affichage.js` (`PlayerView`).

---

## 5. Les feuilles de style

- `frontend/css/main/NN-*.css` : **style commun** à toutes les pages, collé par ordre de numéro (`00-base` d'abord, `16-favoris` en dernier).
  À spécificité égale, **le fichier le plus bas gagne**. Chaque fichier a un thème : `07-page-de-lecture-video`, `10-commandes-media`, `12-lecteur-youtube`…
- Un fichier à part par page *spécifique* : `listen.css`, `home.css`, `dashboard.css`, `image.css`, `markdown.css`.
- Les couleurs, bordures et espacements sont des variables CSS définies dans `00-base.css` (thèmes clair et sombre) : on les réutilise (`var(--accent)`, `var(--surface)`)
  plutôt que d'écrire des couleurs en dur. La carte du lecteur audio fait exception : elle garde son propre fond sombre dans les deux thèmes.

---

## 6. « Je veux modifier… » : où aller

| Je veux… | Fichier à ouvrir |
|---|---|
| Changer le texte ou l'ordre d'un bouton du lecteur vidéo | `templates/player/video_box.html` (HTML) + `js/watch/03-interface-du-lecteur.js` (comportement) |
| Changer ce que fait « suivante », « aléatoire », « répéter » | `js/watch/04-commandes.js` et `01-ordre-de-lecture.js` |
| Changer les règles qui décident si une vidéo est lisible | `app/playable.py` |
| Ajouter une page ou un service | une méthode dans `app/routes/…` + une ligne dans la table de `app/handler.py` |
| Changer l'apparence de la liste de vidéos | `css/main/07-page-de-lecture-video.css` |
| Changer l'apparence du lecteur audio | `css/listen.css` |
| Ajouter un fichier JavaScript à une page | le créer dans le bon dossier avec le bon numéro (il est recollé automatiquement) ; pour un script partagé : l'ajouter dans `app/assets.py` et dans les `doc_close(...)` des pages |
| Voir qui utilise une classe | `docs/carte-frontend.md` (ou chercher `NomDeLaClasse` dans le dossier) |

---

## 7. Pièges à connaître

- **Le numéro d'un fichier est son ordre d'exécution.** Renommer un fichier (`04-` → `02-`) peut casser le démarrage. Après tout ajout ou renommage, relancer
  `python3 tools/carte_frontend.py` pour mettre la carte à jour.
- **Pas d'`import`/`export`.** Si vous voyez une classe utilisée sans être importée, c'est normal : elle est dans le même dossier (voir la carte).
- **Les noms privés `#nom`** (par exemple `this.#guard`) ne sont accessibles que dans leur classe : pour qu'un autre fichier appelle une méthode, elle doit être publique
  (sans `#`), comme `next()` ou `previous()` de `VideoPlayer`.
- **Un test peut échouer après une modification de style.** Plusieurs tests (`tests/`) lisent le CSS et le JS comme du texte pour garantir la disposition (lecteur collé
  en haut sur téléphone, mode cinéma, etc.). Le message d'erreur indique la phrase attendue.
- **L'éditeur (`editor.bundle.js`) et `vendor/`** sont des fichiers tiers déjà assemblés : ne pas les modifier à la main.
