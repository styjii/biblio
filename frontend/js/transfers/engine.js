/* Moteur d'envoi : file d'attente séquentielle, une requête POST en flux par fichier.
   Aucun accès au DOM : il tourne dans un SharedWorker (l'envoi survit alors à la navigation d'une page à l'autre)
   ou, si le navigateur n'en a pas, directement dans la page.
   `emit(vue)` est appelé à chaque changement (progression limitée à ~7 fois par seconde). */
class TransferEngine {
  static MAX_ROWS = 200;                        // lignes envoyées aux pages (les longues files sont résumées)
  static PROGRESS_DELAY = 150;                  // ms entre deux envois de progression
  static TICKET_MARGIN = 45_000;                // un jeton est renouvelé 45 s avant son expiration
  static CHECK_BATCH = 400;                     // fichiers par contrôle préalable (le serveur en accepte davantage)
  static HASH_MAX = 32 * 1024 * 1024;           // au-delà, pas de somme de contrôle SHA-256 (le fichier serait lu en entier en mémoire)

  /** Taille lisible : 1536 -> « 1.5 Ko ». */
  static fmtB(bytes) {
    const units = ['o', 'Ko', 'Mo', 'Go'];
    let i = 0;
    while (bytes >= 1024 && i < units.length - 1) { bytes /= 1024; i++; }
    return `${i ? bytes.toFixed(bytes >= 100 ? 0 : 1) : bytes} ${units[i]}`;
  }

  #emit;
  #items = [];                                  // {id, rel, dest, over, max, size, mtime, chk, st: wait|run|ok|skip|bad, loaded, msg}
  #files = new Map();                           // id -> File (libéré dès que l'élément est traité)
  #nextId = 1;
  #series = 0;                                  // numéro de la série d'envois en cours
  #cursor = 0;                                  // tout ce qui précède est déjà traité
  #running = false;
  #cancelled = false;
  #xhr = null;
  #note = '';
  #timer = 0;
  #ticket = null;
  #ticketAt = 0;
  #ticketTtl = 0;
  #dirty = false;                               // des fichiers attendent encore leur contrôle préalable

  constructor(emit) {
    this.#emit = emit;
  }

  /* ----- commandes ----- */
  add(list, rels, dest = '', over = false, max = 0, root = '') {
    if (!this.#running && this.#items.length) this.#reset();      // nouvelle série : on repart de zéro
    list.forEach((file, i) => {
      const id = this.#nextId++;
      this.#items.push({id, rel: rels[i], dest: dest || '', over: !!over, max: max || 0, root: root || '', size: file.size,
                        mtime: file.lastModified || 0, chk: false, st: 'wait', loaded: 0, msg: ''});
      this.#files.set(id, file);
    });
    this.#dirty = true;
    if (this.#running) return this.#push(true);
    this.#running = true;
    this.#cancelled = false;
    this.#note = '';
    this.#series++;
    this.#push(true);
    this.#process();
  }

  cancel() {
    if (!this.#running) return;
    this.#cancelled = true;
    this.#xhr?.abort();
  }

  clear() {
    if (this.#running) return;
    this.#reset();
    this.#push(true);
  }

  #reset() {
    this.#items = [];
    this.#files.clear();
    this.#note = '';
    this.#cursor = 0;
    this.#dirty = false;
  }

  /* ----- vue envoyée aux pages (sans les fichiers) ----- */
  view() {
    const items = this.#items;
    const counts = {total: 0, done: 0, ok: 0, skipped: 0, failed: 0, waiting: 0};
    const okDests = new Set();
    for (const it of items) {
      counts.total += it.size;
      switch (it.st) {
        case 'ok': counts.ok++; counts.done += it.size; okDests.add(it.dest); break;
        case 'skip': counts.skipped++; counts.done += it.size; break;
        case 'bad': counts.failed++; counts.done += it.size; break;
        case 'run': counts.done += it.loaded; break;
        default: counts.waiting++;
      }
    }
    const shown = this.#shownItems();
    return {
      run: this.#series, running: this.#running, finished: !this.#running && items.length > 0, note: this.#note,
      count: items.length, ...counts, okDests: [...okDests], more: items.length - shown.length,
      rows: shown.map(({id, rel, dest, st, size, loaded, msg, chk}) => ({
        id, name: rel, dest, st, size, msg, checking: st === 'wait' && !chk,
        pct: size ? Math.min(100, Math.floor(loaded * 100 / size)) : 100,
      })),
    };
  }

  /** Les longues files sont résumées : envoi en cours, échecs et refus d'abord, puis le début de la file et les derniers envoyés. */
  #shownItems() {
    const items = this.#items;
    const {MAX_ROWS} = TransferEngine;
    if (items.length <= MAX_ROWS) return items;
    const picked = new Set();
    const pick = (order, limit, wanted) => {
      for (const i of order) {
        if (picked.size >= limit) return;
        if (!picked.has(i) && wanted(items[i].st)) picked.add(i);
      }
    };
    const forward = [...items.keys()];
    pick(forward, MAX_ROWS, (st) => ['run', 'bad', 'skip'].includes(st));
    pick(forward, MAX_ROWS - 20, (st) => st === 'wait');
    pick(forward.reverse(), MAX_ROWS, (st) => st === 'ok');
    return items.filter((_, i) => picked.has(i));
  }

