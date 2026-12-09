
/** Troisième façon d'envoyer : glisser-déposer des fichiers (ou des dossiers) dans la feuille d'envoi.
    Contrairement aux deux autres options, rien ne part tout de suite : les fichiers forment une SÉLECTION, affichée dans la feuille,
    où chacun peut être retiré. Chaque fichier y est contrôlé AVANT tout transfert, avec les mêmes vérifications que l'envoi lui-même :
    le serveur (POST /upload-check : nom, type, taille, doublons, droits, espace disque, envois en cours) et la lisibilité de la source.
    « Envoyer » confie ensuite les fichiers prêts à Transfers, qui affiche la progression et les erreurs de chaque fichier
    dans le panneau des envois et refait le contrôle préalable avant le premier octet. */
class DropStage {
  static MAX_FILES = 2000;          // fichiers gardés dans la sélection
  static MAX_ROWS = 200;            // lignes dessinées (les fichiers refusés passent en tête au-delà)
  static CHECK_BATCH = 400;         // fichiers par contrôle préalable (le serveur en accepte davantage)
  static DEBOUNCE = 200;            // ms : un clic sur « retirer » suivi d'un autre ne lance qu'un seul contrôle

  #sheet;
  #onLocked;
  #entries = [];                    // {id, file, rel, state: check|ok|skip|bad, msg}
  #nextId = 1;
  #seq = 0;                         // numéro du contrôle en cours : un résultat périmé est ignoré
  #timer = 0;
  #ticket = '';
  #ticketUntil = 0;
  #note = '';                       // information sur la dernière opération (sélection tronquée, doublon ignoré…)
  #retry = false;                   // le dernier contrôle n'a pas pu aboutir (réseau) : « Revérifier » est proposé

