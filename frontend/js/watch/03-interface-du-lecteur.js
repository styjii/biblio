
/** Interface du lecteur (conventions de YouTube, Video.js et Plyr) : barre de commandes qui se masque, position (plage chargée, survol, glissement),
    précédente / suivante, ±10 s, aléatoire, répétition, volume, plein écran, mode cinéma, image dans l'image, et menu des
    paramètres (lecture automatique, aléatoire, répétition, vitesse, sous-titres, téléchargement), gestes tactiles
    (tape = commandes, double tape sur les côtés = ±10 s), verrouillage des
    commandes (bouton qui devient bouton de déverrouillage), orientation du plein écran (automatique selon la vidéo,
    paysage ou portrait), masquage du curseur de la souris après un moment d'inactivité, mode cinéma (bouton toujours présent :
    page large sur grand écran, lecteur adapté à la forme de la vidéo sur écran étroit, image sans bandes noires en plein écran).
    Aucune commande n'est placée hors du lecteur.
    Sans ce script, les commandes natives restent. */
class PlayerUI {
  static HIDE_AFTER = 3000;                              // ms sans activité avant de masquer les commandes (en lecture comme en pause)
  static SKIP = 10;                                      // s : double tape sur un côté de l'image
  static DOUBLE_TAP = 300;                               // ms entre deux tapes d'un double tape
  static QUIET = 800;                                    // ms après un double tape sur une vidéo en pause : les événements « play » / « pause » qu'il provoque n'affichent pas les commandes
  static CURSOR_HIDE_AFTER = 3000;                       // ms sans mouvement de la souris avant de masquer le curseur
  static ORIENTATIONS = ['auto', 'landscape', 'portrait'];
  static ORIENTATION_LABELS = {auto: 'Automatique', landscape: 'Paysage', portrait: 'Portrait'};
  static FRAME = 1 / 30;                                 // s : pas de l'avance image par image (la cadence réelle de la vidéo n'est pas connue du navigateur)
  static VOLUME_STEP = 0.05;                             // molette sur le volume, flèches haut / bas
  static MENU_FIT = [[false, 0], [false, 38], [false, 34], [false, 30], [true, 34], [true, 30], [true, 26]];      // [deux colonnes, hauteur d'une ligne en px (0 : celle du CSS)] essayés dans l'ordre
  static LOCK_PEEK = 3000;                               // ms : le bouton de déverrouillage reste affiché après une tape sur l'écran verrouillé
  static FILL_MAX_CROP = 0.25;                           // mode cinéma en plein écran : l'image remplit l'écran si cela en rogne au plus ce quart

  #box = $('vbox');
  #page = $('watch');
  #ui = $('vp-ui');
  #seek = $('vp-seek');
  #tip = $('vp-tip');
  #buf = $('vp-buf');
  #menu = $('vp-menu');
  #cap = $('vp-cap');
  #settings;
  #host;
  #hideTimer = 0;
  #quietUntil = 0;
  #cursorTimer = 0;
  #orientation = 'auto';                                 // auto : suit la forme de la vidéo ; sinon verrouillage paysage / portrait
  #raf = 0;
  #overBar = false;
  #dragging = false;
  #ratio = 0;                                            // position visée pendant un glissement (0 à 1)
  #pointerType = 'mouse';
  #panel = 'root';
  #tracks = [...(video.textTracks ?? [])];
  #active = null;                                        // piste de sous-titres affichée
  #lastSecond = -1;
  #loadedOnce = false;                                   // les métadonnées de la vidéo ont été reçues (sinon une erreur de format est définitive)
  #skipFx = {left: {total: 0, timer: 0}, right: {total: 0, timer: 0}};
  #pinched = false;                                      // un pincement à deux doigts vient d'avoir lieu : la tape qui suit son relâchement n'en est pas une
  #locked = false;                                       // commandes verrouillées (boutons, gestes et clavier sont sans effet)
  #lockTimer = 0;

  /** `settings` : PlaybackSettings (volume, vitesse) ; `host` : VideoPlayer (vidéo suivante / précédente). */
  constructor(settings, host) {
    this.#settings = settings;
    this.#host = host;
    video.controls = false;
    this.#box.classList.add('vp-on');
    this.#bindButtons();
    this.#bindPlayback();
    this.#bindError();
    this.#bindWheel();
    this.#bindSeekBar();
    this.#bindGestures();
    this.#bindAutoHide();
    this.#bindCursor();
    this.#bindMenu();
    this.#bindCaptions();
    this.#bindScreen();
    this.#bindOrientation();
    this.#bindShape();
    this.#bindLock();
    this.#bindTips();
    this.#renderPlay();
    this.#renderBusy();
    this.#renderProgress();
  }

