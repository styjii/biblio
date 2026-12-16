/* Page de la corbeille : restaurer, supprimer définitivement (un élément, une sélection ou tout), vider.
   Les actions de suppression se confirment par un second clic. */
(() => {
  const cfg = window.TRCFG || {};
  const errorBox = document.getElementById('trerr');
  const post = async (url) => {
    const r = await fetch(url, {method: 'POST', credentials: 'same-origin', headers: {'X-Requested-With': 'biblio'}});
    return r.json();
  };
  const label = (button, text) => { const s = button.querySelector('span'); if (s) s.textContent = text; };
  const rows = () => [...document.querySelectorAll('#trash .titem')];
  const selected = () => rows().filter((row) => row.querySelector('.tcheck')?.checked);
  const idsQuery = (list) => list.map((row) => `id=${encodeURIComponent(row.dataset.id)}`).join('&');

  async function run(button, url) {
    button.disabled = true;
    errorBox.textContent = '';
    try {
      const answer = await post(url);
      if (answer.ok) { location.reload(); return; }
      if (answer.locked) {
        errorBox.textContent = 'Accès verrouillé : déverrouille-le (cadenas en haut de la page).';
        document.getElementById('lock-toggle')?.click();
      } else {
        errorBox.textContent = answer.error || 'Échec';
        if (answer.count) setTimeout(() => location.reload(), 1800);          // une partie a réussi : la liste est relue
      }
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

  /** Boutons de groupe, compteur et case « tout » suivent la sélection. */
  function paintSelection() {
    const all = rows();
    const chosen = selected();
    for (const row of all) row.classList.toggle('sel', chosen.includes(row));
    const master = document.getElementById('tr-all');
    if (master) { master.checked = !!all.length && chosen.length === all.length; master.indeterminate = chosen.length > 0 && chosen.length < all.length; }
    for (const id of ['tr-restore-sel', 'tr-purge-sel']) {
      const b = document.getElementById(id);
      if (b) b.hidden = !chosen.length;
    }
    const counter = document.getElementById('tr-count');
    if (counter) {
      const n = chosen.length || all.length;
      counter.textContent = chosen.length ? `${n} sélectionné${n > 1 ? 's' : ''} sur ${all.length}` : `${n} élément${n > 1 ? 's' : ''}`;
    }
  }

  const root = document.getElementById('trash');
  root.addEventListener('change', (event) => {
    if (event.target.id === 'tr-all') for (const row of rows()) row.querySelector('.tcheck').checked = event.target.checked;
    if (event.target.id === 'tr-all' || event.target.classList.contains('tcheck')) paintSelection();
  });

  root.addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (!button || button.disabled) return;
    const row = button.closest('.titem');
    if (button.id === 'tr-empty') confirmThen(button, 'Confirmer : tout supprimer', () => run(button, '/trash/empty'));
    else if (button.id === 'tr-restore-sel') run(button, `/trash/restore?${idsQuery(selected())}`);
    else if (button.id === 'tr-purge-sel') confirmThen(button, 'Confirmer : supprimer la sélection', () => run(button, `/trash/purge?${idsQuery(selected())}`));
    else if (row && button.dataset.act === 'restore') run(button, `/trash/restore?id=${encodeURIComponent(row.dataset.id)}`);
    else if (row && button.dataset.act === 'purge') confirmThen(button, 'Confirmer', () => run(button, `/trash/purge?id=${encodeURIComponent(row.dataset.id)}`));
  });
  paintSelection();
})();
