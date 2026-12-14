# Carte du frontend (générée)

> **Ne pas modifier à la main** : fichier produit par `python3 tools/carte_frontend.py` à partir du code. Les explications (pourquoi, dans quel ordre, comment lire) sont dans [architecture.md](architecture.md).

Dans un même dossier, les fichiers sont **concaténés dans l'ordre du tableau (ordre alphabétique des noms)** et partagent **une seule portée** : un fichier voit tout ce que déclarent les fichiers qui le précèdent (et, à l'exécution, ceux qui le suivent). La colonne « démarre » marque l'endroit où le dossier se met en marche (`new …()`).

## `js/browse/` — /browse (navigation, catégories)

11 fichiers, 1103 lignes ; assemblé par `app/assets.py` en `BROWSE_JS`.

| # | Fichier | Rôle | Déclare | Utilise (autres fichiers) | Utilisé par |
|---|---|---|---|---|---|
| 1 | `00-init.js` | Page de navigation : liste (recherche, filtres), menu d'actions des fichiers et dossiers, et boîtes de dialogue (suppression, renommage, création,… | `isValidName`, `postAction`, `runAction`, `Listing` | — | `02-suppression.js`, `03-renommage.js`, `06-dossiers.js`, `07-nouveau-fichier.js` |
| 2 | `00-tri.js` | Tri de la liste (dossiers et fichiers) : nom, date, taille, durée ou type, croissant ou décroissant. | `ListSort` | — | `07-nouveau-fichier.js` |
| 3 | `01-menu-d-actions.js` | La feuille (menu et boîtes de dialogue) : un seul panneau visible à la fois ; la page derrière ne défile plus. | `Sheet`, `ItemMenu` | `07-nouveau-fichier.js` | `07-nouveau-fichier.js` |
| 4 | `01-modes-d-affichage.js` | Mode d'affichage de la liste : grandes icônes, icônes moyennes (par défaut), petites icônes, liste ou détails. | `ViewMode` | — | `07-nouveau-fichier.js` |
| 5 | `02-suppression.js` | Suppression d'un fichier ou d'un dossier (déverrouillage requis ; aucun mot de passe n'est demandé ici). | `DeleteDialog` | `00-init.js`, `07-nouveau-fichier.js` | `07-nouveau-fichier.js` |
| 6 | `03-renommage.js` | Renommage d'un fichier ou d'un dossier (déverrouillage requis ; aucun mot de passe n'est demandé ici). | `RenameDialog` | `00-init.js`, `07-nouveau-fichier.js` | `07-nouveau-fichier.js` |
| 7 | `04-edition.js` | Édition refusée tant que l'accès est verrouillé : on l'indique, sans demander de mot de passe ici. | `EditLockedDialog` | `07-nouveau-fichier.js` | `07-nouveau-fichier.js` |
| 8 | `05-envoi-de-fichiers-videos.js` | Envoi de fichiers, vidéos et dossiers (déverrouillage requis). | `UploadDialog` | `05-envoi-par-glisser-deposer.js`, `07-nouveau-fichier.js` | `07-nouveau-fichier.js` |
| 9 | `05-envoi-par-glisser-deposer.js` | Troisième façon d'envoyer : glisser-déposer des fichiers (ou des dossiers) dans la feuille d'envoi. | `DropStage` | `07-nouveau-fichier.js` | `05-envoi-de-fichiers-videos.js` |
| 10 | `06-dossiers.js` | Création d'un dossier (mêmes droits que la création d'un fichier : cadenas si un mot de passe existe). | `MkdirDialog` | `00-init.js`, `07-nouveau-fichier.js` | `07-nouveau-fichier.js` |
| 11 | `07-nouveau-fichier.js` | Création d'un fichier : on choisit son nom ici, puis l'éditeur s'ouvre. | `NewFileDialog`, `sheet`, `deleteDialog`, `renameDialog`, `editDialog`, `menu` ▶ démarre `Listing`, `ListSort`, `ViewMode`, `Sheet`, `DeleteDialog`, `RenameDialog`, `EditLockedDialog`, `ItemMenu` | `00-init.js`, `00-tri.js`, `01-menu-d-actions.js`, `01-modes-d-affichage.js`, `02-suppression.js`, `03-renommage.js`, `04-edition.js`, `05-envoi-de-fichiers-videos.js`, `06-dossiers.js` | `01-menu-d-actions.js`, `02-suppression.js`, `03-renommage.js`, `04-edition.js`, `05-envoi-de-fichiers-videos.js`, `05-envoi-par-glisser-deposer.js`, `06-dossiers.js` |

## `js/dashboard/` — /dashboard

5 fichiers, 479 lignes ; assemblé par `app/assets.py` en `DASH_JS`.

| # | Fichier | Rôle | Déclare | Utilise (autres fichiers) | Utilisé par |
|---|---|---|---|---|---|
| 1 | `00-init.js` | Tableau de bord : appareils connectés, mémoire et disques, historique d'activité. | `HEADERS`, `config`, `el`, `getJson`, `Format` | — | `01-appareils.js`, `02-memoire-et-stockage.js`, `03-historique-et-analyse.js`, `04-actualisation.js` |
| 2 | `01-appareils.js` | La liste des appareils connectés, avec blocage / déblocage. | `DeviceList` | `00-init.js` | `04-actualisation.js` |
| 3 | `02-memoire-et-stockage.js` | Mémoire de l'appareil et capacité des disques configurés. | `SystemPanel` | `00-init.js` | `04-actualisation.js` |
| 4 | `03-historique-et-analyse.js` | Historique d'activité : courbe empilée, répartition, fichiers les plus consultés et liste récente, par appareil. | `HistoryPanel` | `00-init.js` | `04-actualisation.js` |
| 5 | `04-actualisation.js` | Le tableau de bord : chargement périodique des données et rafraîchissement des panneaux. | `Dashboard` ▶ démarre `Dashboard` | `00-init.js`, `01-appareils.js`, `02-memoire-et-stockage.js`, `03-historique-et-analyse.js` | — |

## `js/home/` — / (accueil)

3 fichiers, 207 lignes ; assemblé par `app/assets.py` en `HOME_JS`.

| # | Fichier | Rôle | Déclare | Utilise (autres fichiers) | Utilisé par |
|---|---|---|---|---|---|
| 1 | `00-outils.js` | Page d'accueil : petit outil partagé par les fichiers de ce dossier. | — | — | — |
| 2 | `01-selection-de-fichiers.js` | Accueil : modes Vidéo / Audio, choix et dépôt de fichiers pour le lecteur multimédia local. | `LocalPicker` ▶ démarre `LocalPicker` | — | — |
| 3 | `02-favoris-et-recherche.js` | Accueil : liste des favoris (mémorisés dans ce navigateur, voir frontend/js/shell.js) et recherche dans la page. | `favList`, `favEmpty`, `favCount`, `renderFavorites`, `applySearch` | — | — |

## `js/image/` — /image (visionneuse)

3 fichiers, 325 lignes ; assemblé par `app/assets.py` en `IMAGE_JS`.

| # | Fichier | Rôle | Déclare | Utilise (autres fichiers) | Utilisé par |
|---|---|---|---|---|---|
| 1 | `00-init.js` | Visionneuse d'images (page /image). | — | — | — |
| 2 | `01-ordre-des-images.js` | Ordre des images : celui de la liste du dossier (tri choisi dans la liste, mémorisé sous « fl:sort »), les fichiers cachés n'étant parcourus que si… | `ImageOrder` | — | `02-visionneuse.js` |
| 3 | `02-visionneuse.js` | Visionneuse : une image à la fois, ajustée à l'écran ; zoom (boutons, clavier, molette, double-clic, pincement), déplacement * (glisser), image… | `ImageViewer` ▶ démarre `ImageViewer` | `01-ordre-des-images.js` | — |

## `js/listen/` — /listen (lecteur audio)

10 fichiers, 1156 lignes ; assemblé par `app/assets.py` en `LISTEN_JS`.

| # | Fichier | Rôle | Déclare | Utilise (autres fichiers) | Utilisé par |
|---|---|---|---|---|---|
| 1 | `00-init.js` | Lecteur audio : liste des pistes, ordre de lecture, affichage, reprise de la position, boutons et clavier. | `tracks`, `audio`, `prefs`, `formatTime`, `say`, `formatSize`, `setIcon`, `isReady`, `RATES` | — | `01-ordre-de-lecture.js`, `02-informations-des-pistes.js`, `03-liste-des-pistes.js`, `04-affichage.js`, `05-interface-de-page.js`, `05-reprise-de-la-position.js`, `06-lecteur.js` |
| 2 | `01-ordre-de-lecture.js` | Ordre de lecture des pistes : dans l'ordre, ou mélangé (la piste en cours passe en premier). | `PlayOrder` | `00-init.js` | `06-lecteur.js` |
| 3 | `02-informations-des-pistes.js` | Informations des pistes (durée, titre, artiste, pochette) : demandées au serveur à la demande, une seule fois par piste. | `TrackInfo` | `00-init.js` | `06-lecteur.js` |
| 4 | `03-liste-des-pistes.js` | La liste des pistes : lignes cliquables, piste courante, informations chargées à mesure qu'on les voit, filtre (recherche de l'en-tête). | `TrackList` | `00-init.js`, `04-affichage.js` | `06-lecteur.js` |
| 5 | `04-affichage.js` | Tout ce que le lecteur affiche : bouton lecture, modes, volume, vitesse, barre de position, titre, pochette, écran de verrouillage. | `PlayerView` | `00-init.js`, `04-couleurs.js` | `03-liste-des-pistes.js`, `06-lecteur.js` |
| 6 | `04-couleurs.js` | Couleur dominante de la pochette (ou, sans pochette, couleur tirée du titre) : elle teinte la carte du lecteur, comme sur Spotify. | `Palette` | — | `04-affichage.js` |
| 7 | `05-interface-de-page.js` | Éléments de la carte du lecteur hors lecture : pastilles (format, débit, durée), « À propos de ce morceau », favoris, menu ⋯, plein écran, repli de… | `PageChrome` | `00-init.js` | `06-lecteur.js` |
| 8 | `05-reprise-de-la-position.js` | Position de lecture de CHAQUE piste : mémorisée pendant la visite et par le serveur (voir progress.js), reprise dès qu'on revient sur la piste. | `PositionKeeper` | `00-init.js` | `06-lecteur.js` |
| 9 | `05-spectre.js` | Spectre décoratif de la carte du lecteur : capsules qui s'animent pendant la lecture et retombent en pause, aux couleurs de la pochette. | `Spectrum` | — | `06-lecteur.js` |
| 10 | `06-lecteur.js` | Le lecteur : lecture, enchaînement des pistes, aléatoire et répétition, volume, vitesse, boutons, clavier et touches multimédia. | `AudioPlayer` ▶ démarre `AudioPlayer` | `00-init.js`, `01-ordre-de-lecture.js`, `02-informations-des-pistes.js`, `03-liste-des-pistes.js`, `04-affichage.js`, `05-interface-de-page.js`, `05-reprise-de-la-position.js`, `05-spectre.js` | — |

