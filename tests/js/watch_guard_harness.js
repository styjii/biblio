// Exécute le script du lecteur vidéo (frontend/js/watch/*.js, concaténé comme le serveur le fait) avec une fausse page,
// un faux élément <video> relié à un faux réseau et une horloge simulée, puis affiche le résultat de chaque scénario en JSON.
const vm = require('vm'), fs = require('fs'), path = require('path');
const dir = path.join(__dirname, '..', '..', 'frontend', 'js', 'watch');
// même enveloppe que app/assets.py (asset(..., wrap=True))
const sleepCode = fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', 'js', 'sleep-timer.js'), 'utf8');   // window.SleepTimer
const code = sleepCode + '\n(() => {\n' + fs.readdirSync(dir).filter((f) => f.endsWith('.js')).sort().map((f) => fs.readFileSync(path.join(dir, f), 'utf8')).join('').replace('const player = new VideoPlayer();', 'const player = new VideoPlayer(); window.__player = player;') + '})();\n';   // __player : accès du test au lecteur

/** Page factice : horloge simulée, réseau coupé / rétabli à volonté, vidéo de 600 s. */
function makeWorld({shuffle = false, startPaused = false, fetch} = {}) {
  let now = 0;
  let timers = [];
  let seq = 0;
  const net = {up: true, loads: 0};
  const progressDone = [];                      // fichiers dont la position mémorisée a été effacée
  const listeners = (target) => {
    const map = {};
    target.addEventListener = (type, fn) => { (map[type] ??= []).push(fn); };
    target.emit = (type, ev = {}) => { for (const fn of [...(map[type] ?? [])]) fn({type, target, ...ev}); };
    // les écouteurs « once » (option {once: true}) sont retirés après usage par le script lui-même : on les simule
    const add = target.addEventListener;
    target.addEventListener = (type, fn, opts) => {
      if (opts?.once) { const wrapper = (e) => { map[type] = map[type].filter((f) => f !== wrapper); fn(e); }; add(type, wrapper); } else add(type, fn);
    };
  };
  const setTimeoutFake = (fn, ms = 0) => { const id = ++seq; timers.push({id, at: now + ms, fn}); return id; };
  const clearTimeoutFake = (id) => { timers = timers.filter((t) => t.id !== id); };
  const advance = (ms) => {
    const end = now + ms;
    for (;;) {
      const due = timers.filter((t) => t.at <= end).sort((a, b) => a.at - b.at || a.id - b.id)[0];
      if (!due) break;
      timers = timers.filter((t) => t !== due);
      now = Math.max(now, due.at);
      due.fn();
    }
    now = end;
  };

  const element = () => {
    const el = {textContent: '', innerHTML: '', value: '', checked: true, dataset: {}, style: {setProperty() {}},
      classList: {toggle() {}, add() {}, remove() {}, contains: () => false}, setAttribute() {}, blur() {}, focus() {},
      querySelector: () => null, querySelectorAll: () => [], append() {}, replaceChildren() {}, closest: () => null,
      getBoundingClientRect: () => ({left: 0, top: 0, width: 640, height: 360}), offsetWidth: 40, hidden: false};
    listeners(el);
    return el;
  };
  const elements = {};
  const video = element();
  Object.assign(video, {
    currentTime: 0, duration: NaN, paused: true, ended: false, seeking: false, readyState: 0, error: null,
    volume: 1, muted: false, playbackRate: 1, defaultPlaybackRate: 1, loop: false, autoplay: !startPaused, networkState: 0,
    play() {
      if (this.error) return Promise.reject(new Error('NotSupportedError'));   // lecteur en erreur : aucun événement, la promesse échoue
      this.paused = false;
      this.emit('play');
      if (this.readyState >= 3) this.emit('playing'); else this.emit('waiting');
      return Promise.resolve();
    },
    pause() { if (!this.paused) { this.paused = true; this.emit('pause'); } },
    load() {
      net.loads++;
      Object.assign(this, {error: null, currentTime: 0, duration: NaN, readyState: 0, paused: true, ended: false, networkState: 2});
      setTimeoutFake(() => {
        if (!net.up) { this.error = {code: 2}; this.networkState = 3; this.emit('error'); return; }
        Object.assign(this, {duration: 600, readyState: 4, networkState: 1});
        this.emit('loadedmetadata');
        this.emit('canplay');
        if (this.autoplay && this.paused) { this.paused = false; this.emit('play'); this.emit('playing'); }
      }, 50);
    },
  });
  Object.assign(video, {textTracks: [], buffered: {length: 0}, controls: true});
  video.parentElement = {offsetHeight: 225};
  elements.player = video;
  const doc = {visibilityState: 'visible', fullscreenElement: null, documentElement: {style: {setProperty() {}}},
    getElementById: (id) => (elements[id] ??= element()), querySelector: () => null, querySelectorAll: () => [], createElement: () => element()};
  listeners(doc);

  const win = {};
  listeners(win);
  const ctx = {
    window: win, document: doc, navigator: {onLine: true}, location: {href: '/watch?f=a.mp4', replace(url) { this.href = url; }}, innerWidth: 500, scrollX: 0, scrollY: 0, scrollTo() {},
    setTimeout: setTimeoutFake, clearTimeout: clearTimeoutFake, Date: {now: () => now}, JSON, Math, Number, Object, Array, Map, Promise, String, Set,
    localStorage: {getItem: () => null, setItem() {}, removeItem() {}}, sessionStorage: {getItem: () => null, setItem() {}},
    matchMedia: () => ({matches: false}), requestAnimationFrame: (fn) => setTimeoutFake(fn, 16), screen: {}, AbortController,
    fetch, Progress: {get: async () => null, save() {}, done(rel) { progressDone.push(rel); }, fmt: (s) => `${Math.floor(s)} s`},
  };
  ctx.addEventListener = win.addEventListener;      // le script écoute aussi bien `window.…` que les événements globaux
  win.WCFG = {key: 'k:a.mp4', folder: 'k:', index: 0, items: [{f: 'a.mp4', u: '/watch?f=a.mp4'}, {f: 'b.mp4', u: '/watch?f=b.mp4'}]};
  win.WICO = {};
  win.document = doc;
  win.navigator = ctx.navigator;
  Object.defineProperty(ctx, 'SleepTimer', {get: () => win.SleepTimer});      // « window.SleepTimer » est global dans un navigateur
  vm.createContext(ctx);
  ctx.window.emit = ctx.window.emit;                 // (le contexte `window` est l'objet `win` ; `online` y est émis)
  // le script lit window.WCFG / window.WICO et utilise les globales document, navigator, location, setTimeout…
  vm.runInContext(code, ctx);

  /** La vidéo avance de `sec` secondes de lecture (si elle lit réellement). */
  const play = (sec) => {
    for (let i = 0; i < sec; i++) {
      if (video.paused || video.readyState < 3 || video.ended) break;
      video.currentTime += 1;
      video.emit('timeupdate');
      advance(1000);
    }
  };
  const dropNetwork = () => {
    net.up = false;
    ctx.navigator.onLine = false;
    win.emit('offline');
  };
  const restoreNetwork = (event = true) => {
    net.up = true;
    ctx.navigator.onLine = true;
    if (event) win.emit('online');
  };
  /** Coupure réseau pendant la lecture : la mémoire tampon est vide, le lecteur attend des données. */
  const stall = () => { video.readyState = 1; video.emit('waiting'); };
  const settle = (ms) => advance(ms);
  return {video, net, ctx, win, doc, advance, play, dropNetwork, restoreNetwork, stall, settle, progressDone, msg: () => elements['vp-toast'].textContent};
}

