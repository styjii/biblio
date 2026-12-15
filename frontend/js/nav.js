/* Navigation : « Retour » fidèle à l'historique du navigateur, et état des listes (filtre, recherche, défilement) conservé par entrée d'historique.

   Avant : chaque « Retour » était un lien vers le DOSSIER PARENT. Il ouvrait une page neuve (défilement, filtre et recherche perdus) et
   ignorait d'où l'on venait (catégorie, accueil, autre dossier d'entrée, favoris…).
   Maintenant : si la page précédente est une page de l'application, « Retour » = `history.back()`, exactement comme le bouton du
   navigateur. Sans page précédente de l'application (lien ouvert directement, nouvel onglet), le lien d'origine (dossier parent) sert de repli.

   L'état d'une liste est rangé dans `history.state.nav` de SON entrée d'historique : il suit donc « précédent » / « suivant » et le
   rechargement, sans stockage global qui mélangerait deux onglets ou deux dossiers.
   Retour sur une liste : la position exacte (défilement, filtre, recherche) est remise, et si la lecture a avancé entre-temps (vidéo ou piste suivante,
   image suivante), la liste se place au niveau de la DERNIÈRE page ouverte plutôt qu'à celle qui a été cliquée. Tout est ici : les listes (navigation,
   catégories, accueil, corbeille) sont repérées et branchées automatiquement ; les pages de lecture n'ont qu'à dire quel élément est ouvert (`opened`).
   Exception : dans une page de DOSSIER (`data-back="parent"`), « Retour » mène toujours au dossier PARENT, jamais à l'action précédente de
   l'historique (fichier ouvert, envoi, autre dossier…). Si la page précédente est justement ce dossier parent, c'est `history.back()` (position, filtre
   et recherche reviennent tels quels, sans empiler d'entrée). Sinon on ouvre le parent par un lien, et sa position, son filtre et sa recherche, mémorisés
   dans l'onglet, sont remis. Le mode d'affichage (icônes, liste…) est un réglage global, donc déjà identique.
   API : BiblioNav.back(repli, versLeParent), .saved(), .save({…}), .track(), .restore(), .opened(chemin). */
