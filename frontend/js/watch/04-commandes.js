
/** Le lecteur : enchaînement des vidéos, aléatoire et répétition, clavier et touches multimédia (les boutons sont dans PlayerUI). */
class VideoPlayer {
  static FIXED_MOBILE = matchMedia('(max-width:999px) and (min-height:501px)');      // mobile à lecteur fixe : même condition que le CSS du « dock » (07-page-de-lecture-video.css)

  #order = new PlayOrder();
  #settings = new PlaybackSettings();
  #resume = new ResumeTracker();
  #ui;
  #guard;
  #sleep;                                                // minuterie d'arrêt (sleep-timer.js)
  #variants = [];                                        // autres résolutions de la vidéo ouverte (fichiers du même dossier, voir /variants) ; vide : aucun choix
  #switching = false;                                    // une vidéo est en train d'être chargée sur place : les clics suivants sont ignorés
  #autoNext = prefs.get('autonext', '1') !== '0';        // lecture automatique : enchaîner la vidéo suivante à la fin
  #shuffle = prefs.get('shuffle', '0') === '1';
  #pendingUrl = null;                                    // vidéo à ouvrir dès que le réseau revient
  #repeat = ['off', 'all', 'one'].includes(prefs.get('repeat', 'off')) ? prefs.get('repeat', 'off') : 'off';   // off | all | one
  #local = local ? new LocalFiles(this) : null;            // lecteur de l'accueil : liste des fichiers de l'appareil
  #dockObserver = null;
  #checking = false;                                     // contrôle de disponibilité de la liste en cours
  #hiddenAt = 0;                                         // page masquée depuis (ms) : au retour, la liste est revérifiée

  constructor() {
    this.#guard = new PlaybackGuard();                     // s'abonne seul aux événements de la vidéo (reprise après coupure)
    video.addEventListener('ended', () => this.#onEnded());
    this.#sleep = new SleepTimer(video, {
      endLabel: 'Fin de la vidéo',
      onChange: () => this.#ui?.refreshMenu(),
      onStop: (why) => say(why === 'end' ? 'Minuterie : lecture arrêtée à la fin de la vidéo.' : 'Minuterie : lecture arrêtée.'),
    });
    this.#loadVariants();
    this.#ui = new PlayerUI(this.#settings, this);
    this.#guard.onFatal = (text) => this.#ui.showError(text);
    this.#guard.isGone = () => this.#currentGone();
    this.#watchAvailability();