  static clock(seconds) {
    const total = Number.isFinite(seconds) && seconds > 0 ? Math.floor(seconds) : 0;
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = String(total % 60).padStart(2, '0');
    return h ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`;
  }

  /* ----- actions (aussi appelées par le clavier) ----- */
  toggle({quiet = false} = {}) {
    this.#flash(video.paused || video.ended ? 'play' : 'pause');
    if (quiet) this.#quiet();
    if (video.paused || video.ended) play(); else video.pause();
  }

  /** Saut relatif avec retour visuel sur le côté concerné. `quiet` (double tape sur une vidéo en pause) : les commandes ne s'affichent pas. */
  skip(seconds, {quiet = false} = {}) {
    seekBy(seconds);
    this.#showSkip(seconds < 0 ? 'left' : 'right', seconds);
    if (quiet) this.#quiet(); else this.#poke();
  }

  /** Aller à un pourcentage de la vidéo (touches 0 à 9). */
  jumpTo(ratio) {
    if (!Number.isFinite(video.duration)) return;
    video.currentTime = Math.min(video.duration - END_GUARD, Math.max(0, video.duration * ratio));
    this.#poke();
  }

  /** Aller à une position (en secondes) : jamais jusqu'à la toute fin, avec l'affichage de la barre pendant un instant. */
  seekTo(seconds) {
    if (!Number.isFinite(video.duration)) return;
    video.currentTime = Math.min(Math.max(0, video.duration - END_GUARD), Math.max(0, seconds));
    this.#poke();
  }

  async toggleFullscreen() {
    fullscreenScroll.expect();                           // position de la page retenue : elle doit être retrouvée à la sortie (03-defilement-plein-ecran.js)
    fullscreenKeeper.expect();                           // état d'avant la transition, rétabli si le navigateur y perd la position ou la lecture (03-plein-ecran.js)
    const active = document.fullscreenElement ?? document.webkitFullscreenElement;
    try {
      if (active) await (document.exitFullscreen ?? document.webkitExitFullscreen)?.call(document);
      else if (video.webkitDisplayingFullscreen) video.webkitExitFullscreen?.();         // plein écran natif d'iPhone
      else if (this.#box.requestFullscreen) await this.#box.requestFullscreen({navigationUI: 'hide'});
      else if (this.#box.webkitRequestFullscreen) this.#box.webkitRequestFullscreen();
      else if (video.webkitEnterFullscreen) video.webkitEnterFullscreen();               // iPhone : plein écran natif de la vidéo (sans nos commandes)
      else say('Plein écran non disponible sur ce navigateur.');
    } catch { /* plein écran refusé ou déjà fermé : sans conséquence */ }
  }

  get #fullscreen() { return (document.fullscreenElement ?? document.webkitFullscreenElement) === this.#box; }

  /** Mode cinéma : la vidéo prend le plus de place possible, selon la situation.
      - grand écran (≥ 1000 px) : le lecteur prend toute la largeur de la page, la liste passe dessous (CSS) ;
      - écran étroit : le lecteur prend la forme de la vidéo (plus haut pour une vidéo verticale, moins pour un film large) (CSS, --vp-ar) ;
      - plein écran : l'image remplit l'écran, sans bandes noires, tant que cela n'en rogne qu'une petite partie (#fit).
      Le réglage est commun à tous ces cas et mémorisé. Sans `force` (clic, touche T), un message le confirme quand la page ne montre pas le changement. */
  toggleTheater(force) {
    const on = force ?? !this.#page.classList.contains('theater');
    this.#page.classList.toggle('theater', on);
    this.#ui.querySelector('[data-act="theater"]')?.setAttribute('aria-pressed', String(on));
    prefs.set('theater', on ? '1' : '0');
    this.#fit();
    if (force === undefined && (this.#fullscreen || innerWidth < 1000)) say(on ? 'Mode cinéma activé' : 'Mode cinéma désactivé');
  }

  /** Forme de la vidéo (pour le lecteur étroit) et remplissage de l'écran en plein écran (mode cinéma). */
  #bindShape() {
    for (const type of ['loadedmetadata', 'resize', 'emptied']) video.addEventListener(type, () => this.#fit());
    addEventListener('resize', () => this.#fit());          // rotation de l'appareil, redimensionnement de la fenêtre
    this.#fit();
  }

  #fit() {
    const {videoWidth: w, videoHeight: h} = video;
    this.#box.style.setProperty('--vp-ar', w && h ? (w / h).toFixed(4) : '');           // vide : retour à 16/9
    let fill = false;
    if (this.#page.classList.contains('theater') && this.#fullscreen && w && h && this.#box.clientHeight) {
      const r = (this.#box.clientWidth / this.#box.clientHeight) / (w / h);             // écran / vidéo : > 1 = écran plus large que la vidéo
      fill = 1 - Math.min(r, 1 / r) <= PlayerUI.FILL_MAX_CROP;                         // part de l'image qui serait rognée
    }
    this.#box.classList.toggle('fill', fill);
  }

  /** Image par image (en pause) : avance ou recule d'une image (≈ 1/30 s). */
  step(direction) {
    if (!video.paused || !Number.isFinite(video.duration)) return;
    video.currentTime = Math.min(Math.max(0, video.duration - END_GUARD), Math.max(0, video.currentTime + direction * PlayerUI.FRAME));
    this.#poke();
  }

  async togglePip() {
    try {
      if (document.pictureInPictureElement) await document.exitPictureInPicture();
      else await video.requestPictureInPicture();
    } catch { say("Image dans l'image indisponible."); }
  }

  toggleCaptions() {
    if (!this.#tracks.length) return say('Aucun sous-titre pour cette vidéo.');
    if (this.#active) return this.#selectTrack(-1, true);
    const wanted = this.#tracks.findIndex((t) => t.label === prefs.get('cc', ''));
    this.#selectTrack(wanted >= 0 ? wanted : 0, true);
  }

  /** Télécharge la vidéo en cours (lien de téléchargement du serveur, sans quitter la page). */
  download() {
    const link = document.createElement('a');
    link.href = local ? items[index].u : cfg.download;      // fichier local : l'URL locale du fichier choisi
    link.download = local ? items[index].f : '';
    document.body.append(link);
    link.click();
    link.remove();
    say('Téléchargement lancé.');
  }

  /** L'aléatoire et la répétition ne vivent que dans le menu des paramètres : s'il est ouvert, ses lignes sont mises à jour. */
  renderModes() {
    if (!this.#menu.hidden) this.#renderMenu(true);
  }

  /** Affiche un instant le curseur de volume (réglage au clavier). */
  peekVolume() {
    const box = $('vp-volbox');
    box.classList.add('peek');
    clearTimeout(this.#peekTimer);
    this.#peekTimer = setTimeout(() => box.classList.remove('peek'), 1500);
    this.#poke();
  }
  #peekTimer = 0;

  /* ----- boutons ----- */
  #bindButtons() {
    this.#ui.addEventListener('click', (e) => {
      if (this.#locked) return;
      const button = e.target.closest('[data-act]');
      if (!button) return;
      ({
        play: () => this.toggle(),
        prev: () => this.#host.previous(),
        next: () => this.#host.next(),
        back: () => this.skip(-PlayerUI.SKIP),
        fwd: () => this.skip(PlayerUI.SKIP),
        mute: () => { this.#settings.toggleMute(); this.peekVolume(); },       // en très petit lecteur, le curseur s'ouvre un instant
        cc: () => this.toggleCaptions(),
        settings: () => this.#toggleMenu(),
        theater: () => this.toggleTheater(),
        pip: () => this.togglePip(),
        fs: () => this.toggleFullscreen(),
      })[button.dataset.act]?.();
      if (e.detail > 0) button.blur();                   // clic à la souris : le focus ne reste pas sur le bouton (la barre d'espace garde son rôle)
    });
    if (prefs.get('theater', '0') === '1') this.toggleTheater(true);
    else this.toggleTheater(false);
    if (document.pictureInPictureEnabled && !video.disablePictureInPicture) $('vp-pip').hidden = false;
  }

  /* ----- état de la lecture ----- */
  #bindPlayback() {
    const on = (type, handler) => video.addEventListener(type, handler);
    for (const type of ['play', 'pause', 'ended', 'emptied']) on(type, () => this.#renderPlay());
    for (const type of ['waiting', 'seeking', 'seeked', 'canplay', 'playing', 'loadstart', 'loadeddata', 'error', 'emptied']) on(type, () => this.#renderBusy());
    on('play', () => { this.#pokeUnlessQuiet(); this.#kick(); });
    on('playing', () => this.#kick());
    on('ratechange', () => { if (!this.#menu.hidden) this.#renderMenu(true); });      // la vitesse n'est affichée que dans le menu
    on('pause', () => this.#pokeUnlessQuiet());                    // en pause : les commandes se masquent aussi après un moment d'inactivité (réapparition au moindre mouvement)
    on('ended', () => this.#showUI());                  // vidéo terminée : les commandes (Revoir, suivante) restent affichées
    on('timeupdate', () => { if (!this.#raf) this.#renderProgress(); });
    for (const type of ['durationchange', 'loadedmetadata', 'seeked', 'emptied']) on(type, () => this.#renderProgress());
    for (const type of ['progress', 'loadedmetadata', 'seeked', 'canplay', 'emptied']) on(type, () => this.#renderBuffered());
    on('enterpictureinpicture', () => { if (this.#active) this.#active.mode = 'showing'; this.#cap.hidden = true; });
    on('leavepictureinpicture', () => { if (this.#active) this.#active.mode = 'hidden'; this.#cap.hidden = false; this.#renderCue(); });
  }

  #renderPlay() {
    const state = video.ended ? 'replay' : video.paused ? 'play' : 'pause';
    const label = {replay: 'Revoir (K)', play: 'Lecture (K)', pause: 'Pause (K)'}[state];
    for (const button of this.#ui.querySelectorAll('[data-act="play"]')) {
      setIcon(button, state);
      button.dataset.state = state;
      button.setAttribute('aria-label', label.replace(' (K)', ''));
      button.title = label;
    }
    this.#box.classList.toggle('paused', video.paused || video.ended);
  }

  /** Roue de chargement : lecture qui attend des données, saut en cours, ou vidéo en cours de chargement. */
  #renderBusy() {
    const starving = video.readyState < 3 && !video.error && !video.ended;
    const busy = starving && (video.seeking || !video.paused || (video.readyState === 0 && video.networkState === 2));
    this.#box.classList.toggle('busy', busy);
  }

  /** Retour visuel géant au centre (lecture, pause). */
  #flash(name) {
    const fx = $('vp-fx');
    fx.innerHTML = icons[name] ?? '';
    fx.classList.remove('go');
    void fx.offsetWidth;                                 // relance l'animation même si elle est déjà en cours
    fx.classList.add('go');
  }

  /** Retour visuel d'un saut : les sauts rapprochés s'additionnent (+10 s, +20 s…). */
  #showSkip(side, seconds) {
    const state = this.#skipFx[side];
    state.total += Math.abs(seconds);
    const fx = $(side === 'left' ? 'vp-sk-l' : 'vp-sk-r');
    fx.textContent = `${side === 'left' ? '−' : '+'}${state.total} s`;
    fx.classList.remove('go');
    void fx.offsetWidth;
    fx.classList.add('go');
    clearTimeout(state.timer);
    state.timer = setTimeout(() => { state.total = 0; }, 900);
  }

  /* ----- position ----- */
  #bindSeekBar() {
    const seek = this.#seek;
    const ratioAt = (e) => {
      const rect = seek.getBoundingClientRect();
      return rect.width > 0 ? Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width)) : 0;
    };
    const preview = (e) => {
      const rect = seek.getBoundingClientRect();
      const ratio = ratioAt(e);
      const half = this.#tip.offsetWidth / 2;
      this.#tip.textContent = PlayerUI.clock(ratio * (video.duration || 0));
      this.#tip.style.left = `${Math.min(rect.width - half, Math.max(half, ratio * rect.width))}px`;
      seek.style.setProperty('--h', ratio);                // plage « fantôme » jusqu'au point visé
      return ratio;
    };
    seek.addEventListener('pointerdown', (e) => {
      if (e.button) return;
      seek.setPointerCapture?.(e.pointerId);
      this.#dragging = true;
      this.#box.classList.add('scrub');
      this.#ratio = preview(e);
      this.#paintPosition(this.#ratio);
    });
    seek.addEventListener('pointermove', (e) => {
      if (!this.#dragging && e.pointerType !== 'mouse') return;
      const ratio = preview(e);
      if (this.#dragging) { this.#ratio = ratio; this.#paintPosition(ratio); }
    });
    const finish = (e, commit) => {
      if (!this.#dragging) return;
      this.#dragging = false;
      this.#box.classList.remove('scrub');
      if (commit) this.jumpTo(this.#ratio);
      this.#renderProgress();
      if (e.pointerId !== undefined) seek.releasePointerCapture?.(e.pointerId);
    };
    seek.addEventListener('pointerup', (e) => finish(e, true));
    seek.addEventListener('pointercancel', (e) => finish(e, false));
  }

  #paintPosition(ratio) {
    this.#seek.style.setProperty('--p', ratio);
    $('vp-time').textContent = `${PlayerUI.clock(ratio * (video.duration || 0))} / ${PlayerUI.clock(video.duration)}`;
  }

  #renderProgress() {
    if (this.#dragging) return;
    const {duration, currentTime} = video;
    const known = Number.isFinite(duration) && duration > 0;
    this.#seek.style.setProperty('--p', known ? Math.min(1, currentTime / duration) : 0);
    const second = Math.floor(currentTime);
    if (second !== this.#lastSecond || !known) {          // le texte ne change qu'une fois par seconde
      this.#lastSecond = second;
      $('vp-time').textContent = `${PlayerUI.clock(currentTime)} / ${PlayerUI.clock(known ? duration : 0)}`;
      this.#seek.setAttribute('aria-valuenow', String(known ? Math.round((currentTime / duration) * 100) : 0));
      this.#seek.setAttribute('aria-valuetext', `${PlayerUI.clock(currentTime)} sur ${PlayerUI.clock(known ? duration : 0)}`);
    }
  }

  /** Plages déjà en mémoire tampon (il peut y en avoir plusieurs après des sauts). */
  #renderBuffered() {
    const {duration, buffered} = video;
    const parts = [];
    if (Number.isFinite(duration) && duration > 0) {
      for (let i = 0; i < buffered.length; i++) {
        const part = document.createElement('i');
        part.style.left = `${(buffered.start(i) / duration) * 100}%`;
        part.style.width = `${((buffered.end(i) - buffered.start(i)) / duration) * 100}%`;
        parts.push(part);
      }
    }
    this.#buf.replaceChildren(...parts);
  }

  /** Pendant la lecture, la barre est redessinée à chaque image affichée (fluide), et seulement si elle est visible. */
  #kick() {
    if (this.#raf || typeof requestAnimationFrame !== 'function') return;
    const step = () => {
      this.#raf = 0;
      this.#renderProgress();
      if (!video.paused && !document.hidden && !this.#box.classList.contains('ui-off')) this.#raf = requestAnimationFrame(step);
    };
    this.#raf = requestAnimationFrame(step);
  }

  /* ----- gestes (souris et tactile) ----- */
  #bindGestures() {
    const box = this.#box;
    let lastTap = {time: 0, zone: ''};
    let tapTimer = 0;
    const fingers = new Set();
    box.addEventListener('pointerdown', (e) => {         // deux doigts posés (pincement) : aucune tape ne doit en sortir
      if (e.pointerType === 'mouse') return;
      fingers.add(e.pointerId);
      if (fingers.size > 1) this.#pinched = true;
    });
    const lift = (e) => { fingers.delete(e.pointerId); if (!fingers.size) setTimeout(() => { this.#pinched = false; }, 0); };
    box.addEventListener('pointercancel', lift);
    box.addEventListener('pointerup', (e) => {
      this.#pointerType = e.pointerType;
      lift(e);
      if (e.target !== video) return;                    // boutons, barre, menu : ils ont leurs propres actions
      if (this.#pinched) return;                                          // relâchement d'un pincement (zoom) : ce n'est pas une tape
      if (this.#locked) { this.#peekLock(); return; }                     // verrouillé : une tape n'affiche que le bouton de déverrouillage
      if (!this.#menu.hidden) { this.#closeMenu(); return; }
      if (e.pointerType === 'mouse') { if (e.button === 0) this.toggle(); return; }
      const rect = video.getBoundingClientRect();
      const x = (e.clientX - rect.left) / rect.width;
      const zone = x < 0.33 ? 'left' : x > 0.67 ? 'right' : 'center';
      const now = Date.now();
      clearTimeout(tapTimer);
      if (now - lastTap.time < PlayerUI.DOUBLE_TAP && lastTap.zone === zone) {        // double tape
        lastTap = {time: 0, zone: ''};
        const quiet = video.paused;                                       // vidéo en pause : les commandes se masquent (ou restent masquées), elles ne sont pas réaffichées
        if (zone === 'center') this.toggle({quiet}); else this.skip(zone === 'left' ? -PlayerUI.SKIP : PlayerUI.SKIP, {quiet});
        return;
      }
      lastTap = {time: now, zone};
      tapTimer = setTimeout(() => this.#toggleUI(), PlayerUI.DOUBLE_TAP);            // simple tape, une fois la fenêtre du double tape écoulée : afficher / masquer les commandes
    });
    box.addEventListener('dblclick', (e) => {
      if (e.target === video && this.#pointerType === 'mouse' && !this.#locked) this.toggleFullscreen();   // (les deux clics ont déjà rétabli l'état lecture / pause)
    });
  }

  /* ----- infobulles ----- */
  /** Le « title » de chaque bouton passe dans « data-tip » (infobulle dessinée par le CSS, au style du lecteur) : pas de seconde infobulle du navigateur.
      Les libellés changent en cours de route (lecture / pause, plein écran…) : un observateur reprend chaque nouveau « title ». */
  #bindTips() {
    const take = (el) => { if (el.title) { el.dataset.tip = el.title; el.removeAttribute('title'); } };
    for (const el of this.#box.querySelectorAll?.('[title]') ?? []) take(el);
    if (typeof MutationObserver === 'undefined') return;
    new MutationObserver((records) => { for (const {target} of records) take(target); }).observe(this.#box, {subtree: true, attributes: true, attributeFilter: ['title']});
  }

  /* ----- verrouillage des commandes ----- */
  get locked() { return this.#locked; }

  /** Verrouillé : plus de boutons, de gestes ni de raccourcis (la lecture continue). Seul le bouton de déverrouillage répond : il reste affiché 3 s après
      le verrouillage, puis après chaque tape sur l'écran. C'est le même bouton dans les deux états : cadenas fermé pour verrouiller, cadenas ouvert pour déverrouiller. */
  toggleLock(force = !this.#locked) {
    if (force === this.#locked) return;
    this.#locked = force;
    this.#box.classList.toggle('locked', force);
    clearTimeout(this.#lockTimer);
    this.#box.classList.remove('lock-peek');
    this.#renderLock();
    this.#rememberLock();
    if (force) { this.#closeMenu(); this.#peekLock(); } else this.#poke();
    say(force ? 'Commandes verrouillées' : 'Commandes déverrouillées');
  }

  /** Le verrouillage est conservé pour les vidéos suivantes : à chaque changement d'état il est mémorisé pour l'onglet (vidéo suivante ou précédente,
      lecture automatique, rechargement de la page, retour du navigateur…). Il tombe avec l'onglet ; seul le bouton de déverrouillage (ou la touche V) l'enlève. */
  #rememberLock() {
    try {
      if (this.#locked) sessionStorage.setItem('vl:lock', '1'); else sessionStorage.removeItem('vl:lock');
    } catch { /* verrouillage non mémorisé */ }
  }

  #bindLock() {
    const button = $('vp-lock');
    button.addEventListener('click', (e) => {
      this.toggleLock();
      if (e.detail > 0) button.blur();
    });
    let kept = false;
    try { kept = sessionStorage.getItem('vl:lock') === '1'; } catch { /* rien à reprendre */ }
    this.#renderLock();
    if (kept) this.toggleLock(true);
  }

  #renderLock() {
    const button = $('vp-lock');
    const label = this.#locked ? 'Déverrouiller les commandes' : 'Verrouiller les commandes';
    setIcon(button, this.#locked ? 'unlock' : 'lock');
    button.setAttribute('aria-pressed', String(this.#locked));
    button.setAttribute('aria-label', label);
    button.title = `${label} (V)`;
  }

  #peekLock() {
    this.#box.classList.add('lock-peek');
    clearTimeout(this.#lockTimer);
    this.#lockTimer = setTimeout(() => this.#box.classList.remove('lock-peek'), PlayerUI.LOCK_PEEK);
  }

  /* ----- masquage automatique du curseur de la souris ----- */
  /** Sans mouvement de la souris pendant CURSOR_HIDE_AFTER sur le lecteur, le curseur disparaît ; il revient dès qu'elle bouge.
      Indépendant des commandes : il s'applique aussi en pause et au-dessus de la barre. Le tactile n'est pas concerné. */
  #bindCursor() {
    const box = this.#box;
    const wake = () => {
      box.classList.remove('cursor-off');
      clearTimeout(this.#cursorTimer);
      this.#cursorTimer = setTimeout(() => box.classList.add('cursor-off'), PlayerUI.CURSOR_HIDE_AFTER);
    };
    const stop = () => { clearTimeout(this.#cursorTimer); box.classList.remove('cursor-off'); };
    box.addEventListener('pointermove', (e) => { if (e.pointerType === 'mouse') wake(); });
    box.addEventListener('pointerdown', (e) => { if (e.pointerType === 'mouse') wake(); });
    box.addEventListener('pointerleave', stop);          // la souris quitte le lecteur : curseur normal ailleurs
    document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
  }

  /* ----- masquage automatique des commandes ----- */
  #bindAutoHide() {
    const box = this.#box;
    box.addEventListener('pointermove', (e) => { if (e.pointerType === 'mouse') this.#poke(); });
    box.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') { this.#overBar = false; this.#schedule(800); } });
    for (const part of this.#ui.querySelectorAll('.vp-bar,.vp-mid,.vp-menu')) {
      part.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') this.#overBar = true; });
      part.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') this.#overBar = false; });
    }
    this.#ui.addEventListener('pointerdown', () => this.#poke());
    box.addEventListener('focusin', () => this.#poke());
    document.addEventListener('keydown', () => this.#poke());
    document.addEventListener('visibilitychange', () => { if (!document.hidden) this.#kick(); });
  }

  get #hidden() { return this.#box.classList.contains('ui-off'); }
  #showUI() { clearTimeout(this.#hideTimer); this.#box.classList.remove('ui-off'); this.#kick(); }
  #hideUI() { if (!video.ended && this.#menu.hidden && !this.#dragging) this.#box.classList.add('ui-off'); }
  #poke() { this.#showUI(); this.#schedule(); }
  #schedule(delay = PlayerUI.HIDE_AFTER) {
    clearTimeout(this.#hideTimer);
    if (video.ended || !this.#menu.hidden || this.#overBar || this.#dragging) return;
    this.#hideTimer = setTimeout(() => this.#hideUI(), delay);
  }
  #toggleUI() { if (this.#hidden) this.#poke(); else this.#hideUI(); }
  /** Double tape sur une vidéo en pause : commandes masquées tout de suite, et pas réaffichées par le « play » / « pause » qui en découle. */
  #quiet() {
    this.#quietUntil = Date.now() + PlayerUI.QUIET;
    clearTimeout(this.#hideTimer);
    this.#hideUI();
  }
  #pokeUnlessQuiet() { if (Date.now() < this.#quietUntil) this.#quiet(); else this.#poke(); }

  /* ----- menu des paramètres ----- */
  #bindMenu() {
    document.addEventListener('pointerdown', (e) => {    // un clic ailleurs referme le menu
      if (!this.#menu.hidden && !e.target.closest('.vp-menu,[data-act="settings"]')) this.#closeMenu();
    });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !this.#menu.hidden) this.#closeMenu(); });
    addEventListener('resize', () => { if (!this.#menu.hidden) this.#fitMenu(); });              // rotation, redimensionnement : le menu est réajusté
    this.#menu.addEventListener('keydown', (e) => {      // flèches haut / bas : on parcourt les choix
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      const choices = [...this.#menu.querySelectorAll('button')];
      const next = choices.indexOf(document.activeElement) + (e.key === 'ArrowDown' ? 1 : -1);
      choices[(next + choices.length) % choices.length]?.focus();
      e.preventDefault();
    });
  }

  /** La minuterie a changé d'état (réglage, arrêt) : le menu ouvert en tient compte. */
  refreshMenu() { if (!this.#menu.hidden) this.#renderMenu(true); }

  #toggleMenu() { if (this.#menu.hidden) this.#openMenu(); else this.#closeMenu(); }

  #openMenu(panel = 'root') {
    this.#panel = panel === 'orient' && !this.#fullscreen ? 'root' : panel;
    this.#menu.hidden = false;
    this.#box.classList.add('menu');
    $('vp-set').setAttribute('aria-expanded', 'true');
    this.#renderMenu();
    this.#showUI();
  }

  #closeMenu() {
    this.#menu.hidden = true;
    this.#box.classList.remove('menu');
    $('vp-set').setAttribute('aria-expanded', 'false');
    this.#schedule();
  }

  /** `keepFocus` : un réglage vient d'être basculé, le focus reste sur la même ligne (sinon il va sur la première). */
  #renderMenu(keepFocus = false) {
    const rows = [];
    const focused = keepFocus ? [...this.#menu.querySelectorAll('button')].indexOf(document.activeElement) : -1;
    const row = (label, {value = '', checked, icon, onClick, header, toggle} = {}) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.setAttribute('role', header ? 'menuitem' : toggle ? 'menuitemcheckbox' : checked !== undefined ? 'menuitemradio' : 'menuitem');
      if (header) button.className = 'hd';
      if (checked !== undefined || toggle) button.classList.toggle('on', Boolean(checked ?? toggle.on));
      if (checked !== undefined || header) {
        const mark = document.createElement('span');
        mark.className = 'ck';
        mark.innerHTML = header ? (icons.chevron_left ?? '') : (icons.check ?? '');
        button.append(mark);
      } else if (icon) {
        const mark = document.createElement('span');
        mark.className = 'ck ic';
        mark.innerHTML = icon;
        button.append(mark);
      }
      const text = document.createElement('span');
      text.textContent = label;
      button.append(text);
      if (toggle) { const sw = document.createElement('span'); sw.className = 'sw'; button.append(sw); }
      else if (value) { const v = document.createElement('span'); v.className = 'val'; v.textContent = value; button.append(v); }
      if (checked !== undefined) button.setAttribute('aria-checked', String(Boolean(checked)));
      else if (toggle) button.setAttribute('aria-checked', String(Boolean(toggle.on)));
      button.addEventListener('click', onClick);
      rows.push(button);
    };
    const rateLabel = (r) => (r === 1 ? 'Normale' : `${String(r).replace('.', ',')}×`);
    const repeatLabel = {off: 'Désactivée', all: 'Toutes les vidéos', one: 'Cette vidéo'};
    const host = this.#host;
    if (this.#panel === 'speed') {
      row('Vitesse de lecture', {header: true, onClick: () => this.#openMenu('root')});
      for (const rate of PlaybackSettings.RATES) {
        row(rateLabel(rate), {checked: rate === this.#settings.rate, onClick: () => { this.#settings.setRate(rate); this.#closeMenu(); }});
      }
    } else if (this.#panel === 'subs') {
      row('Sous-titres', {header: true, onClick: () => this.#openMenu('root')});
      row('Désactivés', {checked: !this.#active, onClick: () => { this.#selectTrack(-1, true); this.#closeMenu(); }});
      this.#tracks.forEach((track, i) => row(track.label || `Piste ${i + 1}`, {checked: track === this.#active, onClick: () => { this.#selectTrack(i, true); this.#closeMenu(); }}));
    } else if (this.#panel === 'orient') {
      row('Orientation du plein écran', {header: true, onClick: () => this.#openMenu('root')});
      for (const mode of PlayerUI.ORIENTATIONS) {
        row(PlayerUI.ORIENTATION_LABELS[mode], {checked: mode === this.#orientation, onClick: () => { this.#setOrientation(mode); this.#closeMenu(); }});
      }
    } else if (this.#panel === 'quality') {
      row('Qualité', {header: true, onClick: () => this.#openMenu('root')});
      for (const variant of host.variants) {
        row(variant.label, {checked: variant.current, onClick: () => { host.switchQuality(variant); this.#closeMenu(); }});
      }
    } else if (this.#panel === 'sleep') {
      row("Minuterie d'arrêt", {header: true, onClick: () => this.#openMenu('root')});
      for (const choice of SleepTimer.CHOICES) {
        row(host.sleep.label(choice), {checked: choice === host.sleep.choice, onClick: () => { host.sleep.set(choice); this.#closeMenu(); }});
      }
    } else if (this.#panel === 'repeat') {
      row('Répétition', {header: true, onClick: () => this.#openMenu('root')});
      for (const mode of ['off', 'all', 'one']) {
        row(repeatLabel[mode], {checked: mode === host.repeat, onClick: () => { host.setRepeat(mode); this.#closeMenu(); }});
      }
    } else {
      const ic = (name) => icons[name] ?? '';
      row('Lecture automatique', {icon: ic('queue'), toggle: {on: host.autoNext}, onClick: () => { host.setAutoNext(!host.autoNext); this.#renderMenu(true); }});
      row('Lecture aléatoire', {icon: ic('shuffle'), toggle: {on: host.shuffle}, onClick: () => host.setShuffle(!host.shuffle)});
      row('Répétition', {icon: ic('repeat'), value: repeatLabel[host.repeat], onClick: () => this.#openMenu('repeat')});
      if (host.variants.length > 1) {                      // seulement s'il existe réellement d'autres résolutions de cette vidéo
        row('Qualité', {icon: ic('film'), value: host.variants.find((variant) => variant.current)?.label ?? '', onClick: () => this.#openMenu('quality')});
      }
      row('Vitesse de lecture', {icon: ic('gauge'), value: rateLabel(this.#settings.rate), onClick: () => this.#openMenu('speed')});
      row("Minuterie d'arrêt", {icon: ic('moon'), value: host.sleep.active ? host.sleep.short() : 'Désactivée', onClick: () => this.#openMenu('sleep')});
      if (this.#fullscreen) {                            // pas de sens hors plein écran : le navigateur n'autorise le verrouillage qu'en plein écran
        const label = PlayerUI.ORIENTATION_LABELS[this.#orientation];
        row('Orientation', {icon: ic('orientation'), value: this.#orientation === 'auto' ? `${label} (${this.#wantedOrientation() === 'portrait' ? 'portrait' : 'paysage'})` : label, onClick: () => this.#openMenu('orient')});
      }
      if (this.#tracks.length) row('Sous-titres', {icon: ic('captions'), value: this.#active?.label || 'Désactivés', onClick: () => this.#openMenu('subs')});
      row('Télécharger la vidéo', {icon: ic('download'), onClick: () => { this.#closeMenu(); this.download(); }});
    }
    this.#menu.replaceChildren(...rows);
    this.#fitMenu();
    (rows[focused] ?? rows[0])?.focus({preventScroll: true});
  }

  /** Le menu ne défile jamais : on resserre les lignes, puis on passe sur deux colonnes, jusqu'à ce que tout tienne dans la place disponible
      (petit lecteur, téléphone en paysage). Mesure : le contenu dépasse-t-il la hauteur visible du menu ? */
  #fitMenu() {
    const menu = this.#menu;
    for (const [columns, row] of PlayerUI.MENU_FIT) {
      menu.classList.toggle('cols', columns);
      if (row) menu.style.setProperty('--vp-row', `${row}px`); else menu.style.removeProperty?.('--vp-row');
      if (!(menu.scrollHeight > menu.clientHeight + 1)) return;
    }
  }

  /** Autre vidéo chargée dans le même lecteur (plein écran conservé) : sous-titres relus, menu fermé, barre affichée un instant. */
  reload() {
    this.#closeMenu();
    this.#tracks = [...(video.textTracks ?? [])];
    this.#active = null;
    this.#cap.replaceChildren();
    this.#lastSecond = -1;
    this.#loadedOnce = false;
    this.#hideError();
    this.#bindCaptions();
    this.#poke();
  }

  /* ----- vidéo illisible ----- */
  /** Format non pris en charge dès le départ, ou vidéo qui ne se décode pas : un écran explique le problème et propose quoi faire
      (sans cela, le lecteur resterait noir et muet). */
  #bindError() {
    video.addEventListener('loadedmetadata', () => { this.#loadedOnce = true; this.#hideError(); });
    video.addEventListener('error', () => {
      if (video.error?.code === 4 && !this.#loadedOnce) this.showError("Ce format vidéo n'est pas pris en charge par ce navigateur.");
    });
    $('vp-err').addEventListener('click', (e) => {
      const action = e.target.closest?.('[data-err]')?.dataset.err;
      if (action === 'retry') { this.#hideError(); video.load(); play(); }
      else if (action === 'download') this.download();
      else if (action === 'next') this.#host.next();
    });
  }

  showError(message) {
    $('vp-err-msg').textContent = message;
    $('vp-err').hidden = false;
    const next = $('vp-err').querySelector('[data-err="next"]');
    if (next) next.hidden = items.length < 2;            // « Vidéo suivante » n'a pas de sens pour une vidéo seule
    this.#box.classList.add('failed');
    this.#showUI();
  }

  #hideError() {
    $('vp-err').hidden = true;
    this.#box.classList.remove('failed');
  }

  /** Molette : sur le bouton de volume (toujours), et sur l'image en plein écran (hors plein écran, la molette fait défiler la page). */
  #bindWheel() {
    const change = (e) => {
      if (this.#locked) return;
      e.preventDefault();
      this.#settings.setVolume(this.#settings.volume + (e.deltaY < 0 ? PlayerUI.VOLUME_STEP : -PlayerUI.VOLUME_STEP));
      this.peekVolume();
    };
    $('vp-volbox')?.addEventListener('wheel', change, {passive: false});
    this.#box.addEventListener('wheel', (e) => { if (this.#fullscreen && e.target === video) change(e); }, {passive: false});
  }

  /* ----- sous-titres : dessinés par le script, au-dessus de la barre de commandes ----- */
  #bindCaptions() {
    for (const track of this.#tracks) track.addEventListener('cuechange', () => this.#renderCue());
    const wanted = this.#tracks.findIndex((t) => t.label === prefs.get('cc', '\u0000'));
    this.#selectTrack(wanted, false);                    // dernière langue choisie, sinon aucun sous-titre (comme YouTube)
  }

  /** `byUser` : choix de l'utilisateur (il est mémorisé et annoncé) ; sinon simple application de la préférence au chargement. */
  #selectTrack(index, byUser) {
    this.#tracks.forEach((track, i) => { track.mode = i === index ? 'hidden' : 'disabled'; });
    this.#active = this.#tracks[index] ?? null;
    this.#renderCue();
    this.#syncCaptionsButton();
    if (!byUser) return;
    if (!this.#menu.hidden) this.#renderMenu(true);
    prefs.set('cc', this.#active?.label ?? '');
    say(this.#active ? `Sous-titres : ${this.#active.label}` : 'Sous-titres désactivés');
  }

  /** Bouton « sous-titres » de la barre : caché si la vidéo n'a aucune piste, enfoncé tant qu'une piste est affichée. */
  #syncCaptionsButton() {
    const button = $('vp-cc');
    if (!button) return;
    button.hidden = !this.#tracks.length;
    button.setAttribute('aria-pressed', String(Boolean(this.#active)));
  }

  #renderCue() {
    const lines = [];
    for (const cue of this.#active?.activeCues ?? []) {
      const line = document.createElement('div');
      line.className = 'vp-cue';
      line.append(cue.getCueAsHTML());
      lines.push(line);
    }
    this.#cap.replaceChildren(...lines);
  }

  /* ----- orientation du plein écran ----- */
  /** Orientation à verrouiller : paysage ou portrait si choisi, sinon celle de la vidéo (largeur ≥ hauteur : paysage).
      Tant que la forme de la vidéo est inconnue (métadonnées pas encore lues), on part sur paysage. */
  #wantedOrientation() {
    if (this.#orientation !== 'auto') return this.#orientation;
    return video.videoWidth && video.videoHeight && video.videoHeight > video.videoWidth ? 'portrait' : 'landscape';
  }

  /** Verrouille l'orientation de l'écran (plein écran seulement ; l'API l'exige). `announce` : message si c'est impossible. */
  async #applyOrientation(announce = false) {
    if (!this.#fullscreen) return;
    if (!screen.orientation?.lock) { if (announce) say("Orientation non modifiable sur cet appareil."); return; }
    try {
      await screen.orientation.lock(this.#wantedOrientation());
    } catch {                                            // ordinateur, iPhone, navigateur sans verrouillage : on le dit, sans bloquer la lecture
      if (announce) say("Orientation non modifiable sur cet appareil.");
    }
  }

  #setOrientation(mode) {
    if (!PlayerUI.ORIENTATIONS.includes(mode)) return;
    this.#orientation = mode;
    prefs.set('orient', mode);
    this.#applyOrientation(true);
  }

  #bindOrientation() {
    const saved = prefs.get('orient', 'auto');
    this.#orientation = PlayerUI.ORIENTATIONS.includes(saved) ? saved : 'auto';
    video.addEventListener('loadedmetadata', () => { if (this.#orientation === 'auto') this.#applyOrientation(); });   // autre vidéo en plein écran : l'écran suit sa forme
    video.addEventListener('resize', () => { if (this.#orientation === 'auto') this.#applyOrientation(); });           // la forme de l'image a changé
  }

  /* ----- plein écran ----- */
  #bindScreen() {
    const sync = () => {
      const full = (document.fullscreenElement ?? document.webkitFullscreenElement) === this.#box;
      const button = $('vp-fs');
      setIcon(button, full ? 'shrink' : 'expand');
      for (const extra of this.#box.querySelectorAll('.vp-fs2')) setIcon(extra, full ? 'shrink' : 'expand');      // bouton en haut à droite
      button.setAttribute('aria-label', full ? 'Quitter le plein écran' : 'Plein écran');
      button.title = full ? 'Quitter le plein écran (F)' : 'Plein écran (F)';
      if (full) this.#applyOrientation(); else screen.orientation?.unlock?.();
      this.#fit();
      if (!this.#menu.hidden) this.#openMenu(this.#panel === 'orient' && !full ? 'root' : this.#panel);   // l'option d'orientation n'existe qu'en plein écran
      this.#poke();
    };
    document.addEventListener('fullscreenchange', sync);
    document.addEventListener('webkitfullscreenchange', sync);
  }
}
