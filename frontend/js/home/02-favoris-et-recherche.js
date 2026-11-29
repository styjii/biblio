/* Accueil : liste des favoris (mémorisés dans ce navigateur, voir frontend/js/shell.js) et recherche dans la page. */
const favList = document.getElementById('fav-list');
const favEmpty = document.getElementById('fav-empty');
const favCount = document.getElementById('fav-count');

const escHtml = (text) => String(text).replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);

function renderFavorites() {
  if (!favList || !window.BiblioFavs) return;
  const ico = window.FAVICO || {};
  const list = window.BiblioFavs.all();
  favList.innerHTML = list.map((f) => {
    const folder = f.kind === 'folder';
    return `<a class="pcard fav-item" href="${escHtml(f.open)}" title="${escHtml(f.name)}" data-name="${escHtml(String(f.name).toLowerCase())}" data-fav-open="${escHtml(f.open)}" data-fav-name="${escHtml(f.name)}" data-fav-kind="${escHtml(f.kind)}">`
      + `<span class="ico ${folder ? 'folder t0' : 'text'}">${folder ? ico.folder : ico.file}</span>`
      + `<span class="text"><span class="name">${escHtml(f.name)}</span><span class="sub">${folder ? 'Dossier' : 'Fichier'}</span></span>`
      + `<button class="star" type="button" aria-pressed="true" aria-label="Retirer des favoris" title="Retirer des favoris">${ico.star || ''}</button>`
      + `<span class="go">${ico.chevron || ''}</span></a>`;
  }).join('');
  favEmpty.hidden = list.length > 0;
  favList.hidden = list.length === 0;
  if (favCount) favCount.textContent = list.length;
  window.BiblioFavs.sync();
  applySearch();
}

/** Recherche : masque les cartes de la page dont le nom ne contient pas le texte saisi. */
function applySearch() {
  const field = document.getElementById('search');
  const query = (field?.value || '').trim().toLowerCase();
  let shown = 0;
  document.querySelectorAll('main.home [data-name]').forEach((el) => {
    const hide = !!query && !el.dataset.name.includes(query);
    el.classList.toggle('off', hide);
    if (!hide) shown += 1;
  });
  document.querySelectorAll('main.home .section[id]').forEach((section) => {
    if (section.id === 'lecteur') return;
    const cards = section.querySelectorAll('[data-name]');
    section.hidden = !!query && cards.length > 0 && [...cards].every((el) => el.classList.contains('off'));
  });
  const none = document.getElementById('home-none');
  if (none) none.hidden = !query || shown > 0;
}

document.getElementById('search')?.addEventListener('input', applySearch);
if (window.BiblioFavs) window.BiblioFavs.onChange(renderFavorites);
renderFavorites();
