# Performances sur réseau sans fil (WLAN)

Ce document explique pourquoi la bibliothèque ralentissait quand plusieurs appareils la consultaient par WLAN, ce qui a été corrigé, ce qui a été
mesuré, et ce qui a été examiné sans être retenu. Toutes les mesures se refont avec les outils de `tools/` (voir la fin).

## Résumé

Le streaming lui-même (plages `Range`, lecture par blocs de 256 Ko, pas de chargement du fichier en mémoire) était **déjà correct**. Les ralentissements
venaient de ce qui l'entoure : le protocole (une connexion TCP neuve par requête, file d'attente de connexions de 5), le poids des pages (350 à 900 Ko
envoyés non compressés à chaque navigation, soit du débit pris au flux vidéo) et deux traitements serveur coûteux exécutés à chaque ouverture de page.

## Causes trouvées et corrections

| # | Cause (mesurée) | Correction | Fichier |
|---|---|---|---|
| 1 | `listen(5)` : au-delà de 6 connexions simultanées (page de vignettes, plusieurs appareils) le noyau jette des SYN ; le client réessaie 1 s plus tard (puis 3 s). | `request_queue_size = 256` | `app/cli.py` |
| 2 | HTTP/1.0 : chaque requête (vignette, `/meta`, `/progress`, sous-titre, saut dans la timeline) payait une poignée de main TCP et repartait en démarrage lent : un aller-retour de plus à chaque fois. | HTTP/1.1, connexions persistantes (60 s d'inactivité). Toute réponse porte un `Content-Length` ; un POST avec corps ferme la connexion et l'annonce (`Connection: close`). | `app/routes/base.py`, `app/handler.py` |
| 3 | Nagle + ACK différé : en-têtes et petit corps partaient en deux écritures, la seconde attendait l'ACK du client (40 à 200 ms). | `TCP_NODELAY` et tampon d'écriture de 64 Ko (en-têtes et petit corps dans le même paquet). | `app/routes/base.py` |
| 4 | Pages HTML de 350 à 900 Ko (CSS et JS inlinés) envoyées brutes, sans cache, à chaque navigation : sur un WLAN partagé c'est du débit retiré aux lectures en cours. | gzip (niveau 3) quand le navigateur l'accepte : −85 à −89 %. Les scripts d'envoi passent en `ETag` + 304 + gzip. | `app/routes/base.py`, `app/routes/serve.py` |
| 5 | `similar_videos` redécoupait le titre de **toutes** les vidéos indexées à chaque ouverture de `/watch` : 300 ms de CPU, GIL tenu, pour 10 000 vidéos. Les autres lectures n'avançaient plus pendant ce temps. | Index inversé (mot → vidéos) construit une fois par version de l'index des fichiers ; même classement, y compris à égalité (test d'équivalence avec l'ancien algorithme). | `app/views/player.py` |
| 6 | `rel_of` (`Path.relative_to`) appelé ~4 fois par vidéo du dossier à chaque `/watch` : ~28 ms sur 42 pour 300 vidéos. | Découpage de chaîne, repli sur l'ancienne méthode pour tous les cas limites. | `app/filesystem.py` |
| 7 | Un verrou pris pour chaque bloc de 256 Ko envoyé (comptage de l'activité). | Comptage groupé par mégaoctet. | `app/routes/base.py` |
| 8 | Aucune validation de cache sur `/raw` : une image ou un PDF déjà vu était retéléchargé en entier. | `ETag`, `Last-Modified`, `If-None-Match` / `If-Modified-Since` (304), `If-Range` ; `Cache-Control: private, no-cache` (toujours revalidé : un fichier modifié n'est jamais servi périmé). | `app/routes/base.py` |
| 9 | Un fil restait bloqué indéfiniment sur une lecture en pause ou un client disparu ; en keep-alive une coupure au milieu d'une réponse laissait une connexion inutilisable. | Délai de 60 s (inactivité) / 300 s (lecture qui n'avale plus rien) ; coupure du client (y compris `ConnectionAbortedError` sous Windows) = fermeture propre ; fichier raccourci pendant l'envoi = connexion fermée. | `app/routes/base.py`, `app/handler.py` |

Les en-têtes d'une lecture sont envoyés (`flush`) avant la première lecture disque : un disque en veille ou une carte SD lente ne retarde plus la réponse.

## Mesures

Banc : émulateur WLAN en espace utilisateur (RTT 20 ms, 40 Mbit/s partagés entre tous les appareils), serveur sur 1 cœur CPU, mêmes fichiers avant et
après. Chromium réel pour les mesures de lecture (RTT 40 ms, 20 Mbit/s).

| Mesure | Avant | Après |
|---|---|---|
| Rafale de 48 connexions pendant 4 lectures (5 passes) | blocage de 1 à 1,9 s dans 3 passes sur 5 (jusqu'à 28 connexions sur 48 au-delà de 0,9 s) | 0 passe sur 5, médiane ≈ 105 ms |
| Navigation d'un appareil pendant 3 lectures : ouverture d'une page (médiane) | 749 ms | 141 ms |
| `/meta` pendant les lectures (médiane) | 61 ms | 32 ms |
| Débit disponible pour les 3 flux (40 Mbit/s partagés) | 37,7 Mbit/s | 39,8 Mbit/s |
| Petite requête pendant la création de 110 vignettes (médiane) | 58 ms | 33 ms |
| Poids d'une page de lecture ou de navigation | 348 à 899 Ko | 89 à 121 Ko |
| `/watch` d'un dossier de 300 vidéos, CPU de `page_watch` | 42 ms | 13,6 ms |
| `/watch`, durée de la requête HTTP (médiane) | 48,5 ms | 36,3 ms |
| `similar_videos`, 10 000 vidéos indexées | 302 ms | 0,3 ms (35 ms une fois pour l'index, 3,4 Mo) |
| Même charge (300 requêtes × 3 clients) | 32 s | 18 s |
| Chromium, 3 appareils : première image | 3,4 à 3,8 s | 2,9 à 3,1 s |

Ressources : mémoire stable sur 4 rondes de requêtes (≈ 28 Mo avant, ≈ 30 Mo après), fils et descripteurs revenus à leur niveau de départ, connexions
inactives libérées après 60 s.

## Examiné et non retenu

- **`socket.sendfile` (copie zéro)** : aucun gain mesurable (0,15 à 0,18 s de CPU pour 300 Mo dans les deux cas), risque de portabilité (Windows, systèmes
  de fichiers FUSE sous Termux). La boucle `read` / `write` reste.
- **Tampon réutilisé (`readinto`)** : écart dans le bruit de mesure.
- **Priorité des sous-processus ffmpeg / ffprobe** : la création de 110 vignettes en parallèle de 3 lectures ne dégrade pas leur débit sur la machine de
  test. Sans preuve, rien n'est ajouté.
- **Verrou de l'historique** : `save()` le tient 4,7 ms (48 ms au total) toutes les 2 minutes au plus, même avec 24 000 actions : sans effet.
- **Sauts dans la timeline** : un navigateur ferme sa lecture en cours à chaque saut ; ce coût de connexion est donc inhérent. La réutilisation d'une
  autre connexion inactive du navigateur (rendue possible par le keep-alive) en retire la poignée de main.

## Limites connues

- **Aperçu au survol** (`frontend/js/hover-preview.js`) : un survol de 5 s télécharge ≈ 17 Mo d'une vidéo de 35 Mo, que `preload` soit `auto` ou
  `metadata`, car le navigateur lit en avance dès que la lecture automatique démarre. C'est inhérent à un aperçu par `<video>` ; le borner demanderait un
  contrat serveur supplémentaire (non fait). Sur un WLAN chargé, éviter de survoler les vignettes pendant une lecture.
- Les pages embarquent toujours leur CSS et leur JS (compressés, mais renvoyés à chaque page). Les sortir en fichiers statiques mis en cache serait un
  chantier d'architecture à part.
- Les mesures viennent d'un WLAN **émulé** sur une seule machine (proxy en espace utilisateur) : fiables pour comparer avant et après, pas pour prédire
  un débit absolu. Refaire les mesures sur le vrai réseau avec les mêmes outils.

## Reproduire

```
python3 tools/bench_wlan.py DOSSIER --rtt 20 --mbit 40       # latence, rafales, navigation pendant la lecture, vignettes, coût de /watch
python3 tools/bench_browser.py DOSSIER --rtt 40 --mbit 20    # Chromium réel (pip install playwright)
python3 tools/bench_wlan.py DOSSIER --code ANCIEN_DEPOT      # mesurer une autre version avec le même banc
```

`DOSSIER` contient `big.mp4` (une vraie vidéo), `fake1.mp4` à `fake4.mp4` (gros fichiers à en-tête MP4) et `many/` (des clips). Les scénarios sont décrits
dans l'en-tête de `tools/bench_wlan.py`. Tests de non-régression : `tests/test_transport.py`, `tests/test_vidéos_similaires.py`.