  constructor(sheet, onLocked) {
    this.#sheet = sheet;
    this.#onLocked = onLocked;
    const zone = $('up-drop');
    zone.addEventListener('click', () => $('up-in-drop').click());
    zone.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      e.preventDefault();
      $('up-in-drop').click();
    });
    $('up-in-drop').addEventListener('change', ({target}) => {
      const files = [...target.files];
      target.value = '';
      this.#add(files.map((file) => ({file, rel: file.name})));
    });
    $('upover').addEventListener('change', () => this.#revalidate());      // « Remplacer » change le verdict des fichiers déjà présents
    $('up-stage-go').addEventListener('click', () => this.#send());
    $('up-stage-clear').addEventListener('click', () => { this.#entries = []; this.#note = ''; this.#revalidate(); zone.focus(); });
    $('up-stage-retry').addEventListener('click', () => this.#revalidate());
    $('up-stage-list').addEventListener('click', (e) => {
      const button = e.target.closest('.rm');
      if (button) this.#remove(Number(button.closest('.stg').dataset.id));
    });
    this.#listenDrag(zone);
  }

  /** La feuille d'envoi est ouverte sur le choix des fichiers (sinon, un fichier lâché sur la page garde son comportement habituel). */
  #ready() { return !$('updlg').hidden && !$('uppick').hidden; }

  /** Nouvelle ouverture de la feuille : on repart d'une sélection vide. */
  reset() {
    this.#seq += 1;
    clearTimeout(this.#timer);
    this.#entries = [];
    this.#note = '';
    this.#retry = false;
    $('up-in-drop').value = '';
    this.#clearDrag();
    this.#render();
  }

  /* ----- glisser-déposer ----- */
  #clearDrag() {
    $('up-drop').classList.remove('over');
    $('updlg').classList.remove('dragging');
  }

  #listenDrag(zone) {
    const hasFiles = (e) => [...(e.dataTransfer?.types ?? [])].includes('Files');
    // Sur toute la page : lâcher un fichier à côté de la zone ne doit pas ouvrir ce fichier à la place de la bibliothèque.
    window.addEventListener('dragover', (e) => {
      if (!this.#ready() || !hasFiles(e)) return;
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
      $('updlg').classList.add('dragging');
      zone.classList.toggle('over', !!e.target.closest?.('#up-drop'));
    });
    window.addEventListener('dragleave', (e) => { if (!e.relatedTarget) this.#clearDrag(); });
    window.addEventListener('dragend', () => this.#clearDrag());
    window.addEventListener('drop', (e) => {
      if (!this.#ready() || !hasFiles(e)) return;
      e.preventDefault();
      this.#clearDrag();
      this.#drop(e.dataTransfer);
    });
  }

  /** Les éléments déposés ne sont lisibles que pendant l'événement : tout est capturé tout de suite, la lecture des dossiers vient après. */
  async #drop(transfer) {
    const entries = [...(transfer.items ?? [])]
      .filter((item) => item.kind === 'file')
      .map((item) => (typeof item.webkitGetAsEntry === 'function' ? item.webkitGetAsEntry() : null));
    const files = [...transfer.files];
    if (!entries.length || entries.some((entry) => !entry)) {            // navigateur sans lecture des dossiers : les fichiers seuls
      this.#add(files.map((file) => ({file, rel: file.name})));
      return;
    }
    const {found, truncated} = await this.#readEntries(entries);
    this.#add(found, truncated);
  }

  async #readEntries(entries) {
    const found = [];
    const state = {count: 0, truncated: false};
    for (const entry of entries) await this.#walk(entry, found, state);
    found.sort((a, b) => a.rel.localeCompare(b.rel, undefined, {numeric: true}));        // ordre stable, quel que soit celui du système de fichiers
    return {found, truncated: state.truncated};
  }

  async #walk(entry, out, state) {
    if (state.count >= DropStage.MAX_FILES) { state.truncated = true; return; }
    const rel = entry.fullPath.replace(/^\/+/, '') || entry.name;
    try {
      if (entry.isFile) {
        state.count += 1;
        out.push({file: await new Promise((resolve, reject) => entry.file(resolve, reject)), rel});
      } else if (entry.isDirectory) {
        const reader = entry.createReader();
        for (;;) {                                                       // readEntries rend les éléments par paquets : on boucle jusqu'au paquet vide
          const batch = await new Promise((resolve, reject) => reader.readEntries(resolve, reject));
          if (!batch.length) break;
          for (const child of batch) await this.#walk(child, out, state);
        }
      }
    } catch {
      out.push({file: null, rel, error: 'fichier illisible (supprimé, verrouillé ou droits insuffisants)'});
    }
  }

  /* ----- la sélection ----- */
  #add(found, truncated = false) {
    const limit = `Sélection limitée à ${DropStage.MAX_FILES} fichiers : le reste a été ignoré.`;
    this.#note = truncated ? limit : '';
    const known = new Set(this.#entries.map((e) => this.#key(e)));
    let added = 0;
    let ignored = 0;
    for (const item of found) {
      if (this.#entries.length >= DropStage.MAX_FILES) { this.#note = limit; break; }
      const entry = {id: this.#nextId++, file: item.file, rel: item.rel, state: item.error ? 'bad' : 'check', msg: item.error || ''};
      if (known.has(this.#key(entry))) { ignored += 1; continue; }       // exactement le même fichier, déjà dans la sélection
      known.add(this.#key(entry));
      this.#entries.push(entry);
      added += 1;
    }
    if (ignored && !this.#note) this.#note = ignored > 1 ? `${ignored} fichiers étaient déjà dans la sélection.` : 'Ce fichier était déjà dans la sélection.';
    if (!added && !this.#note) return;
    this.#revalidate();
  }

  #key(e) { return `${e.rel}\u0000${e.file?.size ?? -1}\u0000${e.file?.lastModified ?? 0}`; }

  #remove(id) {
    const at = this.#entries.findIndex((e) => e.id === id);
    if (at < 0) return;
    this.#entries.splice(at, 1);
    this.#note = '';
    this.#revalidate();
    // le focus reste dans la liste (clavier, lecteur d'écran) : sur la ligne qui prend la place, sinon sur la zone de dépôt
    const buttons = $('up-stage-list').querySelectorAll('.rm');
    (buttons[Math.min(at, buttons.length - 1)] ?? $('up-drop')).focus();
  }

  /** Nouveau contrôle de toute la sélection (les doublons et l'espace disque se jugent sur l'ensemble). Différé : les retraits rapprochés n'en font qu'un. */
  #revalidate() {
    this.#seq += 1;
    clearTimeout(this.#timer);
    this.#retry = false;
    for (const e of this.#entries) if (e.file) { e.state = 'check'; e.msg = ''; }
    this.#render();
    if (!this.#entries.some((e) => e.state === 'check')) return;
    const seq = this.#seq;
    this.#timer = setTimeout(() => this.#validate(seq), DropStage.DEBOUNCE);
  }

  async #validate(seq) {
    const over = $('upover').checked;
    for (const e of this.#entries) {                                      // 1. le fichier source est-il toujours là, lisible, inchangé ?
      if (e.state !== 'check') continue;
      const problem = await DropStage.sourceProblem(e.file);
      if (seq !== this.#seq) return;
      if (problem) { e.state = 'bad'; e.msg = problem; }
    }
    this.#render();
    const todo = this.#entries.filter((e) => e.state === 'check');
    for (let at = 0; at < todo.length; at += DropStage.CHECK_BATCH) {     // 2. les vérifications du serveur, lot par lot
      const chunk = todo.slice(at, at + DropStage.CHECK_BATCH);
      let answer;
      try {
        answer = await this.#check(chunk, over);
      } catch (error) {
        if (seq !== this.#seq) return;
        if (error.locked) { cfg.unlocked = false; this.#onLocked(); return; }
        for (const e of todo.slice(at)) { e.state = 'bad'; e.msg = `Vérification impossible : ${error.message || 'erreur réseau'}`; }
        this.#retry = true;
        this.#render();
        return;
      }
      if (seq !== this.#seq) return;
      const {status, body} = answer;
      if (!body.ok || !Array.isArray(body.results)) {                     // pas de verdict fiable : rien ne sera envoyé
        for (const e of chunk) { e.state = 'bad'; e.msg = body.error || `Vérification impossible (erreur ${status})`; }
        this.#retry = true;
      } else {
        chunk.forEach((e, i) => {
          const verdict = body.results.find((r) => r.i === i);
          if (verdict?.ok) { e.state = 'ok'; e.msg = ''; }
          else { e.state = verdict?.status === 409 ? 'skip' : 'bad'; e.msg = verdict?.error || 'Vérification impossible'; }
        });
      }
      this.#render();
    }
  }

  /* ----- contrôle côté serveur : le même que celui du moteur d'envoi (POST /upload-check) ----- */
  async #getTicket() {
    if (this.#ticket && Date.now() < this.#ticketUntil) return this.#ticket;
    let answer;
    try {
      const response = await fetch('/upload-auth', {method: 'POST', credentials: 'same-origin', headers: {'X-Requested-With': 'biblio'}});
      answer = await response.json();
    } catch {
      throw new Error('serveur injoignable');
    }
    if (!answer.ok) throw Object.assign(new Error(answer.error || 'envoi indisponible'), {locked: !!answer.locked});
    this.#ticket = answer.ticket;
    this.#ticketUntil = Date.now() + Math.max(10, (answer.ttl || 900) - 45) * 1000;   // renouvelé 45 s avant l'expiration, comme le moteur d'envoi
    return this.#ticket;
  }

  async #check(items, over) {
    const url = `/upload-check?d=${encodeURIComponent(cfg.folder || '')}${over ? '&o=1' : ''}${window.FLROOT ? `&r=${encodeURIComponent(window.FLROOT)}` : ''}`;
    for (let attempt = 0; attempt < 2; attempt++) {
      const ticket = await this.#getTicket();
      let response;
      try {
        response = await fetch(url, {
          method: 'POST', credentials: 'same-origin',
          headers: {'X-Requested-With': 'biblio', 'X-Upload-Ticket': ticket, 'Content-Type': 'application/json'},
          body: JSON.stringify({files: items.map((e) => ({n: e.rel, s: e.file.size}))}),
        });
      } catch {
        throw new Error('serveur injoignable');
      }
      const body = await response.json().catch(() => ({}));
      if (body.code === 'ticket' && attempt === 0) { this.#ticket = ''; continue; }   // jeton expiré : un autre est demandé
      if (body.code === 'locked') throw Object.assign(new Error('accès verrouillé'), {locked: true});
      return {status: response.status, body};
    }
    throw new Error("session d'envoi expirée");
  }

  /** Problème du fichier source (supprimé, illisible, verrouillé), ou '' s'il est utilisable. Lire le premier et le dernier octet suffit. */
  static async sourceProblem(file) {
    if (!file) return 'fichier source introuvable';
    try {
      if (file.size) {
        await DropStage.readBytes(file.slice(0, 1));
        await DropStage.readBytes(file.slice(file.size - 1));
      }
    } catch (error) {
      return `fichier source illisible ou supprimé (${error?.name || 'erreur'})`;
    }
    return '';
  }

  static readBytes(blob) {
    if (typeof blob.arrayBuffer === 'function') return blob.arrayBuffer();
    if (typeof FileReader === 'undefined') return Promise.resolve();      // navigateur trop ancien pour le vérifier : le moteur d'envoi s'en chargera
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(reader.error || new Error('lecture impossible'));
      reader.readAsArrayBuffer(blob);
    });
  }

  /* ----- envoi : seuls les fichiers qui ont passé tous les contrôles partent ----- */
  #send() {
    if (this.#entries.some((e) => e.state === 'check')) return;
    const ready = this.#entries.filter((e) => e.state === 'ok');
    if (!ready.length) return;
    window.Transfers.start(ready.map((e) => e.file), cfg.folder || '', $('upover').checked, cfg.maxUpload || 0, ready.map((e) => e.rel));
    this.reset();
    this.#sheet.close();                     // la progression et les erreurs de chaque fichier s'affichent dans le panneau des envois
  }

  /* ----- affichage ----- */
  static #size(bytes) {
    const units = ['o', 'Ko', 'Mo', 'Go'];
    let i = 0;
    while (bytes >= 1024 && i < units.length - 1) { bytes /= 1024; i++; }
    return `${i ? bytes.toFixed(bytes >= 100 ? 0 : 1).replace('.', ',') : bytes} ${units[i]}`;
  }

  static #plural(n, one, many) { return `${n} ${n > 1 ? many : one}`; }

  #row(e) {
    const row = document.createElement('div');
    row.className = `stg ${e.state}`;
    row.dataset.id = String(e.id);
    row.setAttribute('role', 'listitem');
    const name = document.createElement('span');
    name.className = 'n';
    name.textContent = e.rel;               // textContent : un nom de fichier n'est jamais interprété comme du HTML
    name.title = e.rel;
    const size = document.createElement('span');
    size.className = 'sz';
    size.textContent = e.file ? DropStage.#size(e.file.size) : '';
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'ibtn rm';
    remove.setAttribute('aria-label', `Retirer ${e.rel} de la sélection`);
    remove.title = 'Retirer de la sélection';
    remove.innerHTML = ICO.close;
    const msg = document.createElement('div');
    msg.className = 'msg';
    msg.textContent = ({check: 'Vérification…', ok: 'Prêt à envoyer'})[e.state] ?? e.msg;
    row.append(name, size, remove, msg);
    return row;
  }

  #render() {
    const stage = $('up-stage');
    const all = this.#entries;
    stage.hidden = !all.length && !this.#note;
    const list = $('up-stage-list');
    const scroll = list.scrollTop;
    const rows = all.length > DropStage.MAX_ROWS ? [...all].sort((a, b) => (a.state === 'bad' || a.state === 'skip' ? 0 : 1) - (b.state === 'bad' || b.state === 'skip' ? 0 : 1)) : all;
    list.replaceChildren(...rows.slice(0, DropStage.MAX_ROWS).map((e) => this.#row(e)));
    if (rows.length > DropStage.MAX_ROWS) {
      const more = document.createElement('div');
      more.className = 'sub';
      more.textContent = `… et ${DropStage.#plural(rows.length - DropStage.MAX_ROWS, 'autre fichier', 'autres fichiers')}`;
      list.append(more);
    }
    list.scrollTop = scroll;
    const count = (state) => all.filter((e) => e.state === state).length;
    const [checking, ok, skipped, bad] = ['check', 'ok', 'skip', 'bad'].map(count);
    const total = all.reduce((sum, e) => sum + (e.file?.size ?? 0), 0);
    const parts = [];
    if (all.length) {
      parts.push(`${DropStage.#plural(all.length, 'fichier', 'fichiers')} (${DropStage.#size(total)})`);
      if (checking) parts.push('vérification en cours…');
      else parts.push(`${ok} prêt${ok > 1 ? 's' : ''}`, ...(skipped + bad ? [`${skipped + bad} refusé${skipped + bad > 1 ? 's' : ''}`] : []));
    }
    $('up-stage-sum').textContent = [parts.join(' · '), this.#note].filter(Boolean).join(' — ');
    const go = $('up-stage-go');
    go.disabled = !!checking || !ok;
    $('up-stage-go-label').textContent = ok ? `Envoyer ${DropStage.#plural(ok, 'fichier', 'fichiers')}` : 'Envoyer';
    $('up-stage-clear').hidden = !all.length;
    go.hidden = !all.length;
    $('up-stage-retry').hidden = !this.#retry;
  }
}