/** Lecture démarrée normalement jusqu'à `at` secondes. */
function started(world, at = 120) {
  const {video} = world;
  video.load();
  world.advance(100);                  // métadonnées reçues, lecture lancée (autoplay)
  video.currentTime = 0;
  world.play(at);
  return world;
}

const out = {};

// 1. Coupure longue : trois rechargements ratés d'affilée, puis le réseau revient (événement « online » + retour sur la page)
{
  const w = started(makeWorld());
  w.dropNetwork();
  w.stall();
  w.advance(25000);                    // 20 s d'attente, puis les rechargements ratés
  w.advance(120000);                   // le Wi-Fi reste coupé deux minutes de plus
  const before = {error: !!w.video.error, paused: w.video.paused};
  w.restoreNetwork();
  w.doc.visibilityState = 'visible';
  w.doc.emit('visibilitychange');
  w.advance(1000);
  out.coupure_longue = {before, paused: w.video.paused, error: !!w.video.error, time: w.video.currentTime, playing: !w.video.paused && w.video.readyState >= 3};
}

// 2. Réseau rétabli sans aucun événement « online » (navigateur qui ne le signale pas) : la reprise doit venir toute seule
{
  const w = started(makeWorld());
  w.dropNetwork();
  w.stall();
  w.advance(25000);
  w.advance(60000);
  w.restoreNetwork(false);
  w.advance(20000);
  out.sans_evenement = {paused: w.video.paused, error: !!w.video.error, time: w.video.currentTime};
}

