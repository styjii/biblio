// Exécute frontend/js/transfers/engine.js avec un faux XMLHttpRequest / fetch et affiche le résultat de chaque scénario en JSON.
const vm = require('vm'), fs = require('fs'), path = require('path');
const code = fs.readFileSync(path.join(__dirname, '..', '..', 'frontend', 'js', 'transfers', 'engine.js'), 'utf8');
const tick = (ms) => new Promise(r => setTimeout(r, ms || 5));

function makeEngine(respond, opts) {
  opts = opts || {};
  const calls = {uploads: [], tickets: 0, checks: []};
  class XHR {
    constructor() { this.upload = {}; this.h = {}; }
    open(m, u) { this.url = u; }
    setRequestHeader(k, v) { this.h[k] = v; }
    send(body) {
      this.body = body;
      calls.uploads.push({url: this.url, ticket: this.h['X-Upload-Ticket'], sha: this.h['X-Upload-Sha256'], checksBefore: calls.checks.length});
      if (opts.hang) { this.hung = true; return; }
      setTimeout(() => {
        const r = respond(this.url, this.h, calls.uploads.length);
        if (r.error) return this.onerror();
        this.status = r.status || 200; this.responseText = JSON.stringify(r.json || {ok: true});
        if (this.upload.onprogress) this.upload.onprogress({lengthComputable: true, loaded: body.size});
        this.onload();
      }, 1);
    }
    abort() { setTimeout(() => this.onabort && this.onabort(), 1); }
  }
  const views = [];
  const ctx = {XMLHttpRequest: XHR, crypto: opts.crypto, setTimeout, clearTimeout, Promise, encodeURIComponent, Date, JSON, Object, Math,
    fetch: (url, init) => {
      if (String(url).startsWith('/upload-check')) {               // contrôle préalable : par défaut, tout est accepté
        const files = JSON.parse(init.body).files;
        calls.checks.push({url, files, ticket: init.headers['X-Upload-Ticket']});
        const answer = opts.check ? opts.check(url, files, calls.checks.length) : {status: 200, json: {ok: true, results: files.map((_, i) => ({i, ok: true}))}};
        if (answer.error) return Promise.reject(new Error('réseau'));
        return Promise.resolve({status: answer.status || 200, json: () => Promise.resolve(answer.json)});
      }
      calls.tickets++; return Promise.resolve({status: 200, json: () => Promise.resolve(opts.auth ? opts.auth(calls.tickets) : {ok: true, ticket: `t${calls.tickets}`, ttl: 900})});
    }};
  vm.createContext(ctx);
  vm.runInContext(`${code}\nthis.TransferEngine = TransferEngine;`, ctx);
  const engine = new ctx.TransferEngine(v => views.push(v));
  return {engine, calls, views};
}
const files = (n, size) => Array.from({length: n}, (_, i) => ({size: size || 10, name: `f${i}`}));
const names = n => Array.from({length: n}, (_, i) => `f${i}.bin`);
async function waitDone(e, ms) { for (let i = 0; i < (ms || 400); i++) { if (!e.engine.view().running) return; await tick(); } }
const out = {};

