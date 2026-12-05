
/** La feuille (menu et boîtes de dialogue) : un seul panneau visible à la fois ; la page derrière ne défile plus. */
class Sheet {
  static PANELS = ['sheet-main', 'newdlg', 'mkdlg', 'deldlg', 'rendlg', 'edtdlg', 'updlg'];

  #wrap = $('sheet');
  #body = $('sh-body');

  constructor() {
    new MutationObserver(() => this.#lockScroll()).observe(this.#wrap, {attributes: true, attributeFilter: ['hidden']});
    this.#lockScroll();
    this.#wrap.querySelectorAll('[data-close]').forEach((el) => el.addEventListener('click', () => this.close()));
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !this.#wrap.hidden) this.close(); });
  }

  get body() { return this.#body; }
  get isOpen() { return !this.#wrap.hidden; }

  /** Montre le panneau `id` (et lui seul) et ouvre la feuille. */
  show(id) {
    Sheet.PANELS.forEach((panel) => { $(panel).hidden = panel !== id; });
    this.#wrap.hidden = false;
  }

  close() {
    this.#wrap.hidden = true;
    Sheet.PANELS.filter((panel) => panel !== 'sheet-main').forEach((panel) => { $(panel).hidden = true; });
    this.#body.innerHTML = '';
  }

  // Feuille ouverte : la molette / le doigt ne font défiler que le menu.
  #lockScroll() {
    const root = document.documentElement;
    const on = !this.#wrap.hidden;
    if (on === root.classList.contains('noscroll')) return;
    root.style.paddingRight = on && window.innerWidth > root.clientWidth ? `${window.innerWidth - root.clientWidth}px` : '';
    root.classList.toggle('noscroll', on);
  }
}

/** Le menu d'actions d'un fichier ou d'un dossier. */
class ItemMenu {
  static OPTIONS = {
    watch:    {ic: 'play',     t: 'Regarder',           d: 'Lire la vidéo',                        u: (f) => `/watch?f=${f}`},
    pdf:      {ic: 'file',     t: 'Lire le PDF',        d: 'Ouvrir dans le lecteur PDF',           u: (f) => `/pdf?f=${f}`},
    view:     {ic: 'eye',      t: 'Lire',               d: 'Affichage avec coloration syntaxique', u: (f) => `/view?f=${f}`},
    edit:     {ic: 'edit',     t: 'Éditer',             d: 'Éditeur de type Vim',                  u: (f) => `/edit?f=${f}`, protected: true},
    preview:  {ic: 'globe',    t: 'Aperçu de la page',  d: 'Afficher la page web rendue',          u: (f) => `/preview?f=${f}`},
    mdview:   {ic: 'book',     t: 'Aperçu',             d: 'Rendu Markdown, mis en page pour la lecture', u: (f) => `/preview?f=${f}`},
    mdsrc:    {ic: 'code',     t: 'Source',             d: 'Texte brut avec coloration syntaxique', u: (f) => `/view?f=${f}`},
    listen:   {ic: 'music',    t: 'Écouter',            d: 'Lecteur audio (aléatoire, répétition…)', u: (f) => `/listen?f=${f}`},
    open:     {ic: 'external', t: 'Ouvrir',             d: 'Afficher dans le navigateur',          u: (f) => `/raw?f=${f}`},
    download: {ic: 'download', t: 'Télécharger',        d: 'Enregistrer une copie',                u: (f) => `/raw?dl=1&f=${f}`},
    openf:    {ic: 'folder',   t: 'Ouvrir',             d: 'Afficher le contenu du dossier',       u: (f) => `/browse?folder=${f}`},
    zip:      {ic: 'download', t: 'Télécharger en ZIP', d: 'Archive du dossier et de son contenu', u: (f) => `/zip?f=${f}`},
    rename:   {ic: 'rename',   t: 'Renommer',           d: 'Changer le nom du fichier',            u: null, protected: true, attr: 'data-ren'},
    fav:      {ic: 'star',     t: 'Ajouter aux favoris', d: 'Le retrouver depuis l’accueil',      u: null, attr: 'data-fav'},
    del:      {ic: 'trash',    t: 'Supprimer',          d: 'Supprimer définitivement',             u: null, protected: true, danger: true, attr: 'data-del'},
  };

  /** Entrée « favoris » quand l'élément y est déjà : retrait, étoile pleine. */
  static FAV_ON = {ic: 'star_fill', t: 'Retirer des favoris', d: 'Ne plus l’afficher sur l’accueil'};

  /** Actions proposées selon le type de l'élément. */
  static BY_KIND = {
    video: ['watch', 'open', 'download'], pdf: ['pdf', 'open', 'download'], text: ['view', 'edit', 'download'],
    web: ['preview', 'view', 'edit', 'download'], image: ['open', 'download'], audio: ['listen', 'open', 'download'],
    binary: ['download'], folder: ['openf', 'zip'], md: ['mdview', 'mdsrc', 'edit', 'download'],
  };

  #sheet;
  #on;                                                      // {delete(item), rename(item), edit(item)}
  #pop = null;                                              // menu contextuel ouvert (grands écrans) : {el, anchor, close}

  constructor(sheet, on) {
    this.#sheet = sheet;
    this.#on = on;
  }

  /** Actions proposées pour un élément. */
  #keys(item) {
    const {kind, md} = item.dataset;
    const keys = [...(md === '1' ? ItemMenu.BY_KIND.md : (ItemMenu.BY_KIND[kind] ?? ['view', 'edit', 'download']))]
      .filter((key) => !(cfg.readonly && key === 'edit'));
    if (window.BiblioFavs && item.dataset.favOpen) keys.push('fav');
    if (cfg.canDelete) keys.push('rename', 'del');
    return keys;
  }

  /** Définition de l'action pour cet élément (l'entrée « favoris » dépend de l'état de l'élément). */
  #option(key, item) {
    const option = ItemMenu.OPTIONS[key];
    return key === 'fav' && item.hasAttribute('data-fav-on') ? {...option, ...ItemMenu.FAV_ON} : option;
  }

