<div align="center">

# 📚 Biblio

**Votre bibliothèque personnelle, légère et auto-hébergée.**<br>
Pointez un dossier : Biblio le rend consultable depuis n'importe quel navigateur du réseau local.

[![Licence MIT](https://img.shields.io/badge/licence-MIT-22c55e?style=flat-square)](LICENSE)
[![Python 3.12 | 3.13](https://img.shields.io/badge/python-3.12%20%7C%203.13-3776ab?style=flat-square&logo=python&logoColor=white)](#prérequis)
[![Aucune dépendance](https://img.shields.io/badge/d%C3%A9pendances-aucune-8b5cf6?style=flat-square)](#prérequis)
[![Windows | macOS | Linux | Android](https://img.shields.io/badge/plateformes-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20Android-0ea5e9?style=flat-square)](#compatibilité-par-système)
[![Front-end JavaScript vanilla](https://img.shields.io/badge/front--end-JavaScript%20vanilla-f7df1e?style=flat-square&logo=javascript&logoColor=black)](#frontend--html-css-javascript)
[![Thème clair et sombre](https://img.shields.io/badge/th%C3%A8me-clair%20%2F%20sombre-1e293b?style=flat-square)](#aperçu)
[![Tests unittest](https://img.shields.io/badge/tests-unittest-4f8cff?style=flat-square)](#lancer-les-tests)
[![Interface en français](https://img.shields.io/badge/interface-fran%C3%A7ais-ec4899?style=flat-square)](#fonctionnalités)
[![Dernier commit](https://img.shields.io/github/last-commit/styjii/biblio?style=flat-square)](https://github.com/styjii/biblio/commits)
[![Étoiles](https://img.shields.io/github/stars/styjii/biblio?style=flat-square)](https://github.com/styjii/biblio/stargazers)

[**Démarrage rapide**](#démarrage-rapide) · [**Fonctionnalités**](#fonctionnalités) · [**Configuration**](#configuration) · [**Sécurité**](#sécurité) · [**Dépannage**](#dépannage)

<br>

<img src="docs/screenshots/tableau-de-bord-sombre.png" alt="Tableau de bord de Biblio en thème sombre" width="860">

</div>

Navigation, lecture et édition de texte et de code (mode Vim), aperçu Markdown et pages web, lecteurs vidéo et audio, visionneuse
d'images et de PDF, envoi de fichiers, corbeille et tableau de bord de supervision, le tout dans une interface moderne qui
s'adapte au téléphone comme à l'ordinateur.

> **Aucune dépendance Python** au-delà de la bibliothèque standard : pas de `pip install`, pas de base de données, pas de
> compilation du front-end.

## Sommaire

- [Pourquoi Biblio](#pourquoi-biblio)
- [Aperçu](#aperçu)
- [Fonctionnalités](#fonctionnalités)
- [Prérequis](#prérequis)
- [Installation](#installation)
- [Démarrage rapide](#démarrage-rapide)
- [Utilisation](#utilisation)
- [Configuration](#configuration)
- [Sécurité](#sécurité)
- [Envoi de fichiers : vérifications](#envoi-de-fichiers--vérifications)
- [Guide des fonctionnalités](#guide-des-fonctionnalités)
- [Architecture](#architecture)
- [Développement](#développement)
- [Dépannage](#dépannage)
- [Licence et composants tiers](#licence-et-composants-tiers)

## Pourquoi Biblio

| | |
|---|---|
| **Simple à lancer** | Un fichier `.env`, une commande : `python3 server.py`. Rien à installer ni à compiler. |
| **Tout dans le navigateur** | Vidéo, audio, images, PDF, texte, code, Markdown et pages web s'ouvrent avec le bon lecteur, sur n'importe quel appareil. |
| **Pensé pour le mobile** | Lecteur vidéo à gestes, zone fixe en portrait, listes tactiles, thème clair ou sombre. |
| **Prudent par défaut** | Jeton d'accès, cadenas à mot de passe, mode lecture seule, anti force brute, chemins verrouillés, bac à sable pour les pages web. |
| **Supervisable** | Tableau de bord : mémoire, disques, appareils connectés, historique d'activité, blocage par adresse IP. |
| **Multiplateforme** | Linux, macOS, Windows et Android (Termux). |

## Aperçu

<table>
  <tr>
    <td align="center"><b>Thème clair</b></td>
    <td align="center"><b>Mobile</b></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/tableau-de-bord-clair.png" alt="Tableau de bord en thème clair"></td>
    <td><img src="docs/screenshots/tableau-de-bord-mobile.png" alt="Tableau de bord sur téléphone" width="260"></td>
  </tr>
</table>

## Fonctionnalités

| Domaine | Ce que fait Biblio |
|---|---|
| Accueil | Choix du dossier d'entrée (dossier courant et disques du `.env`), fichiers récents, dossiers populaires, favoris (dossiers, fichiers et vidéos, ajoutés depuis le menu « ⋯ » ou l'étoile ; mémorisés dans le navigateur), lecteur multimédia local (glisser-déposer, sans envoi au serveur) |
| Navigation | Dossiers et fichiers en cartes, fil d'Ariane, recherche dans le dossier, filtres par catégorie, modes d'affichage (grandes icônes, liste, détails…), tri (nom, date, taille, durée, type), miniatures des vidéos |
| Texte et code | Lecture et édition avec CodeMirror, mode Vim, numéros de ligne, retour à la ligne, taille du texte réglable |
| Markdown | Aperçu rendu dans le navigateur : sommaire, progression de lecture, réglages de lecture, copie du code, impression |
| Pages web | Aperçu isolé (sandbox) des fichiers HTML, avec navigation entre les pages du dossier |
| Vidéo | Lecteur complet : sous-titres, vitesse, mode cinéma, image dans l'image, liste de lecture du dossier, reprise de la position |
| Audio | Lecteur avec liste de lecture, pochettes et tags, lecture aléatoire, répétition, touches multimédia du téléphone |
| Images | Visionneuse interactive : zoom (boutons, clavier, molette, pincement), précédente / suivante, plein écran, retour à la liste |
| PDF | Visionneuse pdf.js (ou lecteur du navigateur si pdf.js est absent) |
| Fichiers | Création de fichiers et de dossiers, renommage, suppression, envoi de fichiers et de dossiers, téléchargement d'un dossier en ZIP |
| Accès | Jeton d'accès dans le lien, cadenas protégé par mot de passe pour les actions d'écriture, mode lecture seule |
| Supervision | Tableau de bord : mémoire (Windows, macOS, Linux), espace libre de chaque disque, appareils connectés, historique d'activité, blocage par adresse IP |
| Corbeille (`/trash`) | Éléments supprimés du dossier d'entrée actif : restaurer, supprimer définitivement, vider (cadenas requis) |
| Barres latérales | Navigation et listes de médias (vidéos, playlist, file d’attente) affichables ou masquables avec les boutons de l’en-tête ; choix mémorisé dans le navigateur |
| Interface | Thème clair et sombre, adaptée au téléphone comme à l'ordinateur, sans aucune étape de compilation, textes en français |

### Compatibilité par système

| | Linux | macOS | Windows | Android (Termux) |
|---|---|---|---|---|
| Serveur Biblio | oui | oui | oui | oui |
| Mémoire du tableau de bord | `/proc/meminfo` | `vm_stat` | `GlobalMemoryStatusEx` | `/proc/meminfo` |
| Installer `ffmpeg` | `sudo apt install ffmpeg` | `brew install ffmpeg` | `winget install Gyan.FFmpeg` (ou dossier `ffmpeg\bin`) | `pkg install ffmpeg` |
| Protéger le `.env` | `chmod 600 .env` | `chmod 600 .env` | droits NTFS du dossier (pas d'avertissement) | `chmod 600 .env` |
| Lancement en service | systemd | `launchd` ou terminal | Planificateur de tâches | `termux-wake-lock` |

## Prérequis

- Python 3 récent (développé avec Python 3.13, testé aussi avec 3.12). Linux, macOS, Windows, et aussi Android via Termux.
- Un navigateur moderne (Chrome, Firefox, Safari, Edge, Samsung Internet).
- Facultatif :
  - `ffmpeg` et `ffprobe` : miniatures des vidéos et des images, durées des vidéos, pochettes et tags audio. Sans eux, Biblio fonctionne,
    mais sans ces aperçus. Installation : Windows `winget install Gyan.FFmpeg` (puis rouvrir le terminal), macOS `brew install ffmpeg`,
    Debian et Ubuntu `sudo apt install ffmpeg`, Termux `pkg install ffmpeg`. Biblio les cherche dans le `PATH`, dans `ffmpeg/bin/` à côté de
    `server.py` et aux emplacements usuels (winget, Chocolatey, Scoop, Homebrew) ; sinon, `BIBLIO_FFMPEG` / `BIBLIO_FFPROBE` dans le `.env`.
  - `node` : uniquement pour que les tests vérifient que les scripts assemblés sont du JavaScript valide.

## Installation

### Linux, macOS, Termux

```bash
git clone https://github.com/styjii/biblio.git
cd biblio
cp .env.example .env
chmod 600 .env
```

### Windows (PowerShell)

```powershell
git clone https://github.com/styjii/biblio.git
cd biblio
Copy-Item .env.example .env
notepad .env        # renseigner BIBLIO_DISKS, par exemple : BIBLIO_DISKS=D:\Films=Films;E:\Musique=Musique
python server.py
```

Sous Windows, il n'y a pas de `chmod` : l'accès au `.env` dépend des droits NTFS de votre dossier utilisateur. Pour les miniatures
des vidéos, installez `ffmpeg` (voir [Prérequis](#prérequis) et [Dépannage](#dépannage)).

Le dépôt contient tout ce qu'il faut : l'éditeur de texte (`editor.bundle.js`) et pdf.js (`legacy/`) sont fournis.

## Démarrage rapide

```bash
# 1. dans le .env : au moins un dossier d'entrée, avec un nom explicite
BIBLIO_DISKS=/mnt/ext0=Disque externe;/sdcard=Disque interne

# 2. lancement (le dossier en argument est facultatif : il devient « Dossier courant » sur la page d'accueil)
python3 server.py [/chemin/vers/mon/dossier]
```

Au démarrage, Biblio affiche les adresses à ouvrir :

```
Bibliothèque : dossiers d'entrée proposés sur la page d'accueil
  - Dossier courant : /chemin/vers/mon/dossier [dossier courant]
  - Disque externe : /mnt/ext0
  - Disque interne : /sdcard
Configuration : /chemin/vers/biblio/.env
Local   : http://localhost:8088/?token=XXXXXXXXXXXXXXXX
Réseau  : http://192.168.1.20:8088/?token=XXXXXXXXXXXXXXXX
```

Ouvrir l'adresse « Réseau » depuis un autre appareil du même réseau. Le jeton est mémorisé dans un cookie : il
n'est plus nécessaire dans l'adresse ensuite. Le jeton est créé automatiquement au premier démarrage et écrit dans
le `.env`. **Gardez le lien privé** : il donne accès aux fichiers.

## Utilisation

```
python3 server.py [dossier] [-p PORT] [-r] [-e FICHIER_ENV] [-j DOSSIER_PDFJS]
```

| Option | Rôle | Défaut |
|---|---|---|
| `dossier` | Dossier courant, proposé sur la page d'accueil en plus des chemins de `BIBLIO_DISKS` | aucun (ou `BIBLIO_DOCS`) |
| `-p`, `--port` | Port d'écoute | `8088` (ou `BIBLIO_PORT`) |
| `-r`, `--readonly` | Désactive toute écriture : édition, suppression, renommage, envoi | désactivé |
| `-e`, `--env` | Fichier `.env` à utiliser (ou `BIBLIO_ENV`) | `.env` à côté de `server.py` |
| `-j`, `--pdfjs` | Dossier contenant `legacy/web/viewer.html` (ou `BIBLIO_PDFJS`) | `legacy/` du projet |
| `--reset-index` | Supprime le fichier d'index des catégories (`index.json`) ; il est recréé aussitôt par un parcours complet | désactivé |
| `-h`, `--help` | Aide | |

Exemples :

```bash
python3 server.py                               # dossiers du .env (BIBLIO_DISKS), port 8088
python3 server.py ~/Documents -p 9000           # autre dossier, autre port
python3 server.py /mnt/ext0/films --readonly    # consultation seule
python3 server.py ~/Documents -e /etc/biblio.env
```

Arrêt : `Ctrl+C` (ou signal `SIGTERM`). L'historique d'activité et les positions de lecture sont alors enregistrés.

### Lancer en service

**Linux (systemd)**

```ini
# ~/.config/systemd/user/biblio.service
[Unit]
Description=Biblio

[Service]
ExecStart=/usr/bin/python3 /chemin/vers/biblio/server.py /chemin/vers/mon/dossier
Restart=on-failure

[Install]
WantedBy=default.target
```

```bash
systemctl --user enable --now biblio
```

**Windows** : créer une tâche dans le *Planificateur de tâches* (déclencheur « À l'ouverture de session », action « Démarrer un
programme » : `python`, argument `C:\chemin\biblio\server.py`, dossier de démarrage `C:\chemin\biblio`).

**Android (Termux)** : `termux-wake-lock` avant de lancer `python3 server.py` empêche le téléphone de mettre le serveur en veille.

## Configuration

La configuration se fait dans le fichier `.env` (copie de `.env.example`). Format : une ligne `CLE=valeur`, sans
commentaire en fin de ligne, guillemets facultatifs. **Une variable d'environnement du même nom l'emporte** sur le
fichier.

| Variable | Rôle | Défaut |
|---|---|---|
| _Modèle_ | Le fichier `.env.example` liste toutes les options, commentées : `cp .env.example .env && chmod 600 .env`, puis adapte-le | |
| `BIBLIO_TOKEN` | Jeton d'accès (lien `?token=…`). Absent : généré et écrit dans le `.env` au premier démarrage | généré |
| `BIBLIO_PASSWORD` | Mot de passe du cadenas : renommer, supprimer, envoyer des fichiers. Absent ou vide : ces actions sont désactivées | aucun |
| `BIBLIO_TRASH` | Corbeille : `1` (défaut) = « supprimer » déplace l'élément dans la corbeille, restaurable ; `0` = suppression définitive immédiate | `1` |
| `BIBLIO_TRASH_DAYS` | Jours de conservation avant vidage automatique de la corbeille (`0` = jamais) | `0` |
| `BIBLIO_INDEX_DEPTH` | Niveaux de sous-dossiers parcourus par « Mettre à jour les fichiers » (catégories) sous chaque dossier d'entrée ; `0` = la racine seule. Si la valeur change, l'index des catégories est recréé au démarrage suivant | `3` |
| `BIBLIO_MAX_UPLOAD_MB` | Taille maximale d'un fichier envoyé, en Mo (`0` = illimitée) | `4096` |
| `BIBLIO_UPLOAD_ALLOWED` | Types de fichiers acceptés à l'envoi : catégories (`image`, `video`, `audio`, `document`, `text`, `code`, `web`, `archive`), extensions avec leur point (`.pdf`) et `sans-extension`, séparées par des virgules. Vide : tous les types sont acceptés (sauf ceux de `BIBLIO_UPLOAD_BLOCKED`) | vide |
| `BIBLIO_UPLOAD_BLOCKED` | Types refusés à l'envoi (mêmes valeurs). Remplace la liste par défaut ; `none` = aucun type refusé | `.exe .com .scr .pif .bat .cmd .msi .msp .vbs .vbe .wsf .wsh .hta .cpl .lnk .reg .ps1` |
| `BIBLIO_DASHBOARD_PASSWORD` | Mot de passe du tableau de bord. Absent : `BIBLIO_PASSWORD` est utilisé ; sans aucun des deux, le tableau de bord est désactivé | `BIBLIO_PASSWORD` |
| `BIBLIO_DISKS` | Dossiers d'entrée, `chemin=Nom` séparés par des points-virgules : autant que voulu, **au moins un** (ou un dossier passé en argument), chacun avec un nom explicite. Page d'accueil et tableau de bord | aucun |
| `BIBLIO_DOCS` | Dossier courant quand aucun n'est passé en argument | aucun |
| `BIBLIO_PORT` | Port d'écoute | `8088` |
| `BIBLIO_ENV` | Chemin du fichier `.env` | `.env` du projet |
| `BIBLIO_PDFJS` | Dossier contenant pdf.js | `legacy/` du projet |
| `BIBLIO_FFMPEG`, `BIBLIO_FFPROBE` | Chemin de `ffmpeg` / `ffprobe` (fichier, ou dossier qui le contient) quand ils ne sont pas dans le `PATH`. `ffprobe` est cherché à côté de `ffmpeg` | recherche automatique |

Données de fonctionnement, enregistrées dans `~/.config/biblio/` (ou `$XDG_CONFIG_HOME/biblio/`) :

| Fichier | Contenu |
|---|---|
| `blocked_devices.json` | Appareils bloqués depuis le tableau de bord |
| `history.json` | Historique d'activité du tableau de bord |
| `playback.json` | Dernière position de lecture de chaque appareil (conservée 180 jours) |

Les miniatures, durées, tags et pochettes sont mises en cache dans `~/.cache/biblio/` (ou `$XDG_CACHE_HOME/biblio/`).

## Sécurité

Biblio est conçu pour un réseau local de confiance. Voici ce qu'il met en place :

- **Jeton d'accès** : sans lui, toute page répond « verrouillé ». Il est comparé en temps constant et conservé dans un
  cookie `HttpOnly` et `SameSite=Strict`.
- **Cadenas** : renommer, supprimer, créer, enregistrer et envoyer exigent d'avoir déverrouillé l'accès avec
  `BIBLIO_PASSWORD`. Le mot de passe n'est demandé qu'au déverrouillage ; la session déverrouillée vit en mémoire et
  disparaît au redémarrage du serveur.
- **Anti force brute** : 5 essais de mot de passe par adresse IP, puis blocage de 60 secondes ; chaque échec est
  ralenti.
- **Requêtes d'écriture** : réservées aux requêtes `POST` portant l'en-tête `X-Requested-With: biblio` et le cookie
  d'accès.
- **Envoi** : un jeton d'envoi à durée limitée (15 minutes, renouvelé pendant l'envoi) est délivré après
  déverrouillage. **Tout est vérifié avant le transfert, côté serveur** (voir « Envoi de fichiers : vérifications » plus bas)
  et l'envoi n'est publié qu'une fois le fichier entièrement reçu : jamais de fichier partiel.
- **Chemins** : tout chemin est résolu sous le dossier servi ; les `..` et chemins absolus sont refusés. Le fichier
  `.env` n'est jamais lisible, modifiable ni inclus dans un ZIP, et le dossier qui contient le programme ou le `.env`
  ne peut être ni supprimé ni déplacé.
- **Contenu servi** : les fichiers texte et web sont envoyés avec `Content-Security-Policy: sandbox`. Les aperçus de
  pages web sont isolés dans un bac à sable (`/s/<jeton>/…`).
- **Mode lecture seule** (`-r`) : aucune écriture possible, quel que soit le mot de passe.
- **Appareils** : le tableau de bord permet de bloquer une adresse IP.

Recommandations :

- N'exposez pas Biblio directement sur Internet : le serveur parle HTTP sans chiffrement. Si vous devez l'ouvrir à
  distance, placez-le derrière un VPN ou un proxy inverse HTTPS.
- Protégez le `.env` : `chmod 600 .env` (Biblio avertit au démarrage si le fichier est lisible par d'autres).
- Ne versionnez jamais le `.env` (le `.gitignore` fourni l'exclut).
- Choisissez des mots de passe longs et différents pour le cadenas et le tableau de bord.

## Envoi de fichiers : vérifications

Avant qu'un seul octet ne parte, le navigateur demande au serveur un **contrôle préalable** du lot entier (`POST /upload-check`).
Le serveur refait ensuite les mêmes contrôles à chaque `POST /upload`, avant de lire le corps de la requête : un client modifié
ou un dossier qui a changé entre-temps ne contourne rien. Un fichier qui échoue à l'une des vérifications n'est pas envoyé et
l'interface affiche la raison précise.

| Vérification | Ce qui est contrôlé |
|---|---|
| Fichier | Source lisible et inchangée depuis sa sélection (côté navigateur) ; doublon dans la destination, dans le lot et envoi déjà en cours vers le même fichier ; un fichier existant n'est remplacé que si « Remplacer » est coché, et jamais s'il est protégé en écriture ou si ce n'est pas un fichier ordinaire |
| Stockage | Taille maximale (`BIBLIO_MAX_UPLOAD_MB`) ; espace libre ≥ taille du fichier + marge de sécurité (la plus grande de 64 Mo et 2 % de la taille), en comptant les envois en cours et les fichiers précédents du lot |
| Accessibilité | Dossier de destination existant et réellement inscriptible (essai de création, pas seulement les drapeaux du système) ; intégrité : taille reçue = taille annoncée, et SHA-256 vérifié avant publication quand le navigateur peut le calculer (fichiers jusqu'à 32 Mo, contexte sécurisé HTTPS ou `localhost`) |
| Sécurité | Types de fichiers autorisés (`BIBLIO_UPLOAD_ALLOWED` / `BIBLIO_UPLOAD_BLOCKED`, dernière extension seule prise en compte) ; noms refusés : chemin absolu, `..`, caractères de contrôle, `.fl-tmp`, dossier de la corbeille et, sous Windows, caractères interdits, noms réservés (`CON`, `NUL`…) et flux alternatifs (`fichier:flux`) |
| Concurrence | Un seul envoi à la fois vers un même fichier ; l'espace disque de chaque envoi en cours est réservé, donc deux gros envois simultanés ne se disputent pas le même espace libre |

L'écriture se fait dans un fichier temporaire voisin (`.up-….fl-tmp`), vérifié puis publié d'un coup. En cas d'échec ou de
coupure, le temporaire est supprimé, les dossiers créés pour l'occasion sont retirés et le fichier d'origine reste intact. Après
un arrêt brutal du serveur, les temporaires restés sur le disque sont supprimés au démarrage suivant. Un envoi qui ne reçoit plus
un seul octet pendant 2 minutes est abandonné.

## Guide des fonctionnalités

### Page d'accueil (`/`)

- **Dossier d'entrée** : une carte par chemin de `BIBLIO_DISKS` (nom explicite et chemin), plus le « Dossier courant »
  s'il a été passé en argument. Un clic ouvre la liste des fichiers de ce dossier. Le choix est mémorisé par navigateur
  (cookie) : chaque appareil a son propre dossier actif. Un chemin introuvable (disque non monté) est signalé et n'est
  pas cliquable. Ouvrir deux disques dans deux onglets du même navigateur n'est pas possible : le dernier choisi l'emporte.
- **Fichiers récents** : les derniers fichiers que **cet appareil** a ouverts (30 derniers jours, vidéo, audio,
  PDF, texte, web, images). Un clic réactive le bon dossier d'entrée puis ouvre le fichier. Les fichiers supprimés
  sont ignorés.
- **Lecteur multimédia** : c'est **le même lecteur que la page de lecture vidéo** (même gabarit `player/video_box`,
  mêmes commandes, mêmes raccourcis, même script `frontend/js/watch/`, même mise en page : liste à droite, lecteur fixe
  sur mobile), en mode « local ». Tu choisis ou tu glisses (n'importe où sur la page) des vidéos et des sons de
  l'appareil ; le navigateur les lit directement depuis le disque (URL locale) : **rien n'est copié ni envoyé au
  serveur**. La liste d'attente remplace « Dans ce dossier » (clic pour lire, × pour retirer, précédent / suivante,
  aléatoire, répétition, lecture automatique). Différences voulues : pas de reprise de position mémorisée par le
  serveur, pas de sous-titres externes, et un son s'affiche sur une image de remplacement.

### Navigation (`/browse`)

- **Cartes** par type de fichier (vidéo, audio, image, PDF, texte, code, web, archive…), avec miniatures pour les
  vidéos et aperçu animé au survol (souris) ou à l'appui maintenu (tactile).
- **Fil d'Ariane** pour remonter dans l'arborescence.
- **Recherche** dans le dossier courant (champ « Rechercher dans ce dossier… »).
- **Filtres** par catégorie de fichiers, et interrupteur pour afficher ou masquer les fichiers cachés.
- **Tri** par nom (ordre naturel), date, taille, durée ou type, croissant ou décroissant. Le choix est mémorisé dans le
  navigateur. Les valeurs inconnues passent toujours en dernier.
- **Affichage** : le sélecteur « Affichage », à côté du tri, change la présentation de la liste : *grandes icônes*
  (vignettes 16/9), *icônes moyennes* (cartes, par défaut), *petites icônes* (tuiles carrées), *liste* (lignes compactes
  sur plusieurs colonnes) et *détails* (tableau : nom, modifié le, taille, type). Les images ont leur miniature (ffmpeg)
  dans tous les modes sauf « moyennes ». Le choix est un **réglage global** : il s'applique à tous les dossiers et
  sous-dossiers parcourus, reste en place quand on navigue, et est mémorisé dans le navigateur (les autres onglets le
  suivent).
- **Menu d'actions** de chaque élément : ouvrir, éditer, renommer, supprimer, télécharger. Un dossier se télécharge en
  archive ZIP construite au fil de l'envoi (le `.env` en est exclu, les raccourcis vers des dossiers ne sont pas suivis).

### Visionneuse d'images (`/image`)

Un clic sur une image de la liste l'ouvre dans la visionneuse. Elle parcourt les images du dossier dans l'ordre de la
liste (tri choisi, fichiers cachés seulement s'ils sont affichés) ; l'adresse suit l'image affichée.

| Action | Bouton | Raccourci clavier |
|---|---|---|
| Retour à la liste | « Liste » | `Échap`, `L` ou `Retour arrière` |
| Image précédente / suivante | flèches de la barre ou de l'image | `←` `P` `Page ↑` / `→` `N` `Page ↓` |
| Première / dernière image | — | `Début` / `Fin` |
| Zoom avant / arrière | loupes + et − | `+` / `-` |
| Ajusté à l'écran | cadre, ou clic sur le pourcentage | `0` |
| Taille réelle (100 %) | clic sur le pourcentage (si l'image est plus grande) | `1` |
| Plein écran | flèches | `F` (`Échap` le quitte) |

Aussi : molette (zoom sous le curseur), double-clic (ajusté ↔ 100 %), glisser pour déplacer, pincement et balayage
horizontal au doigt. Une image illisible affiche un message. Les miniatures des images viennent de `/thumb` (ffmpeg,
mises en cache) ; sans ffmpeg, l'icône du type reste affichée.

### Lecture et édition de texte

Basés sur CodeMirror (bundle `editor.bundle.js`).

- **Lecture seule** (`/view`) et **édition** (`/edit`), avec coloration selon le type de fichier.
- **Mode Vim** activable ou non (bouton « Vim »), avec une barre de touches d'aide (bouton « Touches »).
- Numéros de ligne, retour à la ligne, taille du texte de 10 à 26 px, recherche dans le fichier.
- Ligne d'état : position du curseur, nombre de lignes, langage détecté, indicateur de modifications non enregistrées.
- Limites : 2 Mo pour la lecture et l'édition, 5 Mo pour l'enregistrement.
- Les préférences (taille, retour à la ligne, numéros, Vim) sont mémorisées dans le navigateur.

Types reconnus comme texte : `.txt`, `.srt`, `.vtt`, `.csv`, `.log`, `.ini`, `.conf`, `.tex`, `.patch`… ; comme code :
`.py`, `.js`, `.ts`, `.java`, `.c`, `.cpp`, `.rs`, `.go`, `.php`, `.rb`, `.sh`, `.sql`, `.css`, `.json`, `.yml`, `.toml`,
`.xml`, `.md`, `.ipynb`… (voir `app/filetypes.py`).

### Aperçu Markdown

Le rendu se fait dans le navigateur (`frontend/js/markdown/`) : l'analyse du Markdown est propre au projet, la coloration du code
(highlight.js) et les diagrammes (Mermaid) viennent des bibliothèques du dossier `vendor/`.

- Titres, listes, tableaux, citations, code, liens de référence, notes de bas de page, en-tête YAML.
- Coloration syntaxique d'une soixantaine de langages (Python, JavaScript, TypeScript, shell, C, Java, PHP, SQL, JSON, YAML,
  HTML, CSS, Dockerfile, diff…) aux couleurs du thème clair ou sombre ; bouton « Copier », agrandissement des images.
- **Diagrammes Mermaid** : un bloc ```` ```mermaid ```` est dessiné en SVG (flowchart, sequenceDiagram, classDiagram,
  stateDiagram, erDiagram, gantt, pie, journey, mindmap, timeline, gitGraph…). Adaptés à la largeur de la page et au thème
  (redessinés quand il change), avec zoom (boutons, Ctrl + molette, touches `+` `-` `0`), défilement et déplacement à la souris,
  plein écran (`F`), affichage du code. Une erreur de syntaxe n'affecte que son diagramme : message précis et code conservé.
- Encadrés d'alerte (information, astuce, attention, danger).
- HTML brut filtré : seules les balises et attributs sûrs sont conservés, rien ne s'exécute.
- Liens relatifs résolus dans la bibliothèque : les fichiers voisins s'ouvrent avec le bon lecteur.
- **Sommaire** (jusqu'au niveau 4) : panneau fixe sur grand écran, tiroir sur petit écran (touche `T`), repère de la
  section courante.
- Barre de progression, temps de lecture estimé, position de lecture mémorisée.
- Réglages : taille du texte (14 à 26 px), police avec ou sans empattement, impression.

### Aperçu de pages web

Les fichiers `.html`, `.htm`, `.xhtml` et `.svg` s'ouvrent en aperçu dans une zone isolée, avec les liens et ressources
du dossier. Un bouton ouvre la page dans un nouvel onglet ; un autre affiche le code source.

### Lecteur vidéo (`/watch`)

Lecteur professionnel (conventions de YouTube, Video.js et Plyr) : les commandes natives du navigateur sont remplacées
par une interface dessinée par `frontend/js/watch/03-interface-du-lecteur.js` (classe `PlayerUI`) et
`frontend/css/main/12-lecteur-youtube.css`. Sans JavaScript, l'attribut `controls` de la balise `<video>` garde les
commandes natives.

Formats : `.mp4`, `.webm`, `.mkv`, `.mov`, `.m4v`, `.avi`, `.ogv` (selon la prise en charge du navigateur).

- **Liste de lecture** : les vidéos du dossier, avec lecture automatique de la suivante, lecture aléatoire et
  répétition.
- **Sous-titres** : les fichiers `.srt` placés à côté de la vidéo sont détectés et convertis en WebVTT à la volée ;
  ils ne sont pas listés dans la navigation. Un bouton « sous-titres » (touche `C`), à gauche du bouton des paramètres,
  les active ou les désactive : il n'apparaît que si la vidéo a au moins une piste, et reste marqué tant qu'une piste
  est affichée. Le choix de la piste se fait dans le menu des paramètres, et la dernière langue choisie est mémorisée.
- **Reprise** : la dernière position de chaque vidéo est mémorisée côté serveur, par appareil (`ResumeTracker`,
  `03-position.js`) ; `PlaybackGuard` (`03-reprise-apres-incident.js`) reprend la lecture après une coupure du réseau.
- **Style** : tout se règle avec les jetons `--vp-…` en tête de `12-lecteur-youtube.css` (accent, tailles, verre
  dépoli, rayon, animation) ; infobulles au survol, gros bouton de lecture au centre en pause (souris), aperçu du point
  visé sur la barre de position, menus animés, interrupteurs.
  Volume : bouton muet en carré arrondi d'accent tant que le curseur est ouvert, curseur à la partie réglée en accent et
  pastille blanche, de même largeur à toutes les tailles (ouvert au survol sur grand écran, toujours visible au doigt, en
  bulle sur un lecteur étroit) ; les barres de position et de volume ont le même rail. Le menu des paramètres ne défile jamais : ses
  lignes se resserrent, puis passent sur deux colonnes si le lecteur est petit (téléphone en paysage, par exemple).
- **Zone fixe (mobile, portrait)** : le lecteur, ses informations (titre, dossier, taille) et l'en-tête de la liste
  (« Dans ce dossier ») restent collés en haut de l'écran ; seules les lignes de la liste défilent dessous. Un
  glissement du doigt commencé dans cette zone ne fait défiler ni la liste ni la page (hors gestes du lecteur : volume,
  position). La barre de défilement de la page est masquée dans ce mode, pour ne pas se dessiner par-dessus le lecteur.
- **Structure** : **une seule commande par fonction**. *Haut* : retour (ou sortie du plein écran), titre tronqué, résolution et cadenas. *Bas* : temps écoulé, position, durée, puis une rangée avec le groupe de lecture (précédente, -10 s, lecture/pause, +10 s, suivante), le volume, les réglages (sous-titres, paramètres, mode cinéma, image dans l'image) et le plein écran. Précédente et suivante se masquent avec les autres commandes et sont grisées s'il n'y a qu'une vidéo.
- **Lecteur étroit** (620 px ou moins, téléphone en portrait ou petite fenêtre) : les mêmes boutons sont replacés par le CSS. Le groupe de lecture passe au centre de l'image, les réglages à côté du cadenas, et le bas garde une ligne (volume, position, plein écran) ; le curseur de volume s'ouvre au-dessus du bouton muet. Le lecteur ne descend pas sous 180 px de haut.
- **Lecteur compact** (largeur < 460 px à la souris, < 560 px au doigt, décidée par le script d'après la largeur réelle du lecteur) : cinéma et image dans l'image passent dans le menu des paramètres (« Affichage »), jamais affichés aux deux endroits.
- **Menu des paramètres** (un seul bouton) : lecture automatique, aléatoire, répétition, qualité, vitesse de 0,25× à 2×, minuterie, orientation (plein écran), sous-titres, téléchargement. « Qualité » n'apparaît que si le dossier contient de vrais fichiers de résolutions différentes de la même vidéo (`/variants`) ; aucune résolution n'est jamais inventée, et jamais pour un fichier local.
- **Barre de position** : plage chargée, bulle de temps au survol, glissement à la souris ou au doigt, redessinée à
  chaque image pendant la lecture. Les commandes se masquent après 3 s d'inactivité **pendant la lecture**, réapparaissent au mouvement ou au toucher, et restent affichées en pause, vidéo terminée ou pendant un glissement. Pas de miniatures d'aperçu : le serveur ne génère qu'une image par vidéo.
- **Tactile** : tape = afficher ou masquer les commandes, double tape à gauche ou à droite = -10 s ou +10 s (les sauts
  s'additionnent), double tape au centre = lecture ou pause ; (le gros bouton du centre n'apparaît qu'en pause, sur un lecteur large).
  Aucun glissement du doigt (volume, position) : le volume se règle avec le curseur du lecteur, la position avec la
  barre de position.
- **Verrouillage** : le bouton cadenas (en haut à droite, touche `V`) désactive boutons, gestes et clavier ; il devient
  alors un bouton de déverrouillage, affiché 3 s après chaque tape sur l'écran. La lecture continue et le verrouillage
  suit la lecture automatique vers la vidéo suivante.
- **Responsive** : la taille des commandes suit la largeur du lecteur (requêtes de conteneur), donc aussi en plein
  écran ; le plein écran est celui du conteneur (la vidéo et ses commandes). La couleur de la barre de position est la
  variable `--vp-accent`.

Raccourcis clavier :

| Touche | Action |
|---|---|
| `K` ou `Espace` | Lecture / pause |
| `J` / `L` | -10 s / +10 s |
| `←` / `→` | -5 s / +5 s |
| `↑` / `↓` | Volume |
| `0` à `9` | Aller à 0 % … 90 % de la vidéo |
| `N` / `P` | Vidéo suivante / précédente |
| `S` | Lecture aléatoire |
| `R` | Répétition |
| `<` / `>` | Vitesse moins / plus rapide |
| `M` | Muet |
| `C` | Sous-titres |
| `T` | Mode cinéma |
| `I` | Image dans l'image |
| `F` | Plein écran |
| `V` | Verrouiller / déverrouiller |

### Lecteur audio (`/listen`)

Formats : `.mp3`, `.wav`, `.ogg`, `.m4a`, `.flac`, `.opus`, `.aac`.

- Liste de lecture du dossier avec filtre (touche `/`), pochettes et tags (titre, artiste, album) lus par `ffmpeg`.
- Lecture aléatoire, répétition (désactivée, toutes les pistes, une piste), vitesse de lecture, volume, muet.
- Reprise de la dernière position de chaque piste, par appareil.
- Touches multimédia du téléphone ou du clavier et écran de verrouillage (Media Session).

| Touche | Action |
|---|---|
| `K` ou `Espace` | Lecture / pause |
| `N` / `P` | Piste suivante / précédente |
| `J` / `L` | -10 s / +10 s |
| `←` / `→` | -5 s / +5 s |
| `↑` / `↓` | Volume |
| `0` à `9` | Aller à 0 % … 90 % de la piste |
| `S` / `R` | Lecture aléatoire / répétition |
| `<` ou `,` / `>` ou `.` | Vitesse moins / plus rapide |
| `M` | Muet |
| `/` | Filtrer la liste |

### PDF

Les PDF s'ouvrent dans pdf.js (`legacy/`). Si pdf.js est introuvable, le lecteur du navigateur prend le relais. Le
chemin de pdf.js se règle avec `-j` ou `BIBLIO_PDFJS`.

### Gestion des fichiers

Toutes ces actions exigent d'avoir déverrouillé l'accès avec le cadenas, et sont absentes en mode lecture seule.

- **Nouveau fichier** et **nouveau dossier**.
- **Renommer** et **supprimer** (fichiers et dossiers), avec confirmation.
- **Envoyer** des fichiers ou des dossiers entiers, avec option d'écrasement, de trois façons : **Fichiers ou vidéos**,
  **Un dossier entier** (envoi immédiat) et **Glisser-déposer**. La zone de dépôt accepte un ou plusieurs fichiers, ou des
  dossiers avec leurs sous-dossiers (un clic ou la touche Entrée ouvre aussi le sélecteur de fichiers, ce qui sert sur
  mobile, où le glisser-déposer n'existe pas). Les fichiers déposés forment une **sélection** affichée dans la feuille :
  chacun y est contrôlé avant tout transfert (mêmes vérifications que l'envoi : nom, type, taille, doublons, droits,
  espace disque, envois en cours — voir « Envoi de fichiers : vérifications »), avec la raison précise de chaque refus, et
  peut être retiré avec sa croix. Cocher ou décocher « Remplacer les fichiers existants » relance le contrôle. « Envoyer »
  n'envoie que les fichiers prêts. L'envoi est confié à un `SharedWorker` : il se poursuit en arrière-plan quand on
  change de dossier ou de page, et toutes les pages ouvertes affichent le panneau de progression (avancement et erreur
  de chaque fichier). Sans `SharedWorker`, l'envoi tourne dans la page qui l'a lancé.
- **Télécharger** un fichier ou un dossier (ZIP).

### Tableau de bord (`/dashboard`)

Activé si `BIBLIO_DASHBOARD_PASSWORD` ou `BIBLIO_PASSWORD` est défini. Bannière, tuiles de mémoire, cartes de disques et
d'appareils, graphiques en grille : l'affichage s'adapte du grand écran au téléphone, en thème clair comme en thème sombre.

- **Mémoire** : utilisée, libre, totale, avec jauge circulaire et barre d'utilisation. La lecture fonctionne sous Linux
  (`/proc/meminfo`), Windows (`GlobalMemoryStatusEx`), macOS (`vm_stat`) et BSD (`sysctl`) ; « libre » désigne la mémoire
  disponible, cache récupérable inclus.
- **Stockage** : un bloc par chemin de `BIBLIO_DISKS`, avec l'**espace libre** en premier, puis l'utilisation du
  volume. Sans double comptage : deux chemins sur le même volume sont signalés et l'espace libre total ne les compte
  qu'une fois ; le dossier courant, déjà rattaché à l'un de ces chemins, n'est pas ajouté comme un volume de plus : sa
  taille (calculée en arrière-plan, mise à jour toutes les 5 minutes) apparaît comme une part du disque qui le contient.
  S'il est seul sur son volume, il a son propre bloc.
- **Appareils connectés** : adresse IP, navigateur, dernier passage, nombre de requêtes.
- **Historique d'activité** par appareil : navigation, lecture de texte, édition, vidéo, audio, PDF, web, images,
  téléchargements, avec courbes sur plusieurs durées.
- **Blocage** et déblocage d'un appareil par adresse IP.

### Corbeille (`/trash`)

Réglage `BIBLIO_TRASH` du `.env` (activée par défaut ; `BIBLIO_TRASH=0` la désactive). Quand elle est active, « Supprimer » déplace le fichier,
le dossier (avec son contenu) ou le raccourci dans la corbeille au lieu de l'effacer.

- **Un dossier caché par dossier d'entrée** : `<dossier d'entrée>/.corbeille/`, sur le même volume, donc le déplacement est instantané même
  pour un gros dossier. Chaque élément y devient `<id>` (l'élément) et `<id>.json` (nom, chemin et date d'origine).
- **Page `/trash`** (entrée « Corbeille » de la barre latérale, avec le nombre d'éléments) : **Restaurer** remet l'élément à son
  emplacement d'origine (dossiers parents recréés ; si le nom est pris, il devient « nom (restauré).ext »), **Supprimer** l'efface pour de bon,
  **Vider la corbeille** efface tout. Les actions demandent le cadenas ; la suppression définitive se confirme par un second clic.
- **Une seule source de vérité** : le compteur de la barre latérale, la liste, la restauration, la suppression et le vidage s'appuient sur le même
  scan (`trash.scan`), qui réconcilie fiches et éléments : une fiche illisible est reconstruite (l'élément apparaît sous « récupéré <id> » et
  se restaure à la racine), un élément sans fiche est recensé, une fiche sans élément est nettoyée. Rien n'est jamais masqué ni perdu, et les
  fiches sont écrites avant le déplacement, de façon atomique. Un élément récupéré démarre son délai de conservation à la date de sa découverte.
- **Sélection multiple** : cases à cocher, « Restaurer la sélection » et « Supprimer la sélection » (plusieurs `id` sur `/trash/restore` et
  `/trash/purge`) ; un élément en échec ne bloque pas les autres et est signalé.
- **Invisible ailleurs** : `.corbeille` n'apparaît ni dans la liste (même avec « Fichiers cachés »), ni dans les archives ZIP, et aucune route
  de lecture, d'édition ou de suppression ne peut l'atteindre.
- `BIBLIO_TRASH_DAYS=30` vide automatiquement les éléments de plus de 30 jours (au passage sur la page ou à chaque suppression).
- Avec `BIBLIO_TRASH=0`, les suppressions redeviennent définitives ; les éléments déjà dans la corbeille restent restaurables
  (l'entrée « Corbeille » reste visible tant qu'il en reste).
- Les positions de lecture mémorisées d'un élément supprimé sont oubliées ; elles ne reviennent pas à la restauration.

## Architecture

> **Pour comprendre le code** : [docs/architecture.md](docs/architecture.md) explique comment une page est fabriquée, dans quel ordre les scripts s'exécutent et comment
> les fichiers du frontend s'appellent entre eux ; [docs/carte-frontend.md](docs/carte-frontend.md) en donne le détail fichier par fichier (générée par `python3 tools/carte_frontend.py`).

```
server.py                 point d'entrée (ne contient que l'appel à app.cli.main)
editor.bundle.js          éditeur de texte (bundle JavaScript tiers, servi sur /static/editor.js)
legacy/                   pdf.js (visionneuse PDF)
vendor/                   Mermaid et highlight.js (aperçu Markdown), servis sur /static/vendor/ ; voir vendor/README.md
app/                      code Python
frontend/                 tout le front-end : CSS, JS et HTML
tests/                    tests (unittest)
docs/                     architecture.md (comprendre le code), carte-frontend.md (générée), performances-wlan.md (causes, mesures), screenshots/ (captures du README)
tools/                    carte_frontend.py : génère docs/carte-frontend.md ; bench_wlan.py, bench_browser.py : mesures de performance sur WLAN émulé
ffmpeg/bin/               (facultatif) ffmpeg et ffprobe « portables », détectés automatiquement
.env.example              modèle de configuration
```

```mermaid
flowchart LR
    A["config.py<br/>réglages et sécurité"] --> B["services<br/>media · devices · playback · sysinfo"]
    B --> C["views/<br/>briques HTML"]
    C --> D["routes/<br/>une famille par fichier"]
    D --> E["handler.py<br/>FileHandler"]
    E --> F["cli.py<br/>démarrage"]
    G["frontend/<br/>HTML · CSS · JS"] -. lu au démarrage .-> C
```

### Routes

| Route | Rôle |
|---|---|
| `/` | Page d'accueil (l'ancienne adresse `/?folder=…` est redirigée vers `/browse`) |
| `/browse` | Navigation (`?folder=…`) |
| `/open` | Choix du dossier d'entrée (`?root=<id>&to=<chemin local>`), puis redirection |
| `/view`, `/edit` | Lecture et édition de texte |
| `/preview` | Aperçu Markdown ou page web |
| `/watch`, `/listen` | Lecteurs vidéo et audio |
| `/image` | Visionneuse d'images (`?f=…`) |
| `/pdf`, `/docs/…` | PDF |
| `/raw`, `/zip` | Contenu brut, téléchargement, archive d'un dossier |
| `/s/<jeton>/…` | Pages web servies en bac à sable |
| `/thumb`, `/meta`, `/cover`, `/sub` | Miniatures, métadonnées, pochettes, sous-titres |
| `/progress` | Position de lecture (GET et POST) |
| `/save`, `/delete`, `/rename`, `/mkdir` | Écriture (POST) |
| `/upload-auth`, `/upload-check`, `/upload` | Jeton d'envoi, contrôle préalable d'un lot, envoi en flux (POST) |
| `/unlock`, `/lock`, `/lock-state` | Cadenas |
| `/dashboard`, `/dashboard/data`, `/dashboard/history`, `/dashboard/block`, `/dashboard/unblock` | Tableau de bord |

### `app/` — Python

| Module | Rôle |
|---|---|
| `cli.py` | options de la ligne de commande, configuration, démarrage |
| `config.py` | réglages (dossiers d'entrée : `Mount` et `Library`, jeton, mots de passe, limites, chemins), sécurité (`PasswordGuard`, `TicketStore`, `SessionStore`, `PathGuard`) |
| `handler.py` | `FileHandler` : assemble les routes, répartit GET / POST |
| `routes/` | une famille de routes par fichier : `home`, `browse`, `gallery`, `viewer`, `player`, `progress`, `serve`, `edit`, `upload`, `auth`, `dashboard` (+ `base` : envoi des réponses, cookies) |
| `views/` | briques HTML : `layout` (page, barre du haut, messages), `cards` (cartes de fichiers), `home`, `dashboard` |
| `devices.py` | appareils connectés, blocage par IP, historique d'activité |
| `playback.py` | dernière position de lecture de chaque appareil |
| `media.py`, `sysinfo.py` | miniatures, durées, tags, sous-titres (ffmpeg) ; mémoire (Linux, Windows, macOS, BSD) et disques |
| `uploads.py` | prévalidation des envois (nom, type, taille, doublons, droits, espace, concurrence), temporaires |
| `filesystem.py`, `filetypes.py`, `utils.py`, `envfile.py`, `icons.py` | accès disque, types de fichiers, utilitaires, `.env`, icônes SVG |
| `templating.py`, `assets.py` | moteur de gabarits ; chargement des CSS/JS/HTML de `frontend/` |

Les dépendances vont toujours dans le même sens (`config` → services → `views` → `routes` → `handler` → `cli`) :
aucun import circulaire.

### Performances sur réseau sans fil

Le serveur parle HTTP/1.1 (connexions persistantes, `TCP_NODELAY`, file d'attente de 256 connexions), compresse les pages HTML en gzip, valide le cache
des fichiers par `ETag` (304, `If-Range`) et sert les plages d'octets par blocs de 256 Ko sans jamais charger un fichier en mémoire. Toute réponse porte un
`Content-Length` (ou annonce `Connection: close`) : en ajouter une qui n'en a pas désynchroniserait la connexion suivante. Le détail des causes corrigées,
les mesures avant / après et les limites connues sont dans [docs/performances-wlan.md](docs/performances-wlan.md) ; `tools/bench_wlan.py` et
`tools/bench_browser.py` les reproduisent.

**Règle importante** : les réglages renseignés au démarrage (`TOKEN`, `PASSWORD`, `READONLY`…) se lisent avec
`config.TOKEN`, jamais avec `from app.config import TOKEN` (la valeur serait figée au chargement du module). Le dossier
servi se lit avec `config.library.root` (et `config.library.root_id`) : il dépend du navigateur, chaque requête active
son dossier d'entrée au début de son traitement (`BaseHandler.parse_request`). Ne pas utiliser `config.ROOT`, qui n'est
que la valeur par défaut.

### `frontend/` — HTML, CSS, JavaScript

```
frontend/
  templates/   gabarits HTML (layout/, components/, browse/, viewer/, player/, dashboard/, pages/, partials/)
  css/         main/ (thèmes : base, barre du haut, menu…), markdown.css, dashboard.css, listen.css
  js/          un script par page ; les gros sont découpés par fonctionnalité (browse/, markdown/, dashboard/, listen/, watch/, transfers/)
```

Les fichiers sont lus au démarrage (`app/assets.py`) puis insérés dans les pages : le navigateur ne fait aucune requête
supplémentaire. **Après une modification du front-end, relancer le serveur.**

- **Dossier de scripts ou de styles** (`js/browse/`, `css/main/`…) : les fichiers `NN-nom` sont concaténés dans l'ordre
  alphabétique. Pour les scripts, ils forment *un seul bloc* : le serveur les enveloppe dans une fonction anonyme
  (`asset(..., wrap=True)`), `00-init.js` contient les variables partagées. Chaque fichier reste un JavaScript valide
  pris isolément ; le `jsconfig.json` du dossier indique à l'éditeur (tsserver) que ces fichiers forment un seul
  script.
- **Gabarits** (`templates/*.html`), syntaxe volontairement minimale :
  - `{{ nom }}` : valeur insérée **telle quelle** (échapper avec `html.escape` côté Python tout ce qui vient d'un nom de
    fichier, d'un paramètre, etc.) ;
  - `{{ icon nom taille }}` : icône SVG ;
  - `{# commentaire #}` : retiré au rendu.

  Les sauts de ligne et l'indentation sont supprimés au rendu : on écrit un gabarit lisible sans changer le HTML. Pour
  garder une espace entre deux éléments, la mettre sur la même ligne.

### Préférences mémorisées dans le navigateur

Stockées dans le `localStorage` : tri de la liste (`fl:sort`), taille du texte (`fl:fs`), retour à la ligne (`fl:wrap`),
numéros de ligne (`fl:num`), mode Vim (`fl:vim`), barre de touches (`fl:keys`), affichage des fichiers cachés
(`fl:hidden`), mode d'affichage de la liste (`fl:view`), thème clair ou sombre (`theme`).

## Développement

### Lancer les tests

```bash
python3 -m unittest discover -s tests
```

Les tests vérifient notamment que chaque appel `render(…)` fournit exactement les variables du gabarit, qu'aucun
gabarit n'est orphelin, que le comportement mobile du lecteur vidéo (zone fixe, barre de défilement) est bien cantonné
à son mode, et que les scripts assemblés sont du JavaScript valide (si `node` est installé).

### Ajouter ou modifier une page

1. Écrire le gabarit dans `frontend/templates/…` ; le CSS et le JS associés dans `frontend/css` et `frontend/js`.
2. Déclarer les constantes dans `app/assets.py` (`MA_PAGE_JS = asset("js/ma_page.js")`).
3. Dans une route (`app/routes/…`) : `render("ma/page", valeur=…)`, entourée de `doc_open(…)` et `doc_close(…)`.
4. Ajouter la route dans `FileHandler.do_GET` (`app/handler.py`).

### Contribuer

1. Créer une branche, modifier le code, **relancer le serveur** (le front-end est lu au démarrage).
2. Ajouter ou adapter les tests dans `tests/`, puis lancer toute la suite.
3. Ouvrir une *pull request* qui décrit le changement. Toute nouvelle option du `.env` doit être documentée ici et dans
   `.env.example` (un test le vérifie).

### Conventions

- Code, commentaires et interface en français ; bibliothèque standard uniquement côté Python.
- Tout ce qui vient d'un nom de fichier ou d'un paramètre est échappé avant d'être inséré dans une page.
- Toute écriture passe par `config.paths` (chemins sûrs) et exige l'accès déverrouillé.
- Le comportement mobile du lecteur vidéo ne doit pas modifier le mode PC.
- Lecteur vidéo : une commande par fonction (`tests/test_lecteur_sans_doublon.py`) ; tout écouteur du document ou de la fenêtre porte `{signal: alive.signal}` (`VideoPlayer.destroy()` les retire).

## Dépannage

| Symptôme | Cause probable et solution |
|---|---|
| Page « verrouillé » | Ouvrir le lien complet avec `?token=…` affiché au démarrage |
| Impossible de joindre le serveur depuis un autre appareil | Même réseau requis ; vérifier le pare-feu et le port (`-p`) |
| Suppression, renommage ou envoi refusés | `BIBLIO_PASSWORD` absent du `.env`, mode lecture seule (`-r`), ou accès verrouillé (utiliser le cadenas) |
| Pas de miniatures ni de durées pour les vidéos | Installer `ffmpeg` (Windows : `winget install Gyan.FFmpeg`, puis rouvrir le terminal) ; s'il est installé mais non trouvé, `BIBLIO_FFMPEG=C:\\chemin\\ffmpeg.exe` dans le `.env` |
| `winget install Gyan.FFmpeg` échoue (« Accès refusé ») | Souvent l'antivirus. Télécharger une version *essentials* de ffmpeg, la décompresser dans `biblio\ffmpeg\` (donc `ffmpeg\bin\ffmpeg.exe`) : Biblio la détecte seul. Au besoin, exclure ce dossier de l'antivirus |
| « Mémoire indisponible sur ce système » | Mise à jour récente : Windows, macOS et BSD sont pris en charge. Si le message persiste, noter le système et ouvrir un ticket |
| Les PDF s'ouvrent avec le lecteur du navigateur | pdf.js introuvable : vérifier `legacy/` ou l'option `-j` |
| Lecture et édition de texte indisponibles | `editor.bundle.js` absent à côté de `server.py` |
| Diagrammes Mermaid affichés en code, code Markdown sans couleurs | Dossier `vendor/` absent ou incomplet à côté de `server.py` (voir `vendor/README.md`) |
| « Trop d'essais » | Cinq mots de passe erronés : attendre 60 secondes |
| Une modification du front-end n'apparaît pas | Relancer le serveur (les fichiers sont lus au démarrage) |
| « Aucun dossier configuré » au démarrage | Définir `BIBLIO_DISKS=/chemin=Nom` dans le `.env` ou passer un dossier en argument |
| `BIBLIO_DISKS : … doit s'écrire chemin=Nom` | Chaque chemin doit avoir un nom : `/mnt/ext0=Disque externe` |
| Tableau de bord désactivé | Définir `BIBLIO_DASHBOARD_PASSWORD` ou `BIBLIO_PASSWORD` |
| Avertissement sur les droits du `.env` | `chmod 600 .env` (Linux, macOS, Termux ; jamais affiché sous Windows) |

Pour des questions plus larges :

<details>
<summary><b>Puis-je rendre Biblio accessible depuis Internet ?</b></summary>

Pas directement : le serveur parle en HTTP non chiffré. Passez par un VPN (WireGuard, Tailscale…) ou un proxy inverse HTTPS.
</details>

<details>
<summary><b>Mes fichiers sont-ils copiés ou indexés quelque part ?</b></summary>

Non. Biblio sert les fichiers directement depuis le disque, sans base de données. Seuls des petits fichiers de fonctionnement
(historique, positions de lecture, caches de miniatures) sont écrits dans `~/.config/biblio/` et `~/.cache/biblio/`
(sous Windows : `C:\Users\<nom>\.config\biblio\`). Le lecteur local de la page d'accueil ne téléverse rien : le navigateur lit le fichier
sur place.
</details>

<details>
<summary><b>Comment changer le jeton d'accès ?</b></summary>

Supprimez la ligne `BIBLIO_TOKEN=…` du `.env` et relancez : un nouveau jeton est généré et affiché au démarrage. Les anciens liens
cessent de fonctionner.
</details>

<details>
<summary><b>Plusieurs appareils peuvent-ils l'utiliser en même temps ?</b></summary>

Oui, le serveur traite les requêtes en parallèle ; le tableau de bord montre les appareils connectés et leur activité.
</details>

<details>
<summary><b>Faut-il Node.js ou une étape de compilation ?</b></summary>

Non. Node n'est utile qu'aux tests, pour vérifier que les scripts assemblés sont du JavaScript valide.
</details>

## Licence et composants tiers

Biblio est distribué sous [licence MIT](LICENSE) : vous pouvez l'utiliser, le copier, le modifier et le redistribuer,
à condition de conserver la mention de copyright et le texte de la licence.

Les composants tiers fournis avec le projet restent soumis à leur propre licence :

| Composant | Usage | Licence |
|---|---|---|
| [pdf.js](https://mozilla.github.io/pdf.js/) 4.10 (`legacy/`) | Visionneuse PDF | Apache 2.0 (`legacy/LICENSE`) |
| [CodeMirror](https://codemirror.net/) et son mode Vim (`editor.bundle.js`) | Éditeur de texte | licences d'origine de ces projets |
| [Mermaid](https://mermaid.js.org/) 12.4 (`vendor/mermaid.min.js`) | Diagrammes de l'aperçu Markdown | MIT (`vendor/LICENSE-mermaid.txt`) |
| [highlight.js](https://highlightjs.org/) 11.12 (`vendor/highlight.min.js`) | Coloration du code de l'aperçu Markdown | BSD 3-Clause (`vendor/LICENSE-highlightjs.txt`) |