## `js/markdown/` — /view d'un .md (lecteur Markdown)

15 fichiers, 1410 lignes ; assemblé par `app/assets.py` en `MD_JS`.

| # | Fichier | Rôle | Déclare | Utilise (autres fichiers) | Utilisé par |
|---|---|---|---|---|---|
| 1 | `00-init.js` | préférence non mémorisée. | `EXT`, `source`, `store` | — | `01-url.js`, `07-document.js`, `08-sommaire.js`, `10-progression-repere-du-sommaire.js`, `11-reglages-de-lecture.js`, `12-diagrammes-mermaid.js` |
| 2 | `01-url.js` | Adresses : chemins relatifs résolus dans la bibliothèque, liens et images sûrs (jamais de javascript:). | `LinkResolver` | `00-init.js` | `02-inline.js`, `03-html-brut.js` |
| 3 | `02-inline.js` | Définitions du document utilisées par le rendu en ligne : références de liens et notes de bas de page. | `DocumentRefs`, `refs`, `InlineRenderer`, `inlineRenderer` ▶ démarre `DocumentRefs`, `InlineRenderer` | `01-url.js` | `05-titres.js`, `06-blocs.js`, `07-document.js` |
| 4 | `03-html-brut.js` | HTML brut dans le Markdown : lu dans un document inerte (DOMParser, rien ne s'exécute) ; seuls les balises et attributs sûrs sont gardés. | `HtmlSanitizer` | `01-url.js`, `07-document.js` | `06-blocs.js` |
| 5 | `04-coloration-syntaxique.js` | Noms de langages courants de Markdown qui ne sont pas des alias de highlight.js. | `LANG_ALIAS`, `DIAGRAM_LANGS`, `SyntaxHighlighter` | — | `06-blocs.js` |
| 6 | `05-titres.js` | Titres du document : identifiants uniques (ancres) et liste pour le sommaire. | `Headings`, `headings` ▶ démarre `Headings` | `02-inline.js`, `07-document.js` | `06-blocs.js`, `08-sommaire.js`, `09-navigation-interne.js` |
| 7 | `06-blocs.js` | Analyse des blocs Markdown : titres, listes (imbriquées, à cocher), citations et alertes, tableaux, code, HTML brut, <details>, paragraphes. | `RE_ATX`, `RE_HR`, `RE_LIST`, `RE_QUOTE`, `RE_TBL_SEP`, `RE_HTML_BLOCK`, `RE_HTML_INT`, `ALERTS`, `BlockParser`, `blockParser` ▶ démarre `BlockParser` | `02-inline.js`, `03-html-brut.js`, `04-coloration-syntaxique.js`, `05-titres.js` | `07-document.js` |
| 8 | `07-document.js` | Le document Markdown : préparation du texte et notes de bas de page. | `MarkdownDocument`, `art`, `sc`, `bar`, `tocNav`, `tocList`, `prep`, `body` | `00-init.js`, `02-inline.js`, `06-blocs.js` | `03-html-brut.js`, `05-titres.js`, `08-sommaire.js`, `09-navigation-interne.js`, `10-progression-repere-du-sommaire.js`, `11-reglages-de-lecture.js`, `12-copie-du-code-images.js`, `12-diagrammes-mermaid.js`, `13-informations-clavier-position-initiale.js` |
| 9 | `08-sommaire.js` | Le sommaire : liste des titres (jusqu'au niveau 4), panneau fixe sur grand écran, tiroir sur petit écran. | `TableOfContents`, `toc` ▶ démarre `TableOfContents` | `00-init.js`, `05-titres.js`, `07-document.js` | `09-navigation-interne.js`, `10-progression-repere-du-sommaire.js`, `13-informations-clavier-position-initiale.js` |
| 10 | `09-navigation-interne.js` | Liens internes (#ancre) : défilement doux dans la zone de lecture, tolérant aux accents et aux majuscules. | `InternalNavigation`, `navigation` ▶ démarre `InternalNavigation` | `05-titres.js`, `07-document.js`, `08-sommaire.js` | `13-informations-clavier-position-initiale.js` |
| 11 | `10-progression-repere-du-sommaire.js` | Barre de progression, repère de la section courante dans le sommaire, et mémorisation de la position de lecture. | `ReadingProgress`, `progress` ▶ démarre `ReadingProgress` | `00-init.js`, `07-document.js`, `08-sommaire.js` | `11-reglages-de-lecture.js`, `12-diagrammes-mermaid.js`, `13-informations-clavier-position-initiale.js` |
| 12 | `11-reglages-de-lecture.js` | Réglages de lecture : taille du texte (14 à 26 px), police (serif / sans), impression. | `ReadingSettings` ▶ démarre `ReadingSettings` | `00-init.js`, `07-document.js`, `10-progression-repere-du-sommaire.js` | — |
| 13 | `12-copie-du-code-images.js` | Copie du code (bouton « Copier ») et agrandissement des images. | `CodeCopy` ▶ démarre `CodeCopy` | `07-document.js` | — |
| 14 | `12-diagrammes-mermaid.js` | Diagrammes Mermaid : chaque bloc ```mermaid (figure.diagram, voir SyntaxHighlighter.diagramBlock) est dessiné en SVG par la bibliothèque * Mermaid… | `DiagramViewer`, `diagrams` ▶ démarre `DiagramViewer` | `00-init.js`, `07-document.js`, `10-progression-repere-du-sommaire.js` | `13-informations-clavier-position-initiale.js` |
| 15 | `13-informations-clavier-position-initiale.js` | Informations (mots, temps de lecture), raccourcis clavier et position de départ. | `ReaderPage` ▶ démarre `ReaderPage` | `07-document.js`, `08-sommaire.js`, `09-navigation-interne.js`, `10-progression-repere-du-sommaire.js`, `12-diagrammes-mermaid.js` | — |

## `js/transfers/` — envois de fichiers (SharedWorker)

3 fichiers, 835 lignes ; assemblé par `app/assets.py` en `TRANSFER_*`.

| # | Fichier | Rôle | Déclare | Utilise (autres fichiers) | Utilisé par |
|---|---|---|---|---|---|
| 1 | `engine.js` | Moteur d'envoi : file d'attente séquentielle, une requête POST en flux par fichier. | `TransferEngine` | — | `ui.js`, `worker.js` |
| 2 | `ui.js` | Envois de fichiers : panneau de progression commun à toutes les pages. | — | `engine.js`, `worker.js` | — |
| 3 | `worker.js` | ----- SharedWorker : un seul moteur pour toutes les pages ouvertes du site -----. | `clients`, `engine`, `broadcast`, `prune` ▶ démarre `TransferEngine` | `engine.js` | `ui.js` |

## `js/watch/` — /watch (lecteur vidéo) et lecteur de l'accueil

12 fichiers, 2595 lignes ; assemblé par `app/assets.py` en `WATCH_JS`.

| # | Fichier | Rôle | Déclare | Utilise (autres fichiers) | Utilisé par |
|---|---|---|---|---|---|
| 1 | `00-init.js` | Lecteur vidéo : ordre de lecture, volume et vitesse, reprise de la position, boutons et clavier. | `local`, `Progress`, `alive`, `video`, `prefs`, `say`, `setIcon`, `play`, `END_GUARD`, `SEEK_DELAY`, `seekBy` | — | `02-volume-vitesse.js`, `03-defilement-plein-ecran.js`, `03-fichiers-locaux.js`, `03-interface-du-lecteur.js`, `03-plein-ecran.js`, `03-position.js`, `03-reprise-apres-incident.js`, `04-commandes.js`, `05-interface-de-page.js` |
| 2 | `01-disponibilite.js` | Disponibilité des vidéos de la liste. | `Availability` | — | `04-commandes.js` |
| 3 | `01-ordre-de-lecture.js` | Ordre de lecture des vidéos du dossier : dans l'ordre, ou mélangé. | `PlayOrder` | — | `04-commandes.js` |
| 4 | `02-volume-vitesse.js` | Volume, muet et vitesse : appliqués au chargement, mémorisés d'une vidéo à l'autre (même quand on les change avec les contrôles natifs). | `PlaybackSettings` | `00-init.js` | `03-interface-du-lecteur.js`, `04-commandes.js` |
| 5 | `03-defilement-plein-ecran.js` | Défilement de la page et plein écran. | `FullscreenScroll`, `fullscreenScroll` ▶ démarre `FullscreenScroll` | `00-init.js` | `03-interface-du-lecteur.js` |
| 6 | `03-fichiers-locaux.js` | Lecteur de l'accueil : la liste des fichiers vidéo et audio de l'appareil (choisis ou déposés) et son affichage. | `LocalFiles` | `00-init.js` | `04-commandes.js` |
| 7 | `03-interface-du-lecteur.js` | Interface du lecteur (conventions de YouTube, Video.js et Plyr) : barre supérieure (retour, titre), barre de commandes qui se masque, position (plage… | `PlayerUI` | `00-init.js`, `02-volume-vitesse.js`, `03-defilement-plein-ecran.js`, `03-plein-ecran.js` | `04-commandes.js`, `05-interface-de-page.js` |
| 8 | `03-plein-ecran.js` | Plein écran : c'est le conteneur du lecteur qui passe en plein écran, jamais la balise <video> qui reste la même (ni recréée, ni rechargée) : sa… | `FullscreenKeeper`, `fullscreenKeeper` ▶ démarre `FullscreenKeeper` | `00-init.js` | `03-interface-du-lecteur.js` |
| 9 | `03-position.js` | Reprise de la lecture : dernière position de CET appareil, mémorisée par le serveur (voir progress.js). | `ResumeTracker` | `00-init.js` | `04-commandes.js` |
| 10 | `03-reprise-apres-incident.js` | Garde-fou de la lecture : retient la dernière bonne position, repart de là si le flux se coupe (réseau, sauts rapprochés…) et empêche « lecture » de… | `PlaybackGuard` | `00-init.js` | `04-commandes.js` |
| 11 | `04-commandes.js` | Le lecteur : enchaînement des vidéos, aléatoire et répétition, clavier et touches multimédia (les boutons sont dans PlayerUI). | `VideoPlayer`, `player` ▶ démarre `VideoPlayer` | `00-init.js`, `01-disponibilite.js`, `01-ordre-de-lecture.js`, `02-volume-vitesse.js`, `03-fichiers-locaux.js`, `03-interface-du-lecteur.js`, `03-position.js`, `03-reprise-apres-incident.js` | — |
| 12 | `05-interface-de-page.js` | Page de lecture : fil d'Ariane, onglets (Détails, Suggestions, Activité), favoris, affichage liste / grille du dossier, menu des vidéos, recherche… | — | `00-init.js`, `03-interface-du-lecteur.js` | — |

## Scripts partagés (`js/*.js`)

Insérés tels quels dans les pages qui en ont besoin (voir l'ordre des blocs de chaque page dans architecture.md). « — » dans « Expose » : script autonome, qui agit dès qu'il est inséré (il ne met rien à disposition des autres).

| Script | Expose | Utilisé par |
|---|---|---|
| `decorate.js` | — | — |
| `error-page.js` | — | — |
| `hover-preview.js` | — | — |
| `lock.js` | — | — |
| `nav.js` | `BiblioNav` | `browse/`, `image/`, `listen/`, `watch/`, `viewer.js` |
| `preview.js` | — | — |
| `progress.js` | `Progress` | `listen/`, `watch/` |
| `shell.js` | `BiblioFavs` | `browse/`, `home/`, `listen/`, `watch/` |
| `sleep-timer.js` | `SleepTimer` | `listen/`, `watch/` |
| `theme.js` | — | — |
| `trash.js` | — | — |
| `viewer.js` | — | — |