  #title(key, item) {
    if (key === 'del' && cfg.trash) return 'Mettre à la corbeille';
    return this.#option(key, item).t;
  }

  #locked(key) {
    return !!ItemMenu.OPTIONS[key].protected && cfg.protect && !cfg.unlocked;
  }

  /** Relie les actions qui ne sont pas de simples liens (suppression, renommage, édition verrouillée, favori). */
  #bind(root, item, done) {
    root.querySelector('[data-del]')?.addEventListener('click', (e) => { e.preventDefault(); done(); this.#on.delete(item); });
    root.querySelector('[data-ren]')?.addEventListener('click', (e) => { e.preventDefault(); done(); this.#on.rename(item); });
    root.querySelector('[data-edt]')?.addEventListener('click', (e) => {
      if (cfg.protect && !cfg.unlocked) { e.preventDefault(); done(); this.#on.edit(item); }
    });
    root.querySelector('[data-fav]')?.addEventListener('click', (e) => {
      e.preventDefault();
      window.BiblioFavs.toggle({open: item.dataset.favOpen, name: item.dataset.favName, kind: item.dataset.favKind});
      done();
      if (this.#sheet.isOpen) this.#sheet.close();      // petit écran : la feuille du bas se referme (le message de confirmation prend le relais)
    });
  }

  /** `event` : clic qui ouvre le menu (position du menu contextuel). Petit écran : feuille du bas ; sinon menu à côté du bouton. */
  open(item, event) {
    this.close();
    const keys = this.#keys(item);
    if (matchMedia('(min-width:700px)').matches) this.#openPopover(item, keys, event);
    else this.#openSheet(item, keys);
  }

  close() { this.#pop?.close(); }

  #openSheet(item, keys) {
    const {f, title, size, ico, icls} = item.dataset;
    $('sh-title').textContent = title;
    $('sh-sub').textContent = size;
    $('sh-ico').innerHTML = ICO[ico] ?? '';
    $('sh-ico').className = `ico ${icls ?? ''}`;
    this.#sheet.body.innerHTML = keys.map((key) => this.#render(key, f, item)).join('');
    this.#bind(this.#sheet.body, item, () => {});
    this.#sheet.show('sheet-main');
  }

  #render(key, f, item) {
    const option = this.#option(key, item);
    const description = this.#locked(key) ? 'Accès verrouillé' : (key === 'del' && cfg.trash ? 'Restaurable depuis la corbeille' : option.d);
    const attribute = key === 'edit' ? ' data-edt="1"' : option.attr ? ` ${option.attr}="1"` : '';
    return `<a class="opt${option.danger ? ' danger' : ''}"${attribute} href="${option.u ? option.u(f) : '#'}"><span class="ico back">${ICO[option.ic]}</span><span class="text"><span class="name">${escapeHtml(this.#title(key, item))}</span><div class="sub">${escapeHtml(description)}</div></span><span class="go">${ICO.chevron}</span></a>`;
  }

  #openPopover(item, keys, event) {
    const {f} = item.dataset;
    const button = event?.target?.closest?.('.more');
    const el = document.createElement('div');
    el.className = 'ctx';
    el.setAttribute('role', 'menu');
    el.setAttribute('aria-label', item.dataset.title ?? 'Actions');
    el.innerHTML = keys.map((key) => {
      const option = this.#option(key, item);
      const attribute = key === 'edit' ? ' data-edt="1"' : option.attr ? ` ${option.attr}="1"` : '';
      const divider = key === 'rename' || (key === 'del' && !keys.includes('rename')) ? '<div class="ctx-sep" role="separator"></div>' : '';
      const lock = this.#locked(key) ? '<span class="ctx-lock">Verrouillé</span>' : '';
      return `${divider}<a class="ctx-item${option.danger ? ' danger' : ''}" role="menuitem"${attribute} href="${option.u ? option.u(f) : '#'}">${ICO[option.ic]}<span>${escapeHtml(this.#title(key, item))}</span>${lock}</a>`;
    }).join('');
    document.body.append(el);

    // position : sous le bouton « ⋯ » (aligné à droite), ou au point de clic ; retournée vers le haut / la gauche si l'espace manque
    const rect = el.getBoundingClientRect();
    const pad = 8;
    let x; let y;
    if (button) {
      const b = button.getBoundingClientRect();
      x = b.right - rect.width;
      y = b.bottom + 6;
      if (y + rect.height > innerHeight - pad) y = b.top - rect.height - 6;
    } else {
      x = event?.clientX ?? 0;
      y = event?.clientY ?? 0;
      if (x + rect.width > innerWidth - pad) x -= rect.width;
      if (y + rect.height > innerHeight - pad) y -= rect.height;
    }
    el.style.left = `${Math.max(pad, Math.min(x, innerWidth - rect.width - pad))}px`;
    el.style.top = `${Math.max(pad, Math.min(y, innerHeight - rect.height - pad))}px`;

    const items = [...el.querySelectorAll('.ctx-item')];
    const off = [];
    const close = (focusBack = false) => {
      off.forEach((fn) => fn());
      el.remove();
      this.#pop = null;
      if (focusBack) (button ?? item).focus?.({preventScroll: true});
    };
    const listen = (target, type, fn, opts) => { target.addEventListener(type, fn, opts); off.push(() => target.removeEventListener(type, fn, opts)); };
    listen(document, 'pointerdown', (e) => { if (!el.contains(e.target)) close(); }, true);
    listen(document, 'keydown', (e) => {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); return; }
      if (e.key === 'Tab') { close(); return; }
      const i = items.indexOf(document.activeElement);
      const go = {ArrowDown: (i + 1) % items.length, ArrowUp: (i - 1 + items.length) % items.length, Home: 0, End: items.length - 1}[e.key];
      if (go !== undefined) { e.preventDefault(); items[go].focus(); }
    }, true);
    listen(window, 'resize', () => close());
    listen(window, 'scroll', () => close(), true);
    items.forEach((a) => a.addEventListener('click', () => { if (!a.hasAttribute('data-del') && !a.hasAttribute('data-ren') && !a.hasAttribute('data-edt') && !a.hasAttribute('data-fav')) close(); }));
    this.#bind(el, item, () => close());
    this.#pop = {el, close};
    items[0]?.focus({preventScroll: true});
  }
}