  #push(now = false) {
    if (now) {
      clearTimeout(this.#timer);
      this.#timer = 0;
      this.#emit(this.view());
    } else if (!this.#timer) {
      this.#timer = setTimeout(() => { this.#timer = 0; this.#emit(this.view()); }, TransferEngine.PROGRESS_DELAY);
    }
  }

  /* ----- jeton d'envoi (renouvelé tout seul, même si la page qui l'a demandé n'existe plus) ----- */
  #ticketValid() {
    return this.#ticket && Date.now() - this.#ticketAt < this.#ticketTtl - TransferEngine.TICKET_MARGIN;
  }

  async #fetchTicket() {
    const r = await fetch('/upload-auth', {method: 'POST', headers: {'X-Requested-With': 'biblio'}, credentials: 'same-origin'});
    const answer = await r.json();
    if (!answer.ok) {
      const error = new Error(answer.error || `Erreur ${r.status}`);
      error.locked = !!answer.locked;
      throw error;
    }
    this.#ticket = answer.ticket;
    this.#ticketTtl = (answer.ttl || 900) * 1000;
    this.#ticketAt = Date.now();
  }

  /* ----- déroulement ----- */
  async #process() {
    for (;;) {
      if (this.#cancelled) return this.#endRun('arrêté');
      const stopCheck = await this.#precheck();                   // toutes les vérifications AVANT le premier octet envoyé
      if (stopCheck !== undefined) return this.#endRun(stopCheck);
      if (this.#cancelled) return this.#endRun('arrêté');
      const item = this.#nextWaiting();
      if (!item) {
        if (this.#dirty) continue;                                // des fichiers ajoutés pendant le contrôle attendent le leur
        return this.#endRun('');
      }
      item.st = 'run';
      item.loaded = 0;
      item.msg = '';
      this.#push(true);
      const stopMessage = await this.#transfer(item);
      if (stopMessage !== undefined) return this.#endRun(stopMessage);
    }
  }

  /* ----- contrôle préalable : fichier source lisible, puis vérifications du serveur (nom, type, doublons, droits, espace disque…) ----- */
  /** Problème du fichier source (supprimé, illisible, modifié depuis sa sélection), ou '' s'il est utilisable. */
  async #sourceProblem(item) {
    const file = this.#files.get(item.id);
    if (!file) return 'fichier source introuvable';
    if (typeof file.slice !== 'function') return '';
    if (file.size !== item.size || (item.mtime && file.lastModified && file.lastModified !== item.mtime)) {
      return 'le fichier a été modifié depuis sa sélection : sélectionne-le à nouveau';
    }
    try {
      if (file.size) {                                            // lire le premier et le dernier octet suffit à détecter un fichier supprimé ou verrouillé
        await TransferEngine.#readBytes(file.slice(0, 1));
        await TransferEngine.#readBytes(file.slice(file.size - 1));
      }
    } catch (error) {
      return `fichier source illisible ou supprimé (${error?.name || 'erreur'})`;
    }
    return '';
  }

  /** Lit un bout de fichier. Navigateurs sans Blob.arrayBuffer (Safari < 14) : FileReader ; sans aucun des deux, la lecture est impossible
      à vérifier et le fichier est considéré comme lisible (le serveur et le navigateur échoueront alors tout seuls, proprement). */
  static #readBytes(blob) {
    if (typeof blob.arrayBuffer === 'function') return blob.arrayBuffer();
    if (typeof FileReader === 'undefined') return Promise.resolve();
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(reader.error || new Error('lecture impossible'));
      reader.readAsArrayBuffer(blob);
    });
  }

  /** Somme SHA-256 du fichier (pour que le serveur vérifie l'intégrité avant de le publier), ou '' si le navigateur ne peut pas la calculer. */
  async #sha256(file) {
    const subtle = globalThis.crypto?.subtle;
    if (!subtle || !file || typeof file.arrayBuffer !== 'function' || file.size > TransferEngine.HASH_MAX) return '';
    try {
      const digest = await subtle.digest('SHA-256', await file.arrayBuffer());
      return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
    } catch {
      return '';
    }
  }

  /** Contrôle tout ce qui attend encore : source lisible, puis verdict du serveur, lot par lot.
      Un fichier refusé n'est jamais envoyé. Renvoie un message pour arrêter la série, ou undefined. */
  async #precheck() {
    if (!this.#dirty) return undefined;
    this.#dirty = false;
    const pending = [];
    for (let i = this.#cursor; i < this.#items.length; i++) {
      const it = this.#items[i];
      if (it.st !== 'wait' || it.chk) continue;
      if (it.max && it.size > it.max) continue;                   // refusé plus loin, sans appel au serveur
      const problem = await this.#sourceProblem(it);
      if (problem) { this.#finish(it, 'bad', problem); continue; }
      pending.push(it);
      if (this.#cancelled) return undefined;
    }
    this.#push(true);
    const groups = new Map();
    for (const it of pending) {
      const key = `${it.dest}\u0000${it.over}\u0000${it.root}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(it);
    }
    for (const group of groups.values()) {
      for (let at = 0; at < group.length; at += TransferEngine.CHECK_BATCH) {
        if (this.#cancelled) return undefined;
        const stop = await this.#checkBatch(group.slice(at, at + TransferEngine.CHECK_BATCH));
        if (stop !== undefined) return stop;
      }
    }
    return undefined;
  }

  async #checkBatch(items) {
    const {dest, over, root} = items[0];
    const url = `/upload-check?d=${encodeURIComponent(dest)}${over ? '&o=1' : ''}${root ? `&r=${encodeURIComponent(root)}` : ''}`;
    const refuse = (list, msg) => { for (const it of list) this.#finish(it, 'bad', msg); this.#push(true); };
    let answer = null;
    for (let attempt = 0; attempt < 2 && !answer; attempt++) {
      try {
        if (!this.#ticketValid()) await this.#fetchTicket();
      } catch (err) {
        refuse(items, err.locked ? 'accès verrouillé' : (err.message || 'erreur'));
        return err.locked ? 'accès verrouillé : déverrouille puis recommence' : (err.message || 'erreur');
      }
      let response;
      try {
        response = await fetch(url, {
          method: 'POST', credentials: 'same-origin',
          headers: {'X-Requested-With': 'biblio', 'X-Upload-Ticket': this.#ticket, 'Content-Type': 'application/json'},
          body: JSON.stringify({files: items.map((it) => ({n: it.rel, s: it.size}))}),
        });
      } catch {
        refuse(items, 'échec réseau pendant la vérification');
        return 'connexion perdue';
      }
      let body = {};
      try { body = await response.json(); } catch { /* réponse vide ou illisible */ }
      if (body.code === 'ticket') {
        this.#ticket = null;
        if (attempt === 0) continue;                              // jeton expiré : un autre est demandé, la vérification est refaite
        refuse(items, 'session expirée');
        return "session d'envoi expirée";
      }
      answer = {status: response.status, body};
    }
    const {status, body} = answer;
    if (body.code === 'locked') {
      this.#ticket = null;
      refuse(items, 'accès verrouillé');
      return 'accès verrouillé : déverrouille puis recommence';
    }
    if (!body.ok || !Array.isArray(body.results)) {                // pas de verdict fiable : on n'envoie rien (jamais « dans le doute »)
      refuse(items, body.error || `vérification impossible (erreur ${status})`);
      return undefined;
    }
    items.forEach((it, i) => {
      const verdict = body.results.find((r) => r.i === i);
      if (verdict?.ok) it.chk = true;
      else if (verdict?.status === 409) this.#finish(it, 'skip', verdict.error || 'déjà présent');
      else this.#finish(it, 'bad', verdict?.error || 'vérification impossible');
    });
    this.#push(true);
    return undefined;
  }

  /** Prochain fichier à envoyer ; ceux qui dépassent la taille maximale sont refusés au passage. */
  #nextWaiting() {
    for (let i = this.#cursor; i < this.#items.length; i++) {
      const it = this.#items[i];
      if (it.st !== 'wait') { if (i === this.#cursor) this.#cursor++; continue; }
      if (!it.chk && !(it.max && it.size > it.max)) continue;       // jamais envoyé sans avoir passé le contrôle préalable
      if (it.max && it.size > it.max) {
        this.#finish(it, 'bad', `trop volumineux (max ${TransferEngine.fmtB(it.max)})`);
        continue;
      }
      return it;
    }
    return null;
  }

  #finish(item, st, msg = '') {
    item.st = st;
    item.msg = msg;
    this.#files.delete(item.id);
  }

  /** Envoie un fichier. Renvoie un message pour arrêter toute la série, ou undefined pour passer au suivant. */
  async #transfer(item) {
    try {
      if (!this.#ticketValid()) await this.#fetchTicket();
    } catch (err) {
      const message = err.locked ? 'accès verrouillé : déverrouille puis recommence' : (err.message || 'erreur');
      this.#finish(item, 'bad', err.locked ? 'accès verrouillé' : (err.message || 'erreur'));
      return message;
    }
    const problem = await this.#sourceProblem(item);                // la file peut être longue : le fichier a pu disparaître depuis le contrôle
    if (problem) { this.#finish(item, 'bad', problem); this.#push(true); return undefined; }
    item.sha = await this.#sha256(this.#files.get(item.id));
    for (let attempt = 0; attempt < 2; attempt++) {
      if (this.#cancelled) { this.#finish(item, 'skip', 'annulé'); return undefined; }
      let response;
      try {
        response = await this.#post(item);
      } catch (failure) {
        if (failure.aborted) { this.#finish(item, 'bad', 'arrêté'); this.#push(true); return undefined; }
        this.#finish(item, 'bad', 'échec réseau');
        return 'connexion perdue';
      }
      const {status, body} = response;
      if (status === 200 && body.ok) {
        this.#finish(item, 'ok');
        this.#ticketAt = Date.now();
      } else if (status === 409) {
        this.#finish(item, 'skip', body.error || 'déjà présent');
      } else if (body.code === 'locked') {
        this.#ticket = null;
        this.#finish(item, 'bad', 'accès verrouillé');
        return 'accès verrouillé : déverrouille puis recommence';
      } else if (body.code === 'ticket') {
        this.#ticket = null;
        if (attempt === 0) {                                       // jeton expiré : on en demande un autre et on renvoie le même fichier
          try { await this.#fetchTicket(); } catch (err) {
            this.#finish(item, 'bad', err.message || 'erreur');
            return err.message || 'erreur';
          }
          continue;
        }
        this.#finish(item, 'bad', 'session expirée');
        return "session d'envoi expirée";
      } else {
        this.#finish(item, 'bad', body.error || `erreur ${status}`);
      }
      break;
    }
    this.#push(true);
    return undefined;
  }

  /** Une requête POST en flux (le fichier n'est jamais chargé en mémoire) ; la progression met à jour `item.loaded`. */
  #post(item) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      this.#xhr = xhr;
      xhr.open('POST', `/upload?d=${encodeURIComponent(item.dest)}&n=${encodeURIComponent(item.rel)}${item.over ? '&o=1' : ''}${item.root ? `&r=${encodeURIComponent(item.root)}` : ''}`);
      xhr.setRequestHeader('X-Requested-With', 'biblio');
      xhr.setRequestHeader('X-Upload-Ticket', this.#ticket);
      xhr.setRequestHeader('Content-Type', 'application/octet-stream');
      if (item.sha) xhr.setRequestHeader('X-Upload-Sha256', item.sha);
      xhr.upload.onprogress = ({lengthComputable, loaded}) => {
        if (lengthComputable) { item.loaded = loaded; this.#push(); }
      };
      xhr.onload = () => {
        this.#xhr = null;
        let body = {};
        try { body = JSON.parse(xhr.responseText); } catch { /* réponse vide ou illisible */ }
        resolve({status: xhr.status, body});
      };
      xhr.onabort = () => { this.#xhr = null; reject({aborted: true}); };
      xhr.onerror = () => { this.#xhr = null; reject({network: true}); };
      xhr.send(this.#files.get(item.id));
    });
  }

  #endRun(message) {
    this.#running = false;
    this.#xhr = null;
    this.#note = message || '';
    for (const it of this.#items) {
      if (it.st === 'wait') { it.st = 'skip'; it.msg = message === 'arrêté' ? 'annulé' : 'non envoyé'; }
    }
    this.#files.clear();
    this.#push(true);
  }
}