// 3. Connexion « morte » sans erreur (aucune donnée, aucun événement d'erreur) puis retour du réseau : reprise immédiate, sans attendre 20 s
{
  const w = started(makeWorld());
  w.dropNetwork();
  w.stall();
  w.advance(2000);
  w.restoreNetwork();
  w.advance(200);
  out.connexion_morte = {paused: w.video.paused, error: !!w.video.error, time: w.video.currentTime, ready: w.video.readyState >= 3};
}

// 4. Vidéo mise en pause par l'utilisateur avant la coupure : elle ne doit pas repartir toute seule
{
  const w = started(makeWorld());
  w.video.pause();
  w.video.error = {code: 2};
  w.video.emit('error');
  w.advance(5000);
  w.restoreNetwork();
  w.advance(1000);
  out.pause_respectee = {paused: w.video.paused, error: !!w.video.error, time: w.video.currentTime};
}

// 5 et 6 : voir plus bas (le contrôle de disponibilité qui précède l'ouverture d'une vidéo est asynchrone).

// 7. Erreur de décodage répétée en ligne (fichier abîmé) : on n'insiste pas à l'infini
{
  const w = started(makeWorld());
  const before = w.net.loads;
  const origLoad = w.video.load.bind(w.video);
  w.video.load = function () { origLoad(); };       // chaque rechargement réussit, puis la lecture échoue au même endroit
  for (let i = 0; i < 12; i++) {
    w.video.error = {code: 3};
    w.video.emit('error');
    w.advance(20000);
    w.video.emit('timeupdate');
  }
  out.fichier_abime = {loads: w.net.loads - before};
}

// 7b. Décodage impossible à une position précise (saut / reprise) mais possible un peu avant : la lecture repart 5 s plus tôt, sans boucle.
{
  const w = started(makeWorld(), 120);
  const before = w.net.loads;
  const origLoad = w.video.load.bind(w.video);
  w.video.load = function () { origLoad(); };
  w.video.error = {code: 3};
  w.video.emit('error');
  for (let i = 0; i < 6; i++) {
    w.advance(3000);
    if (w.video.currentTime >= 120) { w.video.error = {code: 3}; w.video.emit('error'); }      // la position 120 est « empoisonnée »
  }
  out.decodage_position_empoisonnee = {loads: w.net.loads - before, time: w.video.currentTime, paused: w.video.paused, error: !!w.video.error, forgotten: w.progressDone.length};
}

