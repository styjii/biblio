
/** Éléments de la carte du lecteur hors lecture : pastilles (format, débit, durée), « À propos de ce morceau », favoris, menu ⋯, plein écran, repli de la playlist. */
class PageChrome {
  #menu = null;
  #index = cfg.start;

  constructor() {
    $('b-more').addEventListener('click', () => this.#openCurrentMenu());
    const full = $('b-full');
    if (document.fullscreenEnabled) {
      full.addEventListener('click', () => {
        if (document.fullscreenElement) document.exitFullscreen();
        else $('l-player').requestFullscreen?.().catch(() => say('Plein écran impossible.'));
      });
      document.addEventListener('fullscreenchange', () => {
        const on = Boolean(document.fullscreenElement);
        setIcon(full, on ? 'shrink' : 'expand');
        full.setAttribute('aria-label', on ? 'Quitter le plein écran' : 'Plein écran');
      });
    } else {
      full.hidden = true;                                  // iPhone : pas de plein écran pour un élément de page
    }
    $('l-collapse').addEventListener('click', () => {
      const open = $('l-collapse').getAttribute('aria-expanded') !== 'true';
      $('l-collapse').setAttribute('aria-expanded', String(open));
      $('l-list').hidden = !open;
    });
    $('l-count').textContent = `${tracks.length} ${tracks.length > 1 ? 'pistes' : 'piste'}`;
    this.#bindSheet();
    document.addEventListener('click', (e) => { if (this.#menu && !e.target.closest('.ctx, .lmore, #b-more')) this.#close(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') this.#close(); });
    addEventListener('scroll', () => this.#close(), {capture: true, passive: true});
    addEventListener('resize', () => this.#close());
  }

  /* ----- grand lecteur (téléphone en portrait) : la carte compacte s'agrandit en plein écran (grande pochette, spectre, commandes), comme sur Spotify ----- */
  #bindSheet() {
    const card = $('l-player');
    const button = $('b-expand');
    const phone = matchMedia('(max-width:639px)');
    const set = (open) => {
      if (open === card.classList.contains('xl')) return;
      if (open) $('listen').style.setProperty('--ph', `${card.offsetHeight + 14}px`);          // la place de la carte compacte est gardée : la page ne saute pas à la fermeture
      card.classList.toggle('xl', open);
      $('listen').classList.toggle('hasxl', open);
      document.documentElement.classList.toggle('lxl', open);                                // la page dessous ne défile plus
      const label = open ? 'Réduire le lecteur' : 'Agrandir le lecteur';
      button.setAttribute('aria-expanded', String(open));
      button.setAttribute('aria-label', label);
      button.title = label;
      if (open) card.scrollTop = 0;
    };
    button.addEventListener('click', () => set(!card.classList.contains('xl')));
    $('l-cover').addEventListener('click', () => { if (phone.matches) set(true); });          // un appui sur la pochette ouvre le grand lecteur
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') set(false); });
    phone.addEventListener('change', () => { if (!phone.matches) set(false); });              // écran élargi ou pivoté : retour à la disposition normale
  }

  /** Nouvelle piste : format, favoris, lien « Ouvrir » ; débit, durée et taille arrivent avec les informations. */
  setTrack(index) {
    this.#index = index;
    const track = tracks[index];
    $('l-fmt').lastElementChild.textContent = track.e;
    $('f-fmt').textContent = track.e;
    for (const id of ['l-kbps', 'l-len']) $(id).hidden = true;
    for (const id of ['f-kbps', 'f-len', 'f-size']) $(id).textContent = '—';
    $('l-open').href = `/raw?f=${track.q}`;
    const fav = $('l-fav');
    fav.dataset.favOpen = track.o;
    fav.dataset.favName = track.n;
    window.BiblioFavs?.sync();
  }

  setInfo(info) {
    if (!info) return;
    if (info.bitrate) {
      $('l-kbps').lastElementChild.textContent = `${info.bitrate} kbps`;
      $('l-kbps').hidden = false;
      $('f-kbps').textContent = `${info.bitrate} kbps`;
    }
    $('f-size').textContent = formatSize(info.size);
    this.setDuration(info.duration);
  }

  setDuration(seconds) {
    if (!Number.isFinite(seconds) || seconds <= 0) return;
    $('l-len').lastElementChild.textContent = formatTime(seconds);
    $('l-len').hidden = false;
    $('f-len').textContent = formatTime(seconds);
  }

  /* ----- menus (styles « .ctx » de la coque) ----- */
  #close() { this.#menu?.remove(); this.#menu = null; }

  #open(anchor, entries) {
    this.#close();
    const menu = document.createElement('div');
    menu.className = 'ctx';
    menu.setAttribute('role', 'menu');
    for (const entry of entries) {
      const item = document.createElement(entry.href ? 'a' : 'button');
      item.className = 'ctx-item';
      item.setAttribute('role', 'menuitem');
      if (entry.href) { item.href = entry.href; if (entry.download) item.setAttribute('download', ''); } else item.type = 'button';
      item.innerHTML = icons[entry.icon] ?? '';
      item.append(entry.label);
      item.addEventListener('click', () => { this.#close(); entry.run?.(); });
      menu.append(item);
    }
    document.body.append(menu);
    this.#menu = menu;
    const box = anchor.getBoundingClientRect();
    const width = menu.offsetWidth;
    const height = menu.offsetHeight;
    menu.style.left = `${Math.max(8, Math.min(innerWidth - width - 8, box.right - width))}px`;
    menu.style.top = `${box.bottom + height + 14 > innerHeight ? Math.max(8, box.top - height - 6) : box.bottom + 6}px`;
    menu.querySelector('.ctx-item')?.focus({preventScroll: true});
  }

  async #copyLink(index) {
    const url = new URL(`/listen?f=${tracks[index].q}`, location.href);
    if (window.FLROOT) url.searchParams.set('r', window.FLROOT);
    try {
      await navigator.clipboard.writeText(url.href);
      say('Lien copié');
    } catch {
      say('Copie impossible');
    }
  }

  openTrackMenu(anchor, index, withFolder = false) {
    const track = tracks[index];
    const entries = [
      {icon: 'play', label: 'Lire', run: () => document.querySelector(`.ltrack[data-i="${index}"]`)?.click()},
      {icon: 'external', label: 'Copier le lien', run: () => this.#copyLink(index)},
    ];
    // la piste en cours a déjà son bouton « Télécharger » dans le lecteur : un seul téléchargement par piste
    if (index !== this.#index) entries.splice(1, 0, {icon: 'download', label: 'Télécharger', href: `/raw?dl=1&f=${track.q}`, download: true});
    if (withFolder) entries.push({icon: 'folder', label: 'Ouvrir le dossier', href: cfg.back});
    this.#open(anchor, entries);
  }

  #openCurrentMenu() { this.openTrackMenu($('b-more'), this.#index, true); }
}