(() => {
  const own = () => (history.state && typeof history.state === 'object' ? history.state : {});
  /** Type de la navigation qui a amené cette page : « back_forward » (Retour), « reload », « navigate » (lien)… */
  const navType = () => { try { return performance.getEntriesByType('navigation')[0]?.type ?? ''; } catch { return ''; } };

  /** Double de l'état de la liste dans la mémoire de l'onglet : si le navigateur perd l'état de l'entrée d'historique (retour depuis une autre
      page, entrée recréée), le Retour et le rechargement retrouvent quand même la position. Jamais utilisé pour un simple lien vers la liste. */
  const keyOf = (href) => { const url = new URL(href, location.origin); url.searchParams.delete('r'); return `fl:pos:${url.pathname}${url.search}`; };
  const mirrorKey = () => keyOf(location.href);
  const mirror = {
    read() { try { return JSON.parse(sessionStorage.getItem(mirrorKey())) ?? {}; } catch { return {}; } },
    write(state) { try { sessionStorage.setItem(mirrorKey(), JSON.stringify(state)); } catch { /* pas de mémoire d'onglet */ } },
  };

  /** « Retour » vers le dossier parent (lien, non historique) : la page ouverte est CE parent, dont la position et le filtre mémorisés sont remis. */
  const PARENT = 'fl:parent';
  const returning = (() => {
    try { const key = sessionStorage.getItem(PARENT); sessionStorage.removeItem(PARENT); return key !== null && key === mirrorKey(); } catch { return false; }
  })();

  const saved = () => {
    const state = own().nav;
    if (state && Object.keys(state).length) return state;
    return returning || ['back_forward', 'reload'].includes(navType()) ? mirror.read() : {};
  };
  const save = (patch) => {
    const next = {...saved(), ...patch};
    mirror.write(next);
    try { history.replaceState({...own(), nav: next}, ''); } catch { /* état non mémorisé (page isolée, quota…) */ }
  };

  /** Vrai si la page d'où l'on vient est une page de l'application : le retour du navigateur y ramène. */
  const fromApp = () => {
    try { return !!document.referrer && new URL(document.referrer).origin === location.origin; } catch { return false; }
  };

  /** Drapeau d'onglet : la prochaine liste affichée (lien vers un dossier depuis une page de lecture) se place sur le dernier élément ouvert. */
  const revealNext = () => { try { sessionStorage.setItem('fl:reveal', '1'); } catch { /* pas de mémoire d'onglet */ } };
  const takeReveal = () => { try { const on = sessionStorage.getItem('fl:reveal') === '1'; sessionStorage.removeItem('fl:reveal'); return on; } catch { return false; } };

  /** Identité d'une page de liste : chemin, dossier et catégorie (sans le dossier d'entrée `r`, comparé à part). */
  const listId = (href) => { try { const url = new URL(href, location.origin); return `${url.pathname}|${url.searchParams.get('folder') ?? ''}|${url.searchParams.get('cat') ?? ''}`; } catch { return ''; } };
  const rootOf = (href) => { try { return new URL(href, location.origin).searchParams.get('r'); } catch { return null; } };

  /** Retour d'une page de dossier : toujours le dossier parent `parent`. */
  const backToParent = (parent) => {
    const here = rootOf(location.href);
    const came = rootOf(document.referrer);
    const cameFromParent = fromApp() && listId(document.referrer) === listId(parent) && (!here || !came || here === came);
    if (cameFromParent && history.length > 1) { history.back(); return; }      // le parent est l'entrée précédente : il revient tel quel
    try { sessionStorage.setItem(PARENT, keyOf(parent)); } catch { /* pas de mémoire d'onglet */ }
    location.href = parent;                                                   // le dossier d'entrée (`r`) suit : l'adresse de la page accompagne la requête
  };

  const back = (fallback, toParent = false) => {
    if (toParent && fallback) return backToParent(fallback);
    if (fromApp() && history.length > 1) history.back();
    else if (fallback) { revealNext(); location.href = fallback; }       // repli : la liste s'ouvre sur le dernier élément ouvert
  };

  // tout élément marqué data-back est un « Retour » : historique d'abord, son propre lien (dossier parent) en repli
  document.addEventListener('click', (event) => {
    const link = event.target.closest('[data-back]');
    if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button) return;
    event.preventDefault();
    back(link.getAttribute('href'), link.dataset?.back === 'parent');
  });

  /** Liste : mémorise le défilement de cette entrée d'historique. La restauration est faite par `restore` (le navigateur la ferait trop tôt,
      avant que la liste soit triée, filtrée et mise en mode d'affichage). */
  const track = () => {
    try { history.scrollRestoration = 'manual'; } catch { /* navigateur sans cette option */ }
    let timer = 0;
    const remember = () => { clearTimeout(timer); save({y: Math.round(scrollY)}); };
    addEventListener('scroll', () => { clearTimeout(timer); timer = setTimeout(remember, 120); }, {passive: true});
    addEventListener('pagehide', remember);
    document.addEventListener('visibilitychange', () => { if (document.hidden) remember(); });
  };

  /** Remet le défilement mémorisé. Les images paresseuses et le tri peuvent changer la hauteur de la page : on réessaie un court instant,
      sauf si l'utilisateur a déjà repris la main (molette, toucher, clavier). */
  const restore = (targetOf = () => Number(saved().y) || 0, force = '') => {
    if (targetOf() <= 0 && !force) return;
    let handled = false;
    const stop = () => { handled = true; };
    for (const type of ['wheel', 'touchstart', 'keydown', 'mousedown']) addEventListener(type, stop, {once: true, passive: true});
    const apply = () => { const target = targetOf(); if (!handled && Math.abs(scrollY - target) > 2) scrollTo(0, target); };
    apply();
    requestAnimationFrame(apply);
    addEventListener('load', apply, {once: true});
    [150, 400, 900].forEach((delay) => setTimeout(apply, delay));
  };

  /* ----- dernier élément ouvert (onglet courant) : la liste s'y replace au retour, même si le lecteur a enchaîné d'autres éléments ----- */
  const LAST = 'fl:last';
  const norm = (value) => { const raw = String(value ?? '').split('&')[0]; try { return decodeURIComponent(raw); } catch { return raw; } };
  const opened = (rel) => { try { sessionStorage.setItem(LAST, norm(rel)); } catch { /* pas de mémoire d'onglet */ } };
  const lastOpened = () => { try { return sessionStorage.getItem(LAST) ?? ''; } catch { return ''; } };
  const isList = () => !!document.querySelector('#listing, main.home, #trash');
  const itemOf = (rel) => [...document.querySelectorAll('#listing [data-f]')].find((el) => norm(el.dataset.f) === rel);

  /** Défilement à rejoindre : l'élément le plus récemment ouvert s'il diffère de celui qui a été cliqué (centré), sinon la position mémorisée. */
  const wanted = (follow) => {
    const y = Number(saved().y) || 0;
    const el = follow && itemOf(follow);
    if (!el || !el.offsetParent) return y;                // élément filtré, caché ou absent : position mémorisée
    const box = el.getBoundingClientRect();
    return Math.max(0, Math.round(scrollY + box.top - (innerHeight - box.height) / 2));
  };

  const listen = () => {
    // clic sur un élément de la liste : on retient lequel (état de CETTE entrée d'historique) avant de partir
    document.addEventListener('click', (event) => {
      const card = event.target.closest?.('#listing [data-f]');
      if (!card || event.target.closest('.more')) return;
      save({open: norm(card.dataset.f), y: Math.round(scrollY)});
      opened(card.dataset.f);
    }, true);
  };

  const originalRestore = restore;
  const restoreList = () => {
    const state = saved();
    const open = state.open ?? '';
    const last = lastOpened();
    let follow = open && last && last !== open ? last : '';
    // entrée de liste sans position mémorisée : arrivée par « Ouvrir le dossier » (ou Retour dont l'état est perdu) -> on se place sur le dernier élément ouvert
    if (!follow && !(Number(state.y) > 0) && !open && last && (takeReveal() || navType() === 'back_forward')) follow = last;
    if (open) save({open: ''});                           // un simple rechargement, plus tard, reprend la position et non cet élément
    originalRestore(() => wanted(follow), follow);
  };

  // pages de lecture / d'édition : l'élément ouvert est retenu (les lecteurs le mettent à jour à chaque changement sur place)
  const start = () => {
    if (isList()) { track(); listen(); restoreList(); return; }
    const rel = new URLSearchParams(location.search).get('f');
    if (rel) opened(rel);
    // lien vers un dossier depuis une page de lecture (« Ouvrir le dossier », fil d'Ariane) : la liste s'ouvrira sur l'élément en cours
    document.addEventListener('click', (event) => {
      const link = event.target.closest?.('a[href]');
      if (link && link.origin === location.origin && link.pathname === '/browse' && !link.hasAttribute('data-back')) revealNext();
    }, true);
  };
  setTimeout(start, 0);                                   // après les scripts de la page (filtre, tri, mode d'affichage)

  window.BiblioNav = {back, saved, save, track, restore: restoreList, opened};
})();
