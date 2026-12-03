/* Navigation : « Retour » fidèle à l'historique du navigateur, et état des listes (filtre, recherche, défilement) conservé par entrée d'historique.

   Avant : chaque « Retour » était un lien vers le DOSSIER PARENT. Il ouvrait une page neuve (défilement, filtre et recherche perdus) et
   ignorait d'où l'on venait (catégorie, accueil, autre dossier d'entrée, favoris…).
   Maintenant : si la page précédente est une page de l'application, « Retour » = `history.back()`, exactement comme le bouton du
   navigateur. Sans page précédente de l'application (lien ouvert directement, nouvel onglet), le lien d'origine (dossier parent) sert de repli.

   L'état d'une liste est rangé dans `history.state.nav` de SON entrée d'historique : il suit donc « précédent » / « suivant » et le
   rechargement, sans stockage global qui mélangerait deux onglets ou deux dossiers.
   API : BiblioNav.back(repli), .saved(), .save({…}), .track(), .restore(). */
(() => {
  const own = () => (history.state && typeof history.state === 'object' ? history.state : {});
  const saved = () => own().nav ?? {};
  const save = (patch) => {
    try { history.replaceState({...own(), nav: {...saved(), ...patch}}, ''); } catch { /* état non mémorisé (page isolée, quota…) */ }
  };

  /** Vrai si la page d'où l'on vient est une page de l'application : le retour du navigateur y ramène. */
  const fromApp = () => {
    try { return !!document.referrer && new URL(document.referrer).origin === location.origin; } catch { return false; }
  };

  const back = (fallback) => {
    if (fromApp() && history.length > 1) history.back();
    else if (fallback) location.href = fallback;
  };

  // tout élément marqué data-back est un « Retour » : historique d'abord, son propre lien (dossier parent) en repli
  document.addEventListener('click', (event) => {
    const link = event.target.closest('[data-back]');
    if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button) return;
    event.preventDefault();
    back(link.getAttribute('href'));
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
  const restore = () => {
    const target = Number(saved().y) || 0;
    if (target <= 0) return;
    let handled = false;
    const stop = () => { handled = true; };
    for (const type of ['wheel', 'touchstart', 'keydown', 'mousedown']) addEventListener(type, stop, {once: true, passive: true});
    const apply = () => { if (!handled && Math.abs(scrollY - target) > 2) scrollTo(0, target); };
    apply();
    requestAnimationFrame(apply);
    addEventListener('load', apply, {once: true});
    [150, 400, 900].forEach((delay) => setTimeout(apply, delay));
  };

  window.BiblioNav = {back, saved, save, track, restore};
})();