// 7c. Décodage impossible à plusieurs positions : repli jusqu'à 0:00 (position mémorisée effacée), la lecture y repart.
{
  const w = started(makeWorld(), 120);
  const origLoad = w.video.load.bind(w.video);
  w.video.load = function () { origLoad(); };
  w.video.error = {code: 3};
  w.video.emit('error');
  for (let i = 0; i < 8; i++) {
    w.advance(12000);                                                                           // (les délais entre essais s'allongent : 0, 2, 5, 10 s…)
    if (w.video.currentTime > 0) { w.video.error = {code: 3}; w.video.emit('error'); }         // tout échoue sauf le départ
  }
  out.decodage_repli_au_debut = {time: w.video.currentTime, paused: w.video.paused, error: !!w.video.error, forgotten: w.progressDone.length};
}

// 7d. Échec partout, même au début : on s'arrête (pas de boucle), la position mémorisée est effacée, un clic sur la vidéo réessaie depuis 0:00.
{
  const w = started(makeWorld(), 120);
  const before = w.net.loads;
  const origLoad = w.video.load.bind(w.video);
  w.video.load = function () { origLoad(); };
  w.video.error = {code: 3};
  w.video.emit('error');
  for (let i = 0; i < 12; i++) { w.advance(20000); w.video.error = {code: 3}; w.video.emit('error'); }
  const loadsAtStop = w.net.loads - before;
  w.video.error = {code: 3}; w.video.emit('error');          // une dernière erreur : l'abandon est déjà prononcé, le message s'affiche
  const msg = w.msg();
  w.advance(60000);
  out.decodage_impossible = {loads: loadsAtStop, loadsLater: w.net.loads - before, forgotten: w.progressDone.length, msg};
}

// 8. Page rouverte au premier plan alors que le lecteur est resté en erreur (réseau déjà revenu)
{
  const w = started(makeWorld());
  w.dropNetwork();
  w.stall();
  w.advance(300000);
  w.restoreNetwork(false);
  w.doc.visibilityState = 'visible';
  w.doc.emit('visibilitychange');
  w.advance(200);
  out.retour_sur_la_page = {paused: w.video.paused, error: !!w.video.error, time: w.video.currentTime};
}

// 9. Reprise lente (saut loin dans un gros fichier, disque ou liaison lents) : les données arrivent au compte-gouttes pendant 2 minutes.
//    La vidéo ne doit JAMAIS être rechargée (ce serait repartir de zéro, en boucle), même avec un retour du réseau ou de l'onglet.
{
  const w = started(makeWorld());
  const loads = w.net.loads;
  w.video.currentTime = 3123;
  w.video.readyState = 1;
  w.video.seeking = true;
  w.video.emit('seeking');
  w.video.emit('waiting');
  for (let i = 0; i < 24; i++) {
    w.advance(5000);
    w.video.emit('progress');
    if (i === 6) w.win.emit('online');                                      // changement de réseau pendant le chargement
    if (i === 12) { w.doc.emit('visibilitychange'); w.win.emit('pageshow'); }
  }
  const reloaded = w.net.loads - loads;
  w.video.seeking = false;
  w.video.readyState = 4;
  w.video.emit('seeked');
  w.video.emit('canplay');
  w.video.emit('playing');
  w.play(5);
  out.reprise_lente = {reloaded, paused: w.video.paused, time: w.video.currentTime};
}

// 10. Réseau qui change (événement « online ») pendant une lecture normale : aucun rechargement.
{
  const w = started(makeWorld());
  const loads = w.net.loads;
  w.win.emit('online');
  w.doc.emit('visibilitychange');
  w.win.emit('pageshow');
  w.play(10);
  out.online_en_lecture = {reloaded: w.net.loads - loads, paused: w.video.paused, time: w.video.currentTime};
}

// 11. Silence complet du flux pendant plus de 30 s (connexion morte) : là, et seulement là, la vidéo est rechargée.
{
  const w = started(makeWorld());
  const loads = w.net.loads;
  w.stall();
  w.advance(20000);
  const early = w.net.loads - loads;
  w.advance(15000);
  out.silence_complet = {early, reloaded: w.net.loads - loads, time: w.video.currentTime, paused: w.video.paused};
}

