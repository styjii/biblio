/* Page de lecture : fil d'Ariane, onglets (Détails, Suggestions, Activité), favoris, affichage liste / grille du dossier, menu des vidéos,
   recherche dans le dossier, pastilles d'information (résolution, durée) et badge de qualité du lecteur.
   Seule la page de lecture du serveur a ces éléments : le lecteur de l'accueil n'a pas « #wtabs » et tout est ignoré. */
if (document.querySelector('.wtabs')) {
  const page = $('watch');
  const clock = (seconds) => (Number.isFinite(seconds) && seconds > 0 ? PlayerUI.clock(seconds) : '');

  /* ----- résolution et durée : connues dès que la vidéo est chargée ----- */
  const fillMeta = () => {
    const height = video.videoHeight;
    const badge = $('vp-q');
    if (badge) { badge.textContent = height ? `${height}p` : ''; badge.hidden = !height; }
    const res = document.querySelector('[data-meta="res"]');
    if (res) res.textContent = height ? `${height}P · ${res.dataset.ext}` : res.dataset.ext;
    const duration = clock(video.duration);
    document.querySelectorAll('[data-meta="dur"]').forEach((el) => { if (duration) el.textContent = duration; });
    document.querySelectorAll('[data-meta-wrap="dur"]').forEach((el) => { el.hidden = !duration; });
  };
  for (const name of ['loadedmetadata', 'durationchange', 'resize']) video.addEventListener(name, fillMeta);
  fillMeta();

  /* ----- onglets ----- */
  const tabs = [...document.querySelectorAll('.wtab')];
  const fillActivity = async () => {
    const out = document.querySelector('[data-activity="pos"]');
    if (!out) return;
    const saved = await Progress.get(items[index]?.f ?? '');
    out.textContent = saved && saved.t > 3 ? `${clock(saved.t)}${saved.d ? ` / ${clock(saved.d)}` : ''}` : 'Aucune reprise enregistrée';
  };
  const showTab = (name, focus = false) => {
    for (const tab of tabs) {
      const on = tab.dataset.tab === name;
      tab.setAttribute('aria-selected', String(on));
      tab.tabIndex = on ? 0 : -1;
      if (on && focus) tab.focus();
    }
    document.querySelectorAll('.wpane').forEach((pane) => { pane.hidden = pane.dataset.pane !== name; });
    if (name === 'act') fillActivity();
  };
  document.querySelector('.wtabbar').addEventListener('keydown', (e) => {
    const step = {ArrowLeft: -1, ArrowRight: 1}[e.key];
    if (!step) return;
    e.stopPropagation();                                   // les flèches ne doivent pas aussi avancer / reculer la vidéo
    e.preventDefault();
    const at = tabs.findIndex((tab) => tab.getAttribute('aria-selected') === 'true');
    showTab(tabs[(at + step + tabs.length) % tabs.length].dataset.tab, true);
  });

  /* ----- vignettes ajoutées après coup (vidéos similaires) : durée et barre de reprise ----- */
  const decorate = async (card) => {
    try {
      const {duration, pos = 0} = await (await fetch(`/meta?f=${card.dataset.f}`)).json();
      if (!duration) return;
      const label = card.querySelector('.dur');
      if (label) { label.textContent = clock(duration); label.hidden = false; }
      const bar = card.querySelector('.bar');
      if (bar && pos) { bar.hidden = false; bar.firstElementChild.style.width = `${Math.min(100, pos / duration * 100)}%`; }
    } catch { /* vignette laissée telle quelle */ }
  };

  /* ----- menu contextuel (styles « .ctx » de la coque) ----- */
  let menu = null;
  const closeMenu = () => { menu?.remove(); menu = null; };
  const openMenu = (anchor, entries) => {
    closeMenu();
    menu = document.createElement('div');
    menu.className = 'ctx';
    menu.setAttribute('role', 'menu');
    for (const entry of entries) {
      const item = document.createElement(entry.href ? 'a' : 'button');
      item.className = 'ctx-item';
      item.setAttribute('role', 'menuitem');
      if (entry.href) { item.href = entry.href; if (entry.download) item.setAttribute('download', ''); } else item.type = 'button';
      item.innerHTML = icons[entry.icon] ?? '';
      item.append(entry.label);
      if (entry.run) item.addEventListener('click', () => { closeMenu(); entry.run(); });
      menu.append(item);
    }
    document.body.append(menu);
    const box = anchor.getBoundingClientRect();
    const width = menu.offsetWidth;
    const height = menu.offsetHeight;
    menu.style.left = `${Math.max(8, Math.min(innerWidth - width - 8, box.right - width))}px`;
    menu.style.top = `${box.bottom + height + 14 > innerHeight ? Math.max(8, box.top - height - 6) : box.bottom + 6}px`;
    menu.querySelector('.ctx-item')?.focus({preventScroll: true});
  };
  const copyLink = async (href) => {
    const url = new URL(href, location.href);
    if (window.FLROOT) url.searchParams.set('r', window.FLROOT);
    try {
      await navigator.clipboard.writeText(url.href);
      say('Lien copié');
    } catch {
      say('Copie impossible');
    }
  };
  const folderHref = () => document.querySelector('.wcr.cur')?.getAttribute('href') ?? '/browse';

  document.addEventListener('click', (e) => {
    const target = e.target;
    const tab = target.closest('.wtab');
    if (tab) { showTab(tab.dataset.tab); return; }
    const go = target.closest('[data-goto-tab]');
    if (go) { e.preventDefault(); showTab(go.dataset.gotoTab); scrollBy({top: $('wtabs').getBoundingClientRect().top - 80, behavior: 'smooth'}); return; }
    if (target.closest('[data-nav="fwd"]')) { history.forward(); return; }         // « Page précédente » : bouton Retour de l'en-tête (nav.js)
    const mode = target.closest('.lvbtn');
    if (mode) { e.preventDefault(); page.dataset.lv = mode.dataset.lv; prefs.set('lv', mode.dataset.lv); return; }
    const more = target.closest('.rmore');
    if (more) {                                            // menu d'une ligne de la liste (ou d'une suggestion)
      e.preventDefault();
      e.stopPropagation();
      const row = more.closest('[data-f]');
      const href = `/watch?f=${row.dataset.f}`;
      openMenu(more, [
        {icon: 'play', label: 'Lire', href},
        // la vidéo en cours a déjà son bouton « Télécharger » (sous le titre) : pas de second téléchargement pour elle dans la liste
        ...(row.classList.contains('cur') ? [] : [{icon: 'download', label: 'Télécharger', href: `/raw?dl=1&f=${row.dataset.f}`, download: true}]),
        {icon: 'external', label: 'Copier le lien', run: () => copyLink(href)},
      ]);
      return;
    }
    if (target.closest('[data-vmore]')) {                  // autres actions de la vidéo en cours
      const here = `/watch?f=${encodeURIComponent(items[index]?.f ?? '')}`;
      openMenu(target.closest('[data-vmore]'), [
        {icon: 'external', label: 'Copier le lien', run: () => copyLink(here)},
        {icon: 'folder', label: 'Ouvrir le dossier', href: folderHref()},
      ]);
      return;
    }
    if (menu && !target.closest('.ctx')) closeMenu();
  }, {capture: true, signal: alive.signal});
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeMenu(); }, {signal: alive.signal});
  addEventListener('scroll', closeMenu, {capture: true, passive: true, signal: alive.signal});
  addEventListener('resize', closeMenu, {signal: alive.signal});

  /* ----- affichage liste / grille du dossier ----- */
  page.dataset.lv = prefs.get('lv', 'list') === 'grid' ? 'grid' : 'list';

  /* ----- recherche (en-tête) : filtre la liste du dossier ----- */
  $('search')?.addEventListener('input', (e) => {
    const query = e.target.value.trim().toLowerCase();
    document.querySelectorAll('.list .row').forEach((row) => { row.hidden = Boolean(query) && !row.querySelector('.rname').textContent.toLowerCase().includes(query); });
  });

  /* ----- changement de vidéo sur place (04-commandes.js) ----- */
  document.addEventListener('biblio:watch-swap', () => {
    window.BiblioFavs?.sync();
    document.querySelectorAll('#wsimwrap [data-f],#pane-sug [data-f]').forEach(decorate);
    if (document.querySelector('.wpane[data-pane="act"]:not([hidden])')) fillActivity();
  }, {signal: alive.signal});
  window.BiblioFavs?.sync();
}
