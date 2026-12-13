
/** Disponibilité des vidéos de la liste. Le serveur ne propose que des fichiers qui existent, se lisent et sont bien des vidéos (app/playable.py) ;
    ce contrôle se refait ici parce que la page peut rester ouverte longtemps : fichier supprimé, disque débranché, droits retirés depuis.
    Le serveur répond {chemin: null} pour une vidéo disponible, {chemin: motif} sinon ; sans réponse (réseau, serveur), le résultat est null
    et l'appelant ne retire RIEN : une panne n'est pas une vidéo disparue. */
const Availability = (() => {
  const TEXT = {
    missing: "n'existe plus (supprimée, déplacée ou disque débranché)",
    unreadable: "est illisible (droits d'accès ou erreur du disque)",
    empty: 'est vide',
    invalid: "n'est pas une vidéo valide (contenu étranger ou endommagé)",
  };

  async function ask(query) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 6000);
    try {
      const response = await fetch(`/playable?${query}`, {credentials: 'same-origin', signal: controller.signal});
      if (!response.ok) return null;
      return (await response.json())?.videos ?? null;
    } catch { return null; } finally { clearTimeout(timer); }
  }

  return {
    /** Disponibilité des vidéos `files` (chemins relatifs) : {chemin: null | motif}, ou null sans réponse. */
    files: (files) => ask(files.map((file) => `f=${encodeURIComponent(file)}`).join('&')),
    /** Toutes les vidéos du dossier de la liste : {chemin: null | motif} ; un chemin absent de la réponse n'existe plus. */
    folder() {
      const first = items[0]?.f ?? '';
      return ask(`d=${encodeURIComponent(first.includes('/') ? first.slice(0, first.lastIndexOf('/')) : '')}`);
    },
    text: (reason) => TEXT[reason] ?? "n'est pas disponible",
    title: (file) => file.split('/').pop().replace(/\.[^.]+$/, ''),
  };
})();