// 12. Choix de la résolution : seulement avec de vraies versions du fichier ; même position, même état lecture / pause.
(async () => {
  const flush = async (turns = 6) => { for (let i = 0; i < turns; i++) await Promise.resolve(); };
  // 5. Fin de vidéo hors connexion : la suivante n'est ouverte qu'au retour du réseau
  {
    const w = started(makeWorld());
    w.dropNetwork();
    w.video.currentTime = 599.9;
    w.video.ended = true;
    w.video.paused = true;
    w.video.emit('ended');
    await flush(20);
    const during = w.ctx.location.href;
    w.restoreNetwork();
    out.suivante_hors_connexion = {during, after: w.ctx.location.href};
  }

  // 6. Fin de vidéo avec réseau : la suivante s'ouvre aussitôt
  {
    const w = started(makeWorld());
    w.video.currentTime = 599.9;
    w.video.ended = true;
    w.video.paused = true;
    w.video.emit('ended');
    await flush(20);
    out.suivante_en_ligne = {href: w.ctx.location.href};
  }

  const versions = () => [
    {f: 'a.mp4', q: 'a.mp4', w: 1920, h: 1080, tier: 1080, label: '1080p (Full HD)', current: true},
    {f: 'a_360p.mp4', q: 'a_360p.mp4', w: 640, h: 360, tier: 360, label: '360p', current: false},
  ];
  const calls = [];
  const w = started(makeWorld({fetch: async (url) => { calls.push(url); return {ok: true, json: async () => ({variants: versions()})}; }}), 120);
  await flush();
  const player = w.win.__player;
  const metadata = () => { Object.assign(w.video, {duration: 600, readyState: 4}); w.video.emit('loadedmetadata'); };
  let source = '';                                                         // comme un navigateur : changer `src` remet tout à zéro (durée inconnue, rien de prêt, position 0)
  Object.defineProperty(w.video, 'src', {get: () => source, set: (value) => { source = value; Object.assign(w.video, {readyState: 0, duration: NaN, currentTime: 0}); }, configurable: true});
  out.qualite_chargee = {appels: calls, libelles: player.variants.map((v) => v.label), courante: player.variants.map((v) => v.current)};

  w.video.currentTime = 120;
  const loads = w.net.loads;
  const choice = player.variants[1];
  out.qualite_changement = {changed: player.switchQuality(choice), src: w.video.src, autoplay: w.video.autoplay, rechargeEnPlace: w.net.loads - loads};
  const avantMetadonnees = w.video.currentTime;
  metadata();
  out.qualite_position = {avantMetadonnees, time: w.video.currentTime, paused: w.video.paused, courante: player.variants.map((v) => v.current), message: w.msg()};
  out.qualite_meme_choix = player.switchQuality(choice);                   // déjà la version affichée : rien ne change
  out.qualite_inconnue = player.switchQuality({f: 'x.mp4', q: 'x.mp4', current: false});   // pas une version annoncée par le serveur

  w.video.currentTime = 200; w.video.pause();                              // en pause : on y reste
  player.switchQuality(player.variants[0]);
  const pauseState = {autoplay: w.video.autoplay, src: w.video.src};
  metadata();
  out.qualite_en_pause = {...pauseState, time: w.video.currentTime, paused: w.video.paused};

  const seule = started(makeWorld({fetch: async () => ({ok: true, json: async () => ({variants: versions().slice(0, 1)})})}), 10);   // une seule version : aucun choix
  await flush();
  const panne = started(makeWorld({fetch: async () => { throw new Error('réseau coupé'); }}), 10);
  await flush();
  const erreur = started(makeWorld({fetch: async () => ({ok: false, json: async () => ({})})}), 10);
  await flush();
  out.qualite_sans_choix = {seule: seule.win.__player.variants.length, panne: panne.win.__player.variants.length, erreur: erreur.win.__player.variants.length,
    sansFetch: started(makeWorld(), 10).win.__player.variants.length};
  console.log(JSON.stringify(out));
})();