    document.addEventListener('keydown', (e) => this.#onKey(e), {signal: alive.signal});
    this.#setupMediaSession();

    this.#bindDock();
    const list = this.#listMode();
    if (list === 'aside') document.querySelector('.row.cur')?.scrollIntoView({block: 'nearest'});
    else if (list === 'fixed') requestAnimationFrame(() => this.#revealCurrent(false));      // la liste défile sous le lecteur fixe : la vidéo en cours doit y être visible
    this.#bindPlaylistBar();
    this.#order.restore(this.#shuffle);
    this.#renderModes();
  }

  /** Mobile à lecteur fixe : l'en-tête de la liste se colle sous le lecteur et ses informations (CSS : « .next h2 »). La hauteur de cette zone varie (forme de la vidéo,
      titre sur 1 ou 2 lignes, mode cinéma) : elle est publiée en variable CSS « --dock-h » à chaque changement. */
  #bindDock() {
    const dock = $('dock');
    const watch = $('watch');
    if (!dock || !watch || typeof ResizeObserver === 'undefined') return;
    this.#dockObserver = new ResizeObserver(() => {
      const before = watch.style.getPropertyValue('--dock-h');
      const now = `${dock.offsetHeight}px`;
      watch.style.setProperty('--dock-h', now);
      if (before && before !== now && this.#listMode() === 'fixed') requestAnimationFrame(() => this.#revealCurrent(false));     // la zone fixe a changé de taille (forme de la vidéo connue) : la vidéo en cours ne doit pas rester cachée dessous
    });
    this.#dockObserver.observe(dock);
  }

  /** Fin de vie du lecteur (page quittée sans rechargement) : clavier, observateurs et interface sont libérés. */
  destroy() {
    this.#ui.destroy();                                    // interface : écouteurs du document et de la fenêtre (tous les fichiers du lecteur, voir « alive »), observateurs, minuteries
    this.#dockObserver?.disconnect();
    video.pause();
  }

  /* ----- enchaînement ----- */
  /** Le plein écran est-il actif ? (API standard, préfixe WebKit, ou plein écran natif du lecteur d'iOS) */
  #isFullscreen() {
    return Boolean(document.fullscreenElement || document.webkitFullscreenElement || video.webkitDisplayingFullscreen);
  }

  /** Ouvre la vidéo `target`, après avoir vérifié qu'elle existe encore et se lit : une vidéo disparue est retirée de la liste et la suivante (dans le sens
      `direction`, 1 ou -1) est ouverte à la place. `auto` : enchaînement de fin de vidéo (pas de retour au début de la liste sauf répétition). */
  #goto(target, direction = 1, auto = false) {
    if (this.#switching) return;
    if (local) {                                           // aucune page à ouvrir : le fichier est lu sur place
      this.#order.save(target);
      return this.#loadLocal(target);
    }
    this.#switching = true;                                // le contrôle est asynchrone : pas de second départ pendant ce temps
    this.#start(target, direction, auto);
  }

  async #start(target, direction, auto) {
    const ready = await this.#available(target, direction, auto);
    if (ready === null) { this.#switching = false; return; }
    this.#order.save(ready);
    this.#enter(ready);
  }

  #enter(target) {
    if (!this.#isFullscreen()) { this.#switching = false; return this.#leaveTo(target); }
    // Plein écran : ouvrir une autre page le fermerait, et le navigateur interdit de le rouvrir sans geste de l'utilisateur.
    // La vidéo suivante est donc chargée dans le même lecteur, qui reste en plein écran. En cas d'échec : navigation classique.
    this.#loadInPlace(target).catch(() => this.#leaveTo(target)).finally(() => { this.#switching = false; });
  }

  /* ----- disponibilité des vidéos de la liste ----- */
  /** `target` si cette vidéo existe encore et se lit ; sinon elle est retirée de la liste (message) et on passe à la suivante. null : plus rien à ouvrir.
      Sans réponse du serveur (réseau coupé), on laisse faire : le garde-fou de lecture prend le relais. */
  async #available(target, direction, auto) {
    for (let tries = items.length; tries > 0; tries--) {
      const item = items[target];
      if (!item) return null;
      const result = await Availability.files([item.f]);
      const reason = result?.[item.f];
      if (!result || reason === null || reason === undefined) return target;
      say(`« ${Availability.title(item.f)} » ${Availability.text(reason)} : vidéo ignorée.`);
      this.#remove(new Set([item.f]));
      const next = direction > 0 ? this.#order.next : this.#order.previous;
      if (next !== undefined) target = next;
      else if (direction < 0) target = this.#order.last;
      else if (this.#repeat === 'all' || !auto) target = this.#order.wrap(this.#shuffle);
      else { say('Fin de la liste.'); return null; }
      if (items[target]?.f === items[index]?.f && items.length < 2) { say('Aucune autre vidéo disponible dans cette liste.'); return null; }
    }
    return null;
  }

  /** Retire de la liste (page, ordre de lecture, compteur) les vidéos `files`, sauf `keep` (la vidéo de référence : l'ouverte, par défaut). -> nombre retiré */
  #remove(files, keep = items[index]?.f) {
    const removed = [];
    items.forEach((item, i) => { if (files.has(item.f) && item.f !== keep) removed.push(i); });
    if (!removed.length) return 0;
    for (const i of [...removed].reverse()) items.splice(i, 1);
    index = Math.max(0, items.findIndex((item) => item.f === keep));
    this.#order.remove(removed);                           // le mélange en cours est conservé
    const calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
    for (const row of document.querySelectorAll('.list .row')) {
      let path = '';
      try { path = decodeURIComponent(row.dataset.f); } catch { continue; }
      if (!files.has(path) || path === keep) continue;
      if (calm) { row.remove(); continue; }
      row.classList.add('gone');                           // la ligne se replie en douceur (CSS), puis disparaît
      setTimeout(() => row.remove(), 280);
    }
    const count = $('list-pos');
    if (count) count.textContent = `${index + 1} / ${items.length}`;
    this.#order.save();
    this.#syncPlaylistUi();
    return removed.length;
  }

  /** Revérifie toute la liste auprès du serveur (au retour sur la page, du réseau ou de l'historique) et retire ce qui a disparu. */
  async #refreshAvailability() {
    if (local || this.#checking || this.#switching) return;
    this.#checking = true;
    try {
      const found = await Availability.folder();
      if (!found) return;                                  // pas de réponse : rien n'est retiré
      const gone = new Set(items.filter((item) => found[item.f] !== null).map((item) => item.f));
      const count = this.#remove(gone);
      if (count) say(count === 1 ? '1 vidéo indisponible a été retirée de la liste.' : `${count} vidéos indisponibles ont été retirées de la liste.`);
    } finally {
      this.#checking = false;
    }
  }

  #watchAvailability() {
    if (local) return;
    setTimeout(() => this.#refreshAvailability(), 1500);   // la liste reçue du serveur est déjà filtrée : ce contrôle rattrape une page restaurée du cache ou restée longtemps ouverte
    window.addEventListener('pageshow', (e) => { if (e.persisted) this.#refreshAvailability(); }, {signal: alive.signal});
    window.addEventListener('online', () => this.#refreshAvailability(), {signal: alive.signal});
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) this.#hiddenAt = Date.now();
      else if (this.#hiddenAt && Date.now() - this.#hiddenAt > 20000) this.#refreshAvailability();
    }, {signal: alive.signal});
  }

  /** (Garde de lecture, à chaque erreur du flux) La vidéo ouverte existe-t-elle encore et se lit-elle ? Sinon : message, retrait, passage à la suivante. -> true si elle a disparu */
  async #currentGone() {
    if (local) return false;
    const file = items[index]?.f;
    const result = file ? await Availability.files([file]) : null;
    const reason = result?.[file];
    if (!result || reason === null || reason === undefined) return false;      // le fichier est là : coupure réseau ou format, le garde-fou s'en occupe
    this.#onGone(file, reason);
    return true;
  }

  #onGone(file, reason) {
    const text = `« ${Availability.title(file)} » ${Availability.text(reason)}.`;
    video.pause();
    this.#resume.forget();                                 // pas de position mémorisée pour un fichier qui n'existe plus
    if (items.length < 2) {                                // dernière vidéo de la liste : rien à enchaîner
      this.#ui.showError(`Vidéo indisponible : ${text}`);
      return;
    }
    const aim = items[this.#order.next ?? this.#order.previous ?? 0]?.f;      // la suivante dans l'ordre de lecture (retenue par son nom : les numéros changent)
    this.#remove(new Set([file]), aim);
    say(`${text} Passage à la suivante.`);
    this.#goto(index, 1, true);
  }

  /** Lecteur de l'accueil : lit le fichier local `target` dans le même lecteur (mêmes étapes que #loadInPlace, sans page à lire).
      `restore` ({time, playing}) : retour à un mode mis de côté, la lecture reprend là où elle en était, en lecture ou en pause comme avant. */
  #loadLocal(target, restore = null) {
    const item = items[target];
    if (!item) return;
    this.#resume.leave();
    index = target;
    const url = this.#local.open(target);                  // URL locale du fichier, affichage (titre, liste, image d'un son)
    this.#guard.reset();
    this.#resume.reset();
    this.#order.restore(this.#shuffle);
    video.autoplay = restore ? restore.playing : true;    // sans cela, la vidéo repartirait seule même si elle était en pause
    video.src = url;
    this.#ui.reload();
    if (restore) this.#restorePosition(restore); else play();
    this.#updateMediaTitle(item.f);
  }

  /** Cherche les autres résolutions de la vidéo ouverte. Le serveur ne répond que pour des fichiers réels du même dossier (même titre, même durée,
      résolution mesurée) : sans eux la liste reste vide et le lecteur ne propose aucun choix. Jamais pour un fichier local de l'accueil. */
  async #loadVariants() {
    const rel = items[index]?.f;
    this.#variants = [];
    this.#ui?.refreshMenu();
    if (local || !rel) return;
    let found = [];
    try {
      const response = await fetch(`/variants?f=${encodeURIComponent(rel)}`, {credentials: 'same-origin'});
      if (response.ok) found = (await response.json()).variants ?? [];
    } catch { /* réseau coupé ou serveur sans ffprobe : pas de choix de résolution */ }
    if (items[index]?.f !== rel) return;                   // une autre vidéo a été ouverte entre-temps
    this.#variants = found.length > 1 ? found : [];
    this.#ui?.refreshMenu();
  }

  /** Passe à une autre résolution : même élément <video>, même position, même état lecture / pause, mêmes réglages (volume, vitesse, sous-titres).
      Le serveur mémorise la position sous le fichier ouvert : la reprise ne change pas d'une résolution à l'autre. */
  switchQuality(variant) {
    if (local || variant.current || !this.#variants.includes(variant)) return false;
    const state = {time: video.currentTime || 0, playing: !video.paused && !video.ended};
    this.#guard.reset();
    video.autoplay = state.playing;                        // sans cela, la vidéo repartirait seule même si elle était en pause
    video.src = `/raw?f=${variant.q}`;
    this.#ui.reload();
    this.#restorePosition(state);
    for (const other of this.#variants) other.current = other === variant;
    say(`Qualité : ${variant.label}.`);
    return true;
  }

  /** Rejoint la position `time` dès que la durée est connue (ou tout de suite) ; relance la lecture si elle était en cours. */
  #restorePosition({time, playing}) {
    const apply = () => {
      if (time > 0 && Number.isFinite(video.duration)) video.currentTime = Math.min(time, Math.max(0, video.duration - END_GUARD));
      if (playing) play();
    };
    if (video.readyState >= 1) apply(); else video.addEventListener('loadedmetadata', apply, {once: true});
  }

  /* ----- lecteur local (accueil) : appelé par frontend/js/home/ et par la liste d'attente ----- */
  /** Ajoute des fichiers ; le premier est lu s'il n'y avait rien. -> {accepted, rejected} */
  addLocal(files) {
    const wasEmpty = items.length === 0;
    const result = this.#local.add(files);
    if (!result.accepted) return result;
    this.#order.rebuild(this.#shuffle);
    if (wasEmpty) this.#goto(0);
    else { this.#order.save(); this.#local.render(); this.#ui.syncPlaylist(); }
    return result;
  }

  /** Accueil : passe du mode Vidéo au mode Audio, ou l'inverse. Le lecteur reste le même (même balise <video>, jamais recréée) : la file, la position et
      l'état lecture/pause du mode quitté sont mis de côté (la lecture est interrompue, on n'entend jamais les deux) et rétablis au retour.
      Volume, mode muet et vitesse sont ceux du lecteur et ne changent pas d'un mode à l'autre. -> false si rien ne change. */
  setLocalMode(mode) {
    if (!local || !LocalFiles.MODES.includes(mode) || mode === this.#local.mode) return false;
    const state = {time: video.ended ? 0 : video.currentTime || 0, playing: !video.paused && !video.ended};
    this.#resume.leave();
    video.pause();
    const parked = this.#local.swap(mode, state);
    if (!parked) { this.clearLocal(); return true; }       // rien à lire dans ce mode : lecteur vide, zone de dépôt affichée
    this.#order.rebuild(this.#shuffle);
    this.#loadLocal(index, {time: parked.time, playing: parked.playing});
    return true;
  }

  playLocal(target) {
    if (target !== index) this.#goto(target);
  }

  removeLocal(target) {
    const wasCurrent = target === index;
    this.#local.remove(target);
    if (!items.length) return this.clearLocal();
    if (wasCurrent) index = Math.min(target, items.length - 1);
    else if (target < index) index -= 1;
    this.#order.rebuild(this.#shuffle);
    if (wasCurrent) this.#goto(index);
    else { this.#order.save(); this.#local.render(); this.#ui.syncPlaylist(); }
  }

  clearLocal() {
    video.pause();
    this.#local.clear();
    video.removeAttribute('src');
    video.load();
    index = 0;
    this.#guard.reset();
    this.#resume.reset();
    this.#order.rebuild(this.#shuffle);
    this.#ui.reload();
  }

  #leaveTo(target) {
    if (window.Transfers) window.Transfers.open(items[target].u, {replace: true});     // pendant un envoi, nouvel onglet : l'envoi n'est pas interrompu
    else {
      this.#navigate(items[target].u);
    }
  }

  /** Charge une autre vidéo sans changer de page : on lit d'abord sa page (titre, sous-titres, adresse du fichier), puis on remplace
      la source du lecteur. Tant que la page n'est pas reçue et vérifiée, rien n'est modifié (l'échec se rattrape par une navigation). */
  async #loadInPlace(target) {
    const item = items[target];
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    let html;
    try {
      const response = await fetch(item.u, {credentials: 'same-origin', signal: controller.signal});
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      html = await response.text();
    } finally {
      clearTimeout(timeout);
    }
    const page = new DOMParser().parseFromString(html, 'text/html');
    const source = page.getElementById('player')?.getAttribute('src');
    const fresh = JSON.parse(html.match(/window\.WCFG = (\{.*?\}); window\.WICO/s)?.[1] ?? 'null');
    if (!source || fresh?.items?.[fresh.index]?.f !== item.f) throw new Error('page inattendue');   // page de connexion, dossier modifié…

    this.#resume.leave();                                  // position de la vidéo qu'on quitte, avant tout changement
    index = fresh.index;
    cfg.key = fresh.key;
    cfg.download = fresh.download;
    this.#applyPage(page);
    this.#guard.reset();
    this.#resume.reset();
    this.#order.restore(this.#shuffle);                    // l'ordre (dans l'ordre ou mélangé) se poursuit depuis la nouvelle vidéo
    this.#syncPlaylistUi();
    video.src = source;                                    // le plein écran reste sur le même élément : il n'est jamais fermé
    this.#ui.reload();
    play();
    this.#loadVariants();                                  // résolutions de la nouvelle vidéo
    history.replaceState(history.state, '', item.u);       // l'adresse suit la vidéo (partage, rechargement) SANS nouvelle entrée d'historique : « Retour » quitte le lecteur
  }

  /** Reporte sur la page ouverte ce qui change d'une vidéo à l'autre : titre, informations, sous-titres, vidéo en cours dans la liste. */
  #applyPage(page) {
    video.querySelectorAll('track').forEach((track) => track.remove());
    for (const track of page.querySelectorAll('#player track')) video.append(document.importNode(track, true));
    const title = page.querySelector('.vtitle')?.textContent ?? '';
    document.querySelector('.vtitle').textContent = title;
    document.querySelector('.vp-title').textContent = title;
    document.querySelector('.chips').innerHTML = page.querySelector('.chips')?.innerHTML ?? '';
    for (const selector of ['.vactions', '#pane-det', '#pane-act', '#pane-sug', '#wsimwrap']) {      // actions, onglets et vidéos similaires (page de lecture)
      const target = document.querySelector(selector);
      if (target) target.innerHTML = page.querySelector(selector)?.innerHTML ?? '';
    }
    document.querySelector('.next h2').innerHTML = page.querySelector('.next h2')?.innerHTML ?? '';      // « Dans ce dossier » et la position (3 / 12)
    document.title = page.title;
    window.BiblioNav?.opened(items[index].f);              // la liste se replace sur cette vidéo au retour
    const current = page.querySelector('.list .row.cur')?.dataset.f;
    document.querySelectorAll('.list .row').forEach((row) => row.classList.toggle('cur', row.dataset.f === current));
    const list = this.#listMode();
    if (list === 'fixed') this.#revealCurrent(!this.#isFullscreen());
    else if (list === 'aside') document.querySelector('.list .row.cur')?.scrollIntoView({block: 'nearest'});
    this.#updateMediaTitle(title);
    document.dispatchEvent(new Event('biblio:watch-swap'));      // 05-interface-de-page.js : favoris, durées, activité
  }

  /** Où est la liste, et doit-elle suivre la vidéo en cours ?
      - 'fixed'  : mobile à lecteur fixe, la liste est celle de la page : on amène la ligne en cours sous le lecteur (#revealCurrent) ;
      - 'aside'  : PC, liste dans son volet à droite (défilement propre) : la ligne en cours y est ramenée en vue ;
      - 'static' : lecteur non fixé et liste dans la page (mode cinéma, mobile en paysage bas) : aucun défilement automatique, la page reste où
                   l'on est (sinon elle quitterait le lecteur pour descendre à la ligne en cours) ; la ligne en cours reste surlignée. */
  #listMode() {
    if (document.documentElement?.classList?.contains('list-off')) return 'static';      // liste masquée : rien à faire défiler
    if (VideoPlayer.FIXED_MOBILE.matches) return 'fixed';
    if (innerWidth >= 1000 && !$('watch')?.classList.contains('theater')) return 'aside';
    return 'static';
  }

  /** Mobile à lecteur fixe : la liste est celle de la page, qui défile sous le lecteur et ses informations (collés en haut). `scrollIntoView` ne tient pas
      compte de ce bloc et laisserait la vidéo en cours cachée dessous : on amène donc la ligne juste sous lui, si elle n'est pas déjà visible,
      et on la fait clignoter un instant (la vidéo en cours est toujours surlignée par la classe « cur »). */
  #revealCurrent(smooth) {
    const row = document.querySelector('.list .row.cur');
    const dock = $('dock');
    if (!row || !dock) return;
    const head = document.querySelector('.next h2');                        // l'en-tête de la liste est collé sous le lecteur : il fait partie de la zone fixe
    const limit = dock.getBoundingClientRect().bottom + (head?.offsetHeight ?? 0) + 8;      // le haut de la zone visible de la liste
    const rect = row.getBoundingClientRect();
    if (rect.top < limit || rect.bottom > innerHeight) {
      const calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
      scrollBy({top: rect.top - limit, behavior: smooth && !calm ? 'smooth' : 'auto'});
    }
    row.classList.remove('flash');
    void row.offsetWidth;                                                   // relance l'animation même si la classe était déjà posée
    row.classList.add('flash');
  }

  /** Ouvre la page d'une vidéo ; hors connexion, attend le retour du réseau (sinon le navigateur afficherait sa page d'erreur et la liste de lecture serait perdue). */
  #navigate(url) {
    if (navigator.onLine !== false) { location.replace(url); return; }      // replace : d'une vidéo à l'autre, aucune entrée d'historique en plus (« Retour » quitte le lecteur)
    say('Hors connexion : la vidéo suivante démarrera au retour du réseau.');
    if (!this.#pendingUrl) window.addEventListener('online', () => { const target = this.#pendingUrl; this.#pendingUrl = null; if (target) location.replace(target); }, {once: true, signal: alive.signal});
    this.#pendingUrl = url;
  }

  /** Vidéo suivante ; `auto` : fin de lecture (et non une demande de l'utilisateur). */
  next(auto = false) {
    if (this.#order.next !== undefined) return this.#goto(this.#order.next, 1, auto);
    if (this.#repeat === 'all' || (!auto && this.#order.count > 1)) return this.#goto(this.#order.wrap(this.#shuffle), 1, auto);
    if (!auto) { video.currentTime = 0; return play(); }              // une seule vidéo : « suivante » la relance
    say('Fin de la liste.');
  }

  previous() {
    if (video.currentTime > 3) { video.currentTime = 0; return; }
    if (this.#order.previous !== undefined) return this.#goto(this.#order.previous, -1);
    if (this.#order.count > 1) return this.#goto(this.#order.last, -1);
    video.currentTime = 0;
  }

  #onEnded() {
    this.#resume.finish();
    if (this.#sleep.consumeEnd()) return;                  // minuterie « fin de la vidéo » : on s'arrête là, sans enchaîner
    if (this.#repeat === 'one') { video.currentTime = 0; return play(); }      // (repli : la boucle native s'en charge déjà)
    if (!this.#autoNext) return;
    if (window.Transfers?.busy()) return say('Lecture automatique suspendue : un envoi est en cours dans cet onglet.');
    this.next(true);
  }

  /* ----- lecture automatique, aléatoire et répétition (réglages lus et modifiés par PlayerUI) ----- */
  get autoNext() { return this.#autoNext; }
  get sleep() { return this.#sleep; }
  get variants() { return this.#variants; }
  get shuffle() { return this.#shuffle; }
  get repeat() { return this.#repeat; }

  setAutoNext(on) {
    this.#autoNext = on;
    prefs.set('autonext', on ? '1' : '0');
    this.#syncPlaylistUi();
    this.#ui.refreshMenu();
    say(on ? 'Lecture automatique activée.' : 'Lecture automatique désactivée.');
  }

  setShuffle(on) {
    this.#shuffle = on;
    prefs.set('shuffle', on ? '1' : '0');
    this.#order.rebuild(on);
    this.#order.save();
    this.#renderModes();
    say(on ? 'Lecture aléatoire activée.' : "Lecture dans l'ordre.");
  }

  cycleRepeat() { this.setRepeat({off: 'all', all: 'one', one: 'off'}[this.#repeat]); }

  setRepeat(mode) {
    this.#repeat = mode;
    prefs.set('repeat', mode);
    this.#renderModes();
    say({off: 'Répétition désactivée.', all: 'Répétition de toutes les vidéos.', one: 'Répétition de la vidéo.'}[mode]);
  }

  #renderModes() {
    this.#ui.renderModes({shuffle: this.#shuffle, repeat: this.#repeat});
    video.loop = this.#repeat === 'one';
    this.#syncPlaylistUi();
  }

  /** La liste de lecture est UNE SEULE : « Dans ce dossier ». Ses trois réglages (lecture automatique, aléatoire, répétition) ont un seul état, celui de cette classe :
      le menu des paramètres, la barre au-dessus de la liste et le clavier (S, R) le lisent et le modifient par les mêmes méthodes. */
  #bindPlaylistBar() {
    document.querySelector('.plmodes')?.addEventListener('click', (e) => {
      const what = e.target.closest?.('[data-pl]')?.dataset.pl;
      if (what === 'auto') this.setAutoNext(!this.#autoNext);
      else if (what === 'shuffle') this.setShuffle(!this.#shuffle);
      else if (what === 'repeat') this.cycleRepeat();
    }, {signal: alive.signal});
  }

  /** Reporte l'état des réglages sur la barre de la liste, et repère dans la liste la vidéo où mène « suivante » (l'ordre mélangé y devient visible). */
  #syncPlaylistUi() {
    const label = {off: 'désactivée', all: 'toutes les vidéos', one: 'cette vidéo'}[this.#repeat];
    for (const button of document.querySelectorAll('.plmodes [data-pl]')) {
      const kind = button.dataset.pl;
      const on = kind === 'auto' ? this.#autoNext : kind === 'shuffle' ? this.#shuffle : this.#repeat !== 'off';
      button.setAttribute('aria-pressed', String(on));
      if (kind === 'repeat') {
        button.setAttribute('aria-label', `Répétition : ${label}`);
        button.title = `Répétition (R) : ${label}`;
        button.querySelector('.plv').textContent = {off: 'Répéter', all: 'Tout répéter', one: 'Une vidéo'}[this.#repeat];
        const icon = this.#repeat === 'one' ? icons.repeat1 : icons.repeat;
        if (icon) button.querySelector('.plic').innerHTML = icon;
      }
    }
    const next = this.#order.next === undefined ? undefined : items[this.#order.next]?.f;
    for (const row of document.querySelectorAll('.list .row')) {
      let same = false;
      try { same = next !== undefined && decodeURIComponent(row.dataset.f) === next; } catch { /* nom illisible : pas de repère */ }
      row.classList.toggle('upnext', same);
    }
  }

  /* ----- clavier ----- */
  #onKey(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (local && !items.length) return;                    // accueil sans fichier : les touches (espace…) gardent leur rôle dans la page
    const tag = (e.target.tagName || '').toLowerCase();
    const type = (e.target.type || '').toLowerCase();
    if (tag === 'textarea' || (tag === 'input' && type !== 'range')) return;
    const {key} = e;
    const lower = key.toLowerCase();
    if (tag === 'button' && (key === ' ' || key === 'Enter')) return;
    if (e.target.closest?.('.vp-menu')) return;            // dans le menu des paramètres, les flèches parcourent les choix
    if (this.#ui.locked) {                                 // commandes verrouillées : seule la touche V répond (elle déverrouille)
      if (lower === 'v') { this.#ui.toggleLock(); e.preventDefault(); }
      return;
    }
    // le curseur de volume garde ses flèches natives
    if (e.target.id === 'vp-vol' && key.startsWith('Arrow')) return;

    const volume = (delta) => { this.#settings.setVolume(this.#settings.volume + delta); this.#ui.peekVolume(); };
    const actions = {
      k: () => this.#ui.toggle(),
      ' ': () => this.#ui.toggle(),
      j: () => this.#ui.skip(-10),
      l: () => this.#ui.skip(10),
      ArrowLeft: () => this.#ui.skip(-5),
      ArrowRight: () => this.#ui.skip(5),
      ArrowUp: () => volume(0.05),
      ArrowDown: () => volume(-0.05),
      Home: () => this.#ui.jumpTo(0),
      End: () => this.#ui.jumpTo(1),
      n: () => this.next(),
      p: () => this.previous(),
      s: () => this.setShuffle(!this.#shuffle),
      r: () => this.cycleRepeat(),
      m: () => { this.#settings.toggleMute(); this.#ui.peekVolume(); },
      f: () => this.#ui.toggleFullscreen(),
      t: () => this.#ui.toggleTheater(),
      i: () => this.#ui.togglePip(),
      c: () => this.#ui.toggleCaptions(),
      v: () => this.#ui.toggleLock(),
      '<': () => this.#settings.stepRate(-1),
      ',': () => (video.paused ? this.#ui.step(-1) : this.#settings.stepRate(-1)),       // en pause : image précédente ; en lecture : plus lentement
      '>': () => this.#settings.stepRate(1),
      '.': () => (video.paused ? this.#ui.step(1) : this.#settings.stepRate(1)),         // en pause : image suivante ; en lecture : plus vite
    };
    for (let digit = 0; digit <= 9; digit++) actions[String(digit)] = () => this.#ui.jumpTo(digit / 10);     // 0 à 9 : 0 % à 90 % de la vidéo
    const action = actions[key] ?? actions[lower];
    if (!action) return;
    action();
    e.preventDefault();
  }

  /** Touches multimédia du téléphone / du clavier et écran de verrouillage : titre, dossier et vignette de la vidéo en cours. */
  #updateMediaTitle(title) {
    if (!('mediaSession' in navigator)) return;
    const metadata = {title, album: 'Ma bibliothèque'};
    if (!local) {                                           // dossier et vignette : fichiers de la bibliothèque seulement
      metadata.artist = $('watch')?.dataset.folder ?? '';
      metadata.artwork = [{src: `/thumb?f=${encodeURIComponent(items[index].f)}`}];
    }
    try { navigator.mediaSession.metadata = new MediaMetadata(metadata); } catch { /* titre non affiché sur l'écran de verrouillage */ }
  }

  /** Position, durée et vitesse annoncées au système : la barre de progression de l'écran de verrouillage suit la vidéo et peut être déplacée. */
  #syncMediaSession() {
    const session = navigator.mediaSession;
    session.playbackState = video.paused ? 'paused' : 'playing';
    if (!session.setPositionState || !Number.isFinite(video.duration) || video.duration <= 0) return;
    try { session.setPositionState({duration: video.duration, playbackRate: video.playbackRate || 1, position: Math.min(video.currentTime, video.duration)}); } catch { /* état non annoncé */ }
  }

  #setupMediaSession() {
    if (!('mediaSession' in navigator)) return;
    this.#updateMediaTitle(document.querySelector('.vtitle')?.textContent ?? document.title);
    const handlers = {
      previoustrack: () => this.previous(),
      nexttrack: () => this.next(),
      seekbackward: ({seekOffset} = {}) => this.#ui.skip(-(seekOffset || 10)),
      seekforward: ({seekOffset} = {}) => this.#ui.skip(seekOffset || 10),
      play: () => play(),
      pause: () => video.pause(),
      seekto: ({seekTime} = {}) => { if (Number.isFinite(seekTime) && Number.isFinite(video.duration)) video.currentTime = Math.min(Math.max(0, seekTime), video.duration); },
    };
    for (const [name, handler] of Object.entries(handlers)) {
      try { navigator.mediaSession.setActionHandler(name, handler); } catch { /* action non prise en charge */ }
    }
    for (const type of ['loadedmetadata', 'durationchange', 'play', 'pause', 'seeked', 'ratechange', 'ended']) video.addEventListener(type, () => this.#syncMediaSession());
  }
}

const player = new VideoPlayer();
if (local) {                                               // interface proposée à la page d'accueil
  window.BiblioLocal = {
    prepare: (files) => LocalFiles.sniff(files),             // classe les fichiers « .ts » d'après leur contenu (MPEG-TS ou TypeScript)
    add: (files) => player.addLocal(files),
    play: (target) => player.playLocal(target),
    setMode: (mode) => player.setLocalMode(mode),
    remove: (target) => player.removeLocal(target),
    clear: () => player.clearLocal(),
  };
}
