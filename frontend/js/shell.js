/* Coque de l'application (pages à barre latérale) : affichage des barres latérales, favoris, entrée active du menu.
   Les favoris sont propres à ce navigateur (localStorage « fl:fav ») : liste de {open, name, kind}, où `open` est un lien
   « /open?root=<id>&to=<page> » qui active le bon dossier d'entrée avant d'ouvrir l'élément.
   Deux adresses qui désignent le même élément (encodage différent entre le serveur et le navigateur, paramètre « r » de la vue par
   catégorie, accueil / liste / lecteur) ont la même clé (`key`) : un élément n'est jamais enregistré deux fois et son état reste
   identique sur toutes les pages. */
(() => {
  const KEY = 'fl:fav';
  const OPEN_PREFIX = '/open?root=';
  const listeners = new Set();
  const STAR = '<svg class="i" viewBox="0 0 24 24" width="16" height="16" fill="currentColor" aria-hidden="true"><path d="M12 2.5l2.94 5.96 6.56.95-4.75 4.63 1.12 6.53L12 17.5l-5.87 3.07 1.12-6.53L2.5 9.41l6.56-.95z"/></svg>';

  const read = () => {
    try {
      const list = JSON.parse(localStorage.getItem(KEY) || '[]');
      return Array.isArray(list) ? list.filter((f) => f && typeof f.open === 'string' && f.open.startsWith(OPEN_PREFIX)) : [];
    } catch { return []; }
  };
  const write = (list) => { try { localStorage.setItem(KEY, JSON.stringify(list)); } catch { /* favoris non mémorisés */ } };

  /** Clé d'un favori : dossier d'entrée + page visée, sans le paramètre « r » et avec un encodage unique. */
  const key = (open) => {
    try {
      const url = new URL(open, location.origin);
      const target = new URL(url.searchParams.get('to') || '/', location.origin);
      const query = [...target.searchParams].filter(([name]) => name !== 'r').map(([name, value]) => `${name}=${encodeURIComponent(value)}`).join('&');
      return `${url.searchParams.get('root')}|${target.pathname}${query ? `?${query}` : ''}`;
    } catch { return String(open); }
  };

  /** Annonce brève et accessible d'un ajout / retrait (visible quelle que soit la page, feuille du bas fermée ou non). */
  const notify = (name, on) => {
    document.querySelector('.fav-toast')?.remove();
    const toast = document.createElement('div');
    toast.className = 'fav-toast';
    toast.setAttribute('role', 'status');
    toast.setAttribute('aria-live', 'polite');
    const label = document.createElement('span');
    label.textContent = `${name ? `« ${name} » ` : ''}${on ? 'ajouté aux favoris' : 'retiré des favoris'}`;
    toast.insertAdjacentHTML('beforeend', STAR);
    toast.append(label);
    document.body.append(toast);
    toast.addEventListener('animationend', () => toast.remove());
  };

  /** Reporte l'état « favori » sur les éléments de la page (étoiles, repères). */
  const sync = () => {
    const open = new Set(read().map((f) => key(f.open)));
    document.querySelectorAll('[data-fav-open]').forEach((el) => {
      const on = !!el.dataset.favOpen && open.has(key(el.dataset.favOpen));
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
    key,
    has: (open) => read().some((f) => key(f.open) === key(open)),
    sync,
    onChange: (cb) => { listeners.add(cb); },
    /** Ajoute ou retire un favori -> vrai s'il est maintenant dans les favoris. */
    toggle({open, name, kind}) {
      if (!open) return false;
      const wanted = key(open);
      const list = read();
      const known = list.filter((f) => key(f.open) === wanted).length > 0;
      const next = list.filter((f) => key(f.open) !== wanted);
      if (!known) next.unshift({open, name, kind});
      write(next.slice(0, 200));
      changed();
      notify(name, !known);
      return !known;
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

  /* Barres latérales : navigation (bouton « menu ») et liste de médias (vidéos du dossier, playlist, file d'attente).
     Grand écran : la navigation se replie et la page reprend sa place ; petit écran : c'est un tiroir. Les choix « masquée » sont mémorisés
     (« ui:nav », « ui:list ») et posés en classes sur <html> (« nav-off », « list-off ») ; theme_init.html les applique avant l'affichage.
     L'événement « biblio:panels » prévient les lecteurs qu'une liste vient de réapparaître. */
  const root = document.documentElement;
  const stored = (name) => { try { return localStorage.getItem(`ui:${name}`) === 'off'; } catch { return root.classList.contains(`${name}-off`); } };
  const remember = (name, off) => { try { localStorage.setItem(`ui:${name}`, off ? 'off' : 'on'); } catch { /* choix non mémorisé */ } };
  const describe = (button, shown, what) => {
    const label = `${shown ? 'Masquer' : 'Afficher'} ${what}`;
    button.setAttribute('aria-expanded', String(shown));
    button.setAttribute('aria-label', label);
    button.title = label;
  };
  const resized = () => window.dispatchEvent(new Event('resize'));          // le lecteur vidéo se recadre sur sa nouvelle largeur

  const side = document.getElementById('sidebar');
  const scrim = document.getElementById('scrim');
  const toggle = document.getElementById('nav-toggle');
  let paintNav = () => {};
  if (side && toggle) {
    const wide = matchMedia('(min-width:1024px)');
    paintNav = () => describe(toggle, wide.matches ? !root.classList.contains('nav-off') : side.classList.contains('open'), 'la navigation');
    const set = (open) => {
      side.classList.toggle('open', open);
      root.classList.toggle('noscroll-nav', open);
      if (scrim) scrim.hidden = !open;
      paintNav();
      if (open) side.querySelector('a')?.focus({preventScroll: true}); else if (document.activeElement && side.contains(document.activeElement)) toggle.focus();
    };
    toggle.addEventListener('click', () => {
      if (!wide.matches) { set(!side.classList.contains('open')); return; }
      remember('nav', root.classList.toggle('nav-off'));
      paintNav();
      setTimeout(resized, 300);                                              // après le glissement de la barre
    });
    scrim?.addEventListener('click', () => set(false));
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && side.classList.contains('open')) set(false); });
    side.addEventListener('click', (e) => { if (e.target.closest('a') && !e.defaultPrevented) set(false); });
    wide.addEventListener('change', () => set(false));
    paintNav();
  }

  // liste de médias : le bouton de l'en-tête n'existe que sur les pages qui en ont une (et, à l'accueil, seulement quand le lecteur local est ouvert)
  const list = document.querySelector('.watch > .next, .listen > .lqueue');
  const listButton = document.getElementById('list-toggle');
  let paintList = () => {};
  if (list && listButton) {
    const host = list.parentElement;
    list.id ||= 'media-list';
    listButton.setAttribute('aria-controls', list.id);
    paintList = () => {
      listButton.hidden = host.hidden;
      describe(listButton, !root.classList.contains('list-off'), 'la liste');
    };
    const show = (shown, keep = true) => {
      root.classList.toggle('list-off', !shown);
      if (keep) remember('list', !shown);
      paintList();
      const current = shown && list.querySelector('.row.cur');
      if (current && list.scrollHeight > list.clientHeight) {                // volet à défilement propre : on recentre la vidéo en cours, sans bouger la page
        list.scrollTop += current.getBoundingClientRect().top - list.getBoundingClientRect().top - (list.clientHeight - current.offsetHeight) / 2;
      }
      requestAnimationFrame(() => { resized(); window.dispatchEvent(new Event('biblio:panels')); });
    };
    listButton.addEventListener('click', () => show(root.classList.contains('list-off')));
    // une recherche porte sur la liste : elle réapparaît le temps de cette page
    document.getElementById('search')?.addEventListener('input', (e) => { if (e.target.value && root.classList.contains('list-off')) show(true, false); });
    new MutationObserver(paintList).observe(host, {attributes: true, attributeFilter: ['hidden']});
    paintList();
  }

  // retour arrière depuis le cache du navigateur : le choix a pu changer sur une autre page
  window.addEventListener('pageshow', (event) => {
    if (!event.persisted) return;
    root.classList.toggle('nav-off', stored('nav'));
    root.classList.toggle('list-off', stored('list'));
    paintNav();
    paintList();
  });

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

  // « Mettre à jour les fichiers » : nouveau parcours des dossiers configurés (côté serveur, en arrière-plan) puis index JSON actualisé
  const box = document.getElementById('idx');
  const button = document.getElementById('idx-btn');
  if (box && button) {
    const info = document.getElementById('idx-info');
    const bar = document.getElementById('idx-bar');
    const toast = document.getElementById('idx-toast');
    const idleText = info.textContent;
    let timer = 0;
    const number = (n) => Number(n).toLocaleString('fr-FR');
    const plural = (n, one, many) => `${number(n)} ${n === 1 ? one : many}`;
    const say = (text, error = false) => {
      toast.textContent = text;
      toast.classList.toggle('err', error);
      toast.hidden = false;
      clearTimeout(timer);
      timer = setTimeout(() => { toast.hidden = true; }, 7000);
    };
    const busy = (on) => {
      button.disabled = on;
      button.classList.toggle('busy', on);
      button.setAttribute('aria-busy', String(on));
      bar.hidden = !on;
    };
    const stamp = (seconds) => {
      const d = new Date(seconds * 1000);
      const two = (v) => String(v).padStart(2, '0');
      return `${two(d.getDate())}/${two(d.getMonth() + 1)} à ${two(d.getHours())}:${two(d.getMinutes())}`;
    };
    const finish = (state) => {
      busy(false);
      if (!state.ok) {
        info.textContent = idleText;
        say(`La mise à jour a échoué : ${state.error || 'erreur inconnue'}`, true);
        return;
      }
      info.textContent = `${number(state.indexed)} fichiers · mis à jour le ${stamp(state.updated)}`;
      const changes = state.first ? '' : ` (${plural(state.added, 'nouveau', 'nouveaux')}, ${plural(state.removed, 'supprimé', 'supprimés')}, ${plural(state.moved, 'déplacé', 'déplacés')})`;
      say(`${state.first ? 'Index des fichiers créé' : 'Index des fichiers actualisé'} : ${plural(state.total, 'fichier', 'fichiers')}${changes}.`);
      if (/^\/browse$/.test(location.pathname) && new URLSearchParams(location.search).has('cat')) setTimeout(() => location.reload(), 1600);   // la catégorie affichée relit l'index
    };
    const follow = async () => {
      busy(true);
      for (;;) {
        let state;
        try { state = await (await fetch('/index/status', {cache: 'no-store'})).json(); } catch { state = null; }
        if (!state) { busy(false); say('Connexion perdue pendant la mise à jour.', true); return; }
        if (!state.running) { finish(state); return; }
        info.textContent = `Analyse en cours… ${plural(state.files, 'fichier', 'fichiers')}${state.current ? ` · ${state.current}` : ''}`;
        await new Promise((resolve) => setTimeout(resolve, 600));
      }
    };
    button.addEventListener('click', async () => {
      busy(true);
      info.textContent = 'Analyse en cours…';
      try {
        const r = await fetch('/index/refresh', {method: 'POST', headers: {'X-Requested-With': 'biblio'}});
        if (!r.ok) throw new Error(String(r.status));
      } catch {
        busy(false);
        info.textContent = idleText;
        say('Impossible de lancer la mise à jour.', true);
        return;
      }
      follow();
    });
    if (box.dataset.running === '1') follow();      // une indexation est déjà en cours (premier démarrage, autre onglet) : on la suit
  }
})();
