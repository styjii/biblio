/* Page de la corbeille : restaurer, supprimer définitivement, vider. Les actions de suppression se confirment par un second clic. */
(() => {
  const cfg = window.TRCFG || {};
  const errorBox = document.getElementById('trerr');
  const post = async (url) => {
    const r = await fetch(url, {method: 'POST', headers: {'X-Requested-With': 'biblio'}});
    return r.json();
  };
  const label = (button, text) => { const s = button.querySelector('span'); if (s) s.textContent = text; };

  async function run(button, url) {
    button.disabled = true;
    errorBox.textContent = '';
    try {
      const answer = await post(url);
      if (answer.ok) { location.reload(); return; }
      errorBox.textContent = answer.locked ? 'Accès verrouillé : déverrouille-le (cadenas en haut de la page).' : (answer.error || 'Échec');
    } catch {
      errorBox.textContent = 'Échec réseau, rien n’a été modifié.';
    }
    button.disabled = false;
  }

  /** Première pression : le bouton demande confirmation pendant 4 s ; la seconde exécute. */
  function confirmThen(button, message, action) {
    if (button.dataset.armed) { clearTimeout(Number(button.dataset.armed)); delete button.dataset.armed; button.classList.remove('danger'); action(); return; }
    label(button, message);
    button.classList.add('danger');
    button.dataset.armed = String(setTimeout(() => {
      delete button.dataset.armed;
      button.classList.remove('danger');
      label(button, button.dataset.label);
    }, 4000));
  }

  document.getElementById('trash').addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (!button || button.disabled) return;
    const row = button.closest('.titem');
    if (button.id === 'tr-empty') confirmThen(button, 'Confirmer : tout supprimer', () => run(button, '/trash/empty'));
    else if (row && button.dataset.act === 'restore') run(button, `/trash/restore?id=${encodeURIComponent(row.dataset.id)}`);
    else if (row && button.dataset.act === 'purge') confirmThen(button, 'Confirmer', () => run(button, `/trash/purge?id=${encodeURIComponent(row.dataset.id)}`));
  });
})();