(async () => {
  // 1) envoi simple, un seul jeton pour toute la série
  let e = makeEngine(() => ({}));
  e.engine.add(files(3), names(3), 'dossier/sous', true, 0); await waitDone(e);
  let v = e.engine.view();
  out.simple = {ok: v.ok, failed: v.failed, finished: v.finished, tickets: e.calls.tickets, urls: e.calls.uploads.map(u => u.url), okDests: v.okDests};

  // 2) « déjà présent » (409) -> ignoré, la série continue
  e = makeEngine((u, h, n) => n === 2 ? {status: 409, json: {ok: false, error: 'existe déjà'}} : {});
  e.engine.add(files(3), names(3), '', false, 0); await waitDone(e); v = e.engine.view();
  out.deja = {ok: v.ok, skipped: v.skipped, msg: v.rows[1].msg};

  // 3) jeton expiré : un nouveau jeton est demandé et le même fichier est renvoyé
  e = makeEngine((u, h, n) => n === 1 ? {status: 403, json: {ok: false, code: 'ticket'}} : {});
  e.engine.add(files(1), names(1), '', false, 0); await waitDone(e); v = e.engine.view();
  out.jeton = {ok: v.ok, failed: v.failed, tickets: e.calls.tickets, uploads: e.calls.uploads.length, tokens: e.calls.uploads.map(u => u.ticket)};

  // 4) accès verrouillé : arrêt de la série, le reste est « non envoyé »
  e = makeEngine((u, h, n) => n === 2 ? {status: 403, json: {ok: false, code: 'locked'}} : {});
  e.engine.add(files(4), names(4), '', false, 0); await waitDone(e); v = e.engine.view();
  out.verrou = {ok: v.ok, failed: v.failed, skipped: v.skipped, uploads: e.calls.uploads.length, note: v.note, running: v.running};

  // 5) fichier trop volumineux : refusé sans être envoyé
  e = makeEngine(() => ({}));
  e.engine.add([{size: 50}, {size: 5}], ['gros.bin', 'petit.bin'], '', false, 10); await waitDone(e); v = e.engine.view();
  out.taille = {ok: v.ok, failed: v.failed, uploads: e.calls.uploads.length, msg: v.rows[0].msg};

  // 6) coupure réseau : arrêt de la série
  e = makeEngine((u, h, n) => n === 2 ? {error: true} : {});
  e.engine.add(files(4), names(4), '', false, 0); await waitDone(e); v = e.engine.view();
  out.reseau = {ok: v.ok, failed: v.failed, skipped: v.skipped, note: v.note};

  // 7) arrêt demandé pendant un envoi
  e = makeEngine(() => ({}), {hang: true});
  e.engine.add(files(3), names(3), '', false, 0); await tick(10); e.engine.cancel(); await waitDone(e); v = e.engine.view();
  out.arret = {running: v.running, note: v.note, ok: v.ok, failed: v.failed, skipped: v.skipped, msgs: v.rows.map(r => r.msg)};

  // 8) ajout pendant l'envoi (même série) puis nouvelle série après la fin
  e = makeEngine(() => ({}));
  e.engine.add(files(2), names(2), 'a', false, 0); e.engine.add(files(2), names(2), 'b', false, 0); await waitDone(e); v = e.engine.view();
  const first = {count: v.count, ok: v.ok, dests: v.okDests.sort(), run: v.run};
  e.engine.add(files(1), names(1), 'c', false, 0); await waitDone(e); v = e.engine.view();
  out.series = {first, second: {count: v.count, ok: v.ok, dests: v.okDests, run: v.run}};

  // 9) « Terminer » vide l'état, sauf pendant un envoi
  e.engine.clear(); out.clear = {count: e.engine.view().count};

  // 10) longue file : la vue reste bornée
  e = makeEngine(() => ({}), {hang: true});
  e.engine.add(files(1000), names(1000), '', false, 0); await tick(5); v = e.engine.view();
  out.longue = {count: v.count, rows: v.rows.length, more: v.more, waiting: v.waiting, firstRowRunning: v.rows[0].st};

  // 11) contrôle préalable : les fichiers refusés ne sont JAMAIS envoyés, et le contrôle précède le premier envoi
  e = makeEngine(() => ({}), {check: (u, f) => ({json: {ok: true, results: [{i: 0, ok: true}, {i: 1, ok: false, status: 409, error: 'Déjà présent'},
    {i: 2, ok: false, status: 507, error: 'Espace disque insuffisant'}, {i: 3, ok: true}]}})});
  e.engine.add(files(4), names(4), 'd', false, 0); await waitDone(e); v = e.engine.view();
  out.precheck = {ok: v.ok, skipped: v.skipped, failed: v.failed, uploads: e.calls.uploads.map(u => u.url), checks: e.calls.checks.length,
    checksBeforeFirstUpload: e.calls.uploads[0].checksBefore, msgs: v.rows.map(r => r.msg), checkUrl: e.calls.checks[0].url};

  // 12) fichier source supprimé / illisible : refusé avant tout envoi, jamais proposé au serveur
  const gone = {size: 10, slice: () => ({arrayBuffer: () => Promise.reject(Object.assign(new Error('x'), {name: 'NotFoundError'}))})};
  const fine = {size: 10, slice: () => ({arrayBuffer: () => Promise.resolve(new ArrayBuffer(1))})};
  e = makeEngine(() => ({}));
  e.engine.add([gone, fine], ['perdu.bin', 'bon.bin'], '', false, 0); await waitDone(e); v = e.engine.view();
  out.source = {ok: v.ok, failed: v.failed, uploads: e.calls.uploads.length, sent: e.calls.checks.map(c => c.files.map(f => f.n)), msg: v.rows[0].msg};

  // 13) fichier modifié entre la sélection et l'envoi
  e = makeEngine(() => ({}));
  const changed = {size: 10, lastModified: 1, slice: () => ({arrayBuffer: () => Promise.resolve(new ArrayBuffer(1))})};
  e.engine.add([changed], ['m.bin'], '', false, 0); changed.size = 11; await waitDone(e); v = e.engine.view();
  out.modifie = {failed: v.failed, uploads: e.calls.uploads.length, msg: v.rows[0].msg};

  // 14) le contrôle préalable est injoignable : rien n'est envoyé (pas d'envoi « dans le doute »)
  e = makeEngine(() => ({}), {check: () => ({error: true})});
  e.engine.add(files(3), names(3), '', false, 0); await waitDone(e); v = e.engine.view();
  out.controleReseau = {uploads: e.calls.uploads.length, failed: v.failed, skipped: v.skipped, note: v.note};
  e = makeEngine(() => ({}), {check: () => ({status: 500, json: {ok: false, error: 'Erreur interne'}})});
  e.engine.add(files(2), names(2), '', false, 0); await waitDone(e); v = e.engine.view();
  out.controleErreur = {uploads: e.calls.uploads.length, failed: v.failed, msg: v.rows[0].msg};
  e = makeEngine(() => ({}), {check: () => ({status: 403, json: {ok: false, code: 'locked', error: 'Accès verrouillé'}})});
  e.engine.add(files(2), names(2), '', false, 0); await waitDone(e); v = e.engine.view();
  out.controleVerrou = {uploads: e.calls.uploads.length, note: v.note, failed: v.failed, skipped: v.skipped};

  // 15) un jeton expiré pendant le contrôle est renouvelé, le contrôle est refait
  e = makeEngine(() => ({}), {check: (u, f, n) => n === 1 ? {status: 403, json: {ok: false, code: 'ticket'}} : {json: {ok: true, results: f.map((_, i) => ({i, ok: true}))}}});
  e.engine.add(files(1), names(1), '', false, 0); await waitDone(e); v = e.engine.view();
  out.controleJeton = {ok: v.ok, checks: e.calls.checks.length, tickets: e.calls.tickets, checkTokens: e.calls.checks.map(c => c.ticket)};

  // 16) somme de contrôle SHA-256 transmise quand le navigateur sait la calculer
  const bytes = Buffer.from('bonjour');
  const withData = {size: bytes.length, arrayBuffer: () => Promise.resolve(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length))};
  e = makeEngine(() => ({}), {crypto: require('crypto').webcrypto});
  e.engine.add([withData], ['h.txt'], '', false, 0); await waitDone(e);
  out.sha = {sent: e.calls.uploads[0].sha, expected: require('crypto').createHash('sha256').update(bytes).digest('hex')};

  // 17) fichiers ajoutés pendant l'envoi : eux aussi sont contrôlés avant d'être envoyés
  e = makeEngine(() => ({}));
  e.engine.add(files(2), names(2), 'a', false, 0); e.engine.add(files(2), names(2), 'b', false, 0); await waitDone(e); v = e.engine.view();
  out.ajouts = {ok: v.ok, checks: e.calls.checks.map(c => c.url), uploads: e.calls.uploads.length};
  console.log(JSON.stringify(out));
})();
