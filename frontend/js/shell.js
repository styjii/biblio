/* Coque de l'application (pages à barre latérale) : tiroir de navigation sur petit écran, favoris, entrée active du menu.
   Les favoris sont propres à ce navigateur (localStorage « fl:fav ») : liste de {open, name, kind}, où `open` est un lien
   « /open?root=<id>&to=<page> » qui active le bon dossier d'entrée avant d'ouvrir l'élément. */
(() => {
  const KEY = 'fl:fav';
  const OPEN_PREFIX = '/open?root=';
  const listeners = new Set();

  const read = () => {
    try {
      const list = JSON.parse(localStorage.getItem(KEY) || '[]');
      return Array.isArray(list) ? list.filter((f) => f && typeof f.open === 'string' && f.open.startsWith(OPEN_PREFIX)) : [];
    } catch { return []; }
  };
  const write = (list) => { try { localStorage.setItem(KEY, JSON.stringify(list)); } catch { /* favoris non mémorisés */ } };

  /** Reporte l'état « favori » sur les éléments de la page (étoiles, repères). */
  const sync = () => {
    const open = new Set(read().map((f) => f.open));
    document.querySelectorAll('[data-fav-open]').forEach((el) => {
      const on = open.has(el.dataset.favOpen);
      el.toggleAttribute('data-fav-on', on);
      const star = el.querySelector('.star');
      if (star) {
        star.setAttribute('aria-pressed', String(on));
        const label = on ? 'Retirer des favoris' : 'Ajouter aux favoris';
        star.setAttribute('aria-label', label);
        star.title = label;
      }
    });
  };
  const changed = () => { sync(); const list = read(); listeners.forEach((cb) => cb(list)); };

  window.BiblioFavs = {
    all: read,
    has: (open) => read().some((f) => f.open === open),
    sync,
    onChange: (cb) => { listeners.add(cb); },
    /** Ajoute ou retire un favori -> vrai s'il est maintenant dans les favoris. */
    toggle({open, name, kind}) {
      const list = read();
      const i = list.findIndex((f) => f.open === open);
      if (i >= 0) list.splice(i, 1); else list.unshift({open, name, kind});
      write(list.slice(0, 200));
      changed();
      return i < 0;
    },
  };

  document.addEventListener('click', (event) => {
    const star = event.target.closest('.star');
    if (!star) return;
    const el = star.closest('[data-fav-open]');
    if (!el) return;
    event.preventDefault();
    event.stopPropagation();
    window.BiblioFavs.toggle({open: el.dataset.favOpen, name: el.dataset.favName, kind: el.dataset.favKind});
  }, true);
  window.addEventListener('storage', (event) => { if (event.key === KEY) changed(); });
  window.addEventListener('pageshow', sync);
  sync();

  // tiroir de navigation (petits écrans)
  const side = document.getElementById('sidebar');
  const scrim = document.getElementById('scrim');
  const toggle = document.getElementById('nav-toggle');
  if (side && toggle) {
    const set = (open) => {
      side.classList.toggle('open', open);
      document.documentElement.classList.toggle('noscroll-nav', open);
      toggle.setAttribute('aria-expanded', String(open));
      if (scrim) scrim.hidden = !open;
      if (open) side.querySelector('a')?.focus({preventScroll: true}); else if (document.activeElement && side.contains(document.activeElement)) toggle.focus();
    };
    toggle.addEventListener('click', () => set(!side.classList.contains('open')));
    scrim?.addEventListener('click', () => set(false));
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && side.classList.contains('open')) set(false); });
    side.addEventListener('click', (e) => { if (e.target.closest('a') && !e.defaultPrevented) set(false); });
    matchMedia('(min-width:1024px)').addEventListener('change', (e) => { if (e.matches) set(false); });
  }

  // entrées « Favoris » et « Récents » : soulignées quand la section est visée par l'adresse
  const marks = [...document.querySelectorAll('.sl-hash')];
  const paint = () => {
    const onHome = location.pathname === '/';
    marks.forEach((a) => a.classList.toggle('on', onHome && !!location.hash && a.getAttribute('href') === `/${location.hash}`));
    if (onHome) document.querySelector('.sl[href="/"]')?.classList.toggle('on', !marks.some((a) => a.classList.contains('on')));
  };
  window.addEventListener('hashchange', paint);
  paint();

  // catégories (Documents, Vidéos…) : le clic charge la liste du serveur, qui peut parcourir plusieurs disques -> état « chargement »
  const cats = document.querySelectorAll('.sl-cat');
  const idle = () => { document.body.classList.remove('cat-loading'); cats.forEach((a) => a.classList.remove('loading')); };
  cats.forEach((link) => link.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.button) return;
    link.classList.add('loading');
    document.body.classList.add('cat-loading');
  }));
  window.addEventListener('pageshow', idle);      // retour arrière depuis le cache du navigateur : plus de chargement en cours
})();
